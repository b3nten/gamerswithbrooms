import json
import struct
from io import BytesIO
from math import cos, sin, tau, sqrt
from pathlib import Path
from random import Random

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, zoom


out = Path(__file__).resolve().parents[1] / 'assets' / 'lake'
up = np.array([0., 0., 1.])


def unit(v):
    return v / np.maximum(1e-10, np.linalg.norm(v, axis=-1, keepdims=True))


def png(img):
    output = BytesIO()
    Image.fromarray(img).save(output, format="PNG", compress_level=7)
    return output.getvalue()


def sky_visibility(position, normal, uv, faces, img):
    centers = position[faces].mean(1)
    u,v = (uv[faces].mean(1)*img.shape[1::-1]).astype(int).T
    cover = img[v,u,3] > 109
    solid = uv[:,0] > .75
    samples = np.vstack((position[solid],centers[cover]))
    coords = np.vstack((position,samples))
    count = len(position)
    shade = np.zeros(count)
    weight = np.zeros(len(position))
    for i in range(41):
        z = .035+i*.024
        r, a = sqrt(1-z*z), i*2.399963
        ray = np.array([r*cos(a),r*sin(a),z])
        side = np.array([-sin(a),cos(a),0])
        axes = np.column_stack((side,np.cross(ray,side)))
        x,y = np.floor(np.einsum('ij,jk->ik',coords,axes)/.105).astype(int).T
        cell = x-x.min() + (y-y.min())*(x.max()-x.min()+1)
        depth = np.einsum('ij,j->i',coords,ray)
        far = np.full(cell.max()+1,-np.inf)
        np.maximum.at(far,cell[count:],depth[count:])
        cosine = np.einsum('ij,j->i',normal,ray)
        w = .28 + np.where(solid, np.maximum(cosine,0), np.abs(cosine))
        shade += w*np.clip((far[cell[:count]]-depth[:count]-.046)*6,0,1)
        weight += w
    return 1 - (shade/weight)[:,None]**1.3*np.array([.69,.57,.41])


def save(name, geometry, img, uri=None):
    pos, normal, color, uv, faces = geometry.arrays()
    if not geometry.cards:
        color *= sky_visibility(pos,normal,uv,faces,img)
    assert len(pos) < 65536 and len(faces) <= (32000 if name == 'treeline' else 65000)
    assert len(np.unique(faces)) == len(pos) and faces.min() == 0 and faces.max() == len(pos) - 1
    assert pos[:,2].min() == 0.
    assert np.isfinite(pos).all() and np.allclose(np.linalg.norm(normal, axis=1), 1, atol=.0001)
    assert uv.min() >= 0 and uv.max() <= 1
    a, b, c = pos[faces].transpose(1, 0, 2)
    cross = np.cross(b-a, c-a)
    assert (np.linalg.norm(cross, axis=1) > 1e-10).all()
    assert (np.sum(cross*normal[faces].mean(1), axis=1) > 0).all()
    data, views, accessors = bytearray(), [], []

    def view(values):
        views.append(dict(buffer=0, byteOffset=len(data), byteLength=len(values)))
        data.extend(values)
        data.extend(b'\0' * (-len(data) % 4))
        return len(views) - 1

    def attr(values, dtype='<f4', **kwargs):
        kind = {'<f4': 5126, '<u2': 5123, 'u1': 5121}[dtype]
        shape = 'SCALAR' if values.ndim == 1 else 'VEC' + str(values.shape[1])
        accessors.append(dict(bufferView=view(values.astype(dtype).tobytes()), componentType=kind,
                              count=len(values), type=shape, **kwargs))
        return len(accessors) - 1

    def yup(x):
        return (x[:, [0, 2, 1]] * (1, 1, -1)).astype('<f4')

    p = yup(pos)
    lo, hi = p.min(0), p.max(0)
    if name == 'treeline':
        assert np.isclose(hi[0] - lo[0], 35.) and hi[1] <= 15
    else:
        assert np.all((hi-lo)[::2] >= 4) and np.all((hi-lo)[::2] <= 5) and 9 <= hi[1] <= 11
    rgba = np.column_stack((color, np.ones(len(color))))
    attrs = dict(POSITION=attr(p, min=lo.tolist(), max=hi.tolist()), NORMAL=attr(yup(normal)),
                 TEXCOORD_0=attr(uv), COLOR_0=attr(np.rint(rgba * 255), 'u1', normalized=True))
    primitive = dict(attributes=attrs, indices=attr(faces.ravel(), '<u2'), material=0)
    # Share one texture handle between species at each level of detail.
    texture = dict(name=name + '_rime', mimeType='image/png')
    if uri:
        texture['uri'] = uri
    else:
        texture['bufferView'] = view(png(img))
    mat = dict(name=name + '_winter', doubleSided=True, alphaMode='MASK', alphaCutoff=.43,
               pbrMetallicRoughness=dict(baseColorTexture=dict(index=0), metallicFactor=0., roughnessFactor=.83))
    doc = dict(asset=dict(version='2.0', generator='Lake Forest'), scene=0, scenes=[dict(nodes=[0])],
               nodes=[dict(name=name, mesh=0)], meshes=[dict(name=name, primitives=[primitive])],
               materials=[mat], textures=[dict(source=0, sampler=0)], images=[texture],
               samplers=[dict(minFilter=9729, magFilter=9729, wrapS=33071, wrapT=33071)],
               buffers=[dict(byteLength=len(data))], bufferViews=views, accessors=accessors)
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    blob = struct.pack('<4sIII4s', b'glTF', 2, 28+len(js)+len(data), len(js), b'JSON') + js
    blob += struct.pack('<I4s', len(data), b'BIN\0') + data
    out.mkdir(exist_ok=True)
    (out / (name + '.glb')).write_bytes(blob)
    print(name, len(pos), 'vertices', len(faces), 'triangles', len(blob), 'bytes', lo, hi, hi-lo)


def bleed(img, n):
    distance, indices = distance_transform_edt(img[:, :, 3] == 0, return_indices=True)
    edge = (distance > 0) & (distance <= n)
    img[edge, :3] = img[tuple(indices[:, edge])][:, :3]
    return img


def noise(rng, shape, size):
    return zoom(rng.standard_normal(size), np.divide(shape, size), order=3, mode='reflect')


def strokes(img, lines):
    for k in range(0, len(lines), 256):
        segment = np.array(lines[k:k+256])
        x, y, u, v, radius = segment[:, :5].T
        dx, dy = u-x, v-y
        steps = np.ceil(np.hypot(dx, dy) * 1.6).astype(int) + 1
        ix = np.repeat(np.arange(len(x)), steps)
        t = 1 - (np.cumsum(steps)[ix] - 1 - np.arange(len(ix))) / (steps[ix]-1)
        cx, cy = x[ix] + dx[ix]*t, y[ix] + dy[ix]*t
        r = radius[ix] * (1 - .55*t)
        w = int(r.max() + 1)
        yy, xx = np.mgrid[-w:w+1, -w:w+1].reshape(2, -1, 1)
        px = np.rint(cx).astype(int) + xx
        py = np.rint(cy).astype(int) + yy
        opacity = np.clip(r+.59-np.hypot(px-cx, py-cy), 0, 1)
        a, b = np.nonzero(opacity > 0)
        rows, cols = py[a,b], px[a,b]
        np.maximum.at(img[:,:,3], (rows,cols), np.rint(opacity[a,b]*255).astype('u1'))
        img[rows,cols,:3] = segment[ix[b],5:] * (.69+.31*t[b,None])


def frond(seed, variety):
    rng = Random(seed)
    rand = rng.uniform
    grains = np.random.default_rng(seed)
    img = np.zeros((1024, 512, 4), 'u1')
    hue = np.array([(68, 116, 87), (76, 124, 106), (52, 106, 78)][variety])
    lines = []

    def shoot(root, length, angle, depth, brightness):
        bend = rand(-.30,.30) if depth else rand(-.052,.052)
        def at(t):
            a = angle + bend*t
            return root + length*t*np.array([sin(a),cos(a)])
        count = (11, 4, 2)[depth]
        for j in range(count):
            radius = (7.8, 3.8, 1.9)[depth]*(1-.53*j/count)
            lines.append((*at(j/count), *at((j+1)/count), radius, 109, 85, 57))
        amber = rand(-10,17)
        for j in range(round(length*(.28 if not depth else .72))):
            t = rng.random()
            a = angle + 2*bend*t + rng.choice((-1,1))*rand(.38,1.47)*(1-.67*t**4)
            point = at(t)
            size = rand(19,41 if variety != 1 else 33)*(1-.22*t**4)
            end = point + np.array([sin(a),cos(a)])*size
            gain = brightness * rand(.59,1.32)*(.76+.39*t)
            rgb = hue*gain + [amber+18*t**5, 10*t**5, -amber*.31]
            if rng.random() < (.042,.14,.013)[variety]:
                rgb = rgb*.45 + np.array([154,182,191])*rand(.29,.78)
            lines.append((*point, *end, rand(.98,1.87), *np.clip(rgb, 5, 247)))
        if depth == 2:
            return
        children = []
        for side in (-1,1):
            for i in range(count):
                t = .038+.902*(i+rand(.04,.92))/count
                size = rand(189,292)*(1-.63*t**2) if depth == 0 else rand(.26,.47)*length*(1-.38*t)
                a = angle + 2*bend*t + side*rand(.43,1.06)*(1-.41*t*i/count)
                children.append((at(t),size,a,depth+1,brightness*rand(.78,1.18)))
        rng.shuffle(children)
        for child in children:
            shoot(*child)

    shoot(np.zeros(2), 946, 0, 0, 1.)
    lines = np.array(lines)
    for i, span in enumerate(img.shape[1::-1]):
        points = lines[:,i:4:2]
        if i:
            points[:] = 13+(span-26)*(points-points.min())/np.ptp(points)
        else:
            points[:] = span*.5 + points*(span*.5-13)/np.abs(points).max()
    stems = lines[:,4] > 2
    strokes(img,lines[stems])
    strokes(img,lines[~stems])
    density = gaussian_filter(img[:,:,3].astype(float)/255, 8)
    shape = density.shape
    drift = noise(grains,shape,(26,13))*.19 + noise(grains,shape,(90,45))*.081
    powder = density + drift + noise(grains,shape,(316,158))*.046
    level = (1.12,.86,1.36)[variety]
    amount = np.clip((powder-level)*6, 0, 1)
    dy, dx = np.gradient(gaussian_filter(powder, 5))
    glow = np.clip((dx-dy)*13+.78+drift*.28, .42, 1)
    frost = glow[:,:,None]*[244,251,255]+grains.normal(0,6,shape)[:,:,None]
    img[:,:,:3] = np.clip(img[:,:,:3]+amount[:,:,None]*(frost-img[:,:,:3]),0,255)
    img[:,:,3] = np.maximum(img[:,:,3], amount*254)
    return bleed(img, 4)


def atlas():
    rng = np.random.default_rng(4945)
    shape = (512,512)
    def field(h,w):
        return noise(rng, shape, (h,w))
    img = np.full((1024,2048,4),255,'u1')
    for i in range(3):
        img[:,i*512:(i+1)*512] = frond(200+i*29,i)
    flake = field(12,8)*4 + field(32,21)*3 + field(90,54)*2 + field(207,160)*1.1
    dy, dx = np.gradient(flake)
    crust = 244 + flake*.83 + (dy-dx)*4 + rng.normal(0,3,shape)
    crust += rng.choice((0,26,-23), p=(.972,.016,.012), size=shape)
    img[:512,1536:,:3] = np.clip(crust[:,:,None]+[-3,2,7],0,255)
    grain = field(18,93)*12 + field(12,42)*17 + field(199,270)*11 + field(8,7)*14
    cracks = np.exp(-4*np.abs(field(32,63)+field(109,166)*.19))
    grain -= 46*cracks + np.gradient(grain,axis=1)*.6
    img[512:,1536:,:3] = np.clip(np.array([117,91,69])+grain[:,:,None],12,212)
    img[:,:,:3] &= 248
    img[:,:,3] = np.rint(img[:,:,3]/17)*17
    return img


class Mesh:
    def __init__(self, cards=False):
        self.cards = cards
        self.verts = []
        self.faces = []

    def v(self, point, normal, light, uv):
        self.verts.append((*point, *normal, *light, *uv))
        return len(self.verts)-1

    def join(self, a, b, wrap=True):
        for i in range(0 if wrap else 1, len(a)):
            self.faces.extend(((a[i-1], a[i], b[i]), (a[i-1], b[i], b[i-1])))

    def arrays(self):
        v = np.asarray(self.verts)
        p, n, uv = v[:,:3], unit(v[:,3:6]), v[:,9:]
        faces = np.asarray(self.faces)
        snow = (uv[:,0] > .75) & (uv[:,1] < .5)
        if not self.cards:
            a, b, c = p[faces].transpose(1,0,2)
            averages = np.zeros_like(n)
            face_normals = unit(np.cross(b-a,c-a))
            for indices in faces.T:
                np.add.at(averages,indices,face_normals)
            n[snow] = unit(.64*n[snow] + .36*unit(averages[snow]))
        return p, n, np.clip(v[:,6:9],.008,1), uv, faces


def bark(mesh, path, radius, n, tints):
    previous = None
    for i, p in enumerate(path):
        axis = unit(path[min(i+1,len(path)-1)]-path[max(i-1,0)])
        if i == 0 and n >= 10:
            axis = up
        a = unit(np.cross(axis, up if n < 10 else (1,0,0)))
        b = np.cross(axis,a)
        ring = []
        for k in range(n+1):
            t = k*tau/n
            d = a*cos(t) + b*sin(t)
            grain = 1 + .084*cos(5*t+1.1) + .04*sin(7*t)
            point = p + d*radius[i]*grain
            uv = (.753+.244*k/n, .996-.49*i/(len(path)-1))
            ring.append(mesh.v(point, d, np.full(3,tints[i]*grain), uv))
        if previous:
            mesh.join(previous,ring,False)
        previous = ring


def spray(mesh, root, end, width, axis, light, texture, arch=0, fold=False):
    d = unit(end-root)
    normal = unit(np.cross(axis,d))
    a = np.cross(d,normal)
    previous = []
    for t in ((0.,.52,1.) if arch else (0.,1.)):
        mid = root*(1-t) + end*t + up*(4*arch*t*(1-t))
        tint = light*(.44+.67*t)
        row = []
        for s in ((-1,0,1) if fold else (-1,1)):
            pos = mid + width*(a*s + normal*((1-s*s)*.34 if fold else 0))
            uv = ((texture+.5+.499*s)*.25, .001+.998*t)
            row.append(mesh.v(pos,normal + .61*s*a + .33*t*d,tint,uv))
        if previous:
            mesh.join(previous,row,False)
        previous = row


def drift(mesh, rng, path, width, depth, light, rings):
    n = 5 if rings > 3 else 4
    previous = []
    phase = rng.uniform(0,tau)
    lobes = rng.uniform(2.6,4.2)
    length = np.linalg.norm(path(1)-path(0))
    for step in range(rings+2):
        t = (step-.56)/(rings-.12)
        t = max(0.,min(1.,t))
        center = path(t)
        d = unit(path(t+.001)-path(t-.001))
        a = unit(np.cross(up,d))
        b = np.cross(d,a)
        wave = phase + t*tau*lobes
        radius = (1-abs(2*t-1)**2.8)**.5*(1.14-.35*t)
        cap = step == 0 or step == rings+1
        row = []
        for i in range(1 if cap else n):
            theta = tau*(.25+i/n)
            x,y = cos(theta),sin(theta)
            curl = .13*sin(wave+2*x) + .075*cos(wave*.52-y) if rings > 5 else .04*sin(wave+x)
            size = radius*(1+curl)*rng.uniform(.95,1.05)
            lateral = x*size
            lift = (y-.33*x*x)*size
            point = center + width*lateral*a + depth*lift*b
            point += d*length*radius*rng.uniform(-.14,.14)/rings
            normal = (x*depth/width*a+(y+.39*x*x)*b)*radius + d*(2*t-1)**3*depth*3/length
            exposure = min(1,max(0,.64+.50*y)) if not cap else .62
            color = np.array([.48+.56*exposure,.61+.44*exposure,.77+.28*exposure])
            color *= light * (.68+.47*t if rings > 5 else .93+.11*t)
            uv = (.755+.239*t, .019+.444*(1-y)*.5 if not cap else .26)
            row.append(mesh.v(point,normal,color,uv))
        if previous:
            if len(previous)==1:
                mesh.faces.extend((previous[0],row[i],row[i-1]) for i in range(n))
            elif cap:
                mesh.faces.extend((previous[i-1],previous[i],row[0]) for i in range(n))
            else:
                mesh.join(previous,row)
        previous = row


def bough(mesh, rng, base, heading, length, tier, spruce, small, wind):
    rand = rng.uniform
    d = np.array([cos(heading),sin(heading),0.])
    a = np.cross(up,d)
    scale = sqrt(length/2.2)
    skew = rand(-.15,.15) + wind.dot(a)*.09
    load = rand(.83,1.16)*(.89 if spruce else 1.)*(1+.13*wind.dot(d))
    drop = (rand(.23,.46) if spruce else rand(.11,.35)) + .14*(load-1) - .45*tier**3
    bow = rand(.013,.116) if spruce else rand(-.073,.052)
    hook = rand(.013,.085) if spruce else rand(.025,.12)
    shade = rand(.91,1.07)*(.88+.19*tier)
    tint = np.array([.9,1.,1.] if spruce else [1.,1.,.89])*shade
    def at(t):
        height = (bow*4*t*(1-t)-drop*t + hook*(t**5-t))
        return base + length*(t*d + skew*t*t*a + height*up)
    if not small and tier < .68:
        bark(mesh,[at(t) for t in (0,.43,.81)],
             [.052*scale,.031*scale,.009*scale],3,[.31,.49,.74])
    breadth = (.287 if spruce else .337)*scale*rand(.87,1.13)
    if not small or rng.random() < .64:
        start = rand(.105,.26)
        stop = rand(.84,1.026)
        def bank(t):
            return at(start+(stop-start)*t) + up*scale*(.087+.042*sin(t*3.14))
        rings = 2 if small else round(3+2*scale)
        drift(mesh,rng,bank,breadth*load,.198*load*scale,shade,rings)
    for t in (.08,.36,.64):
        stop = min(1.03,t+.51)
        spray(mesh,at(t),at(stop),breadth*1.14,a+rand(-.64,.64)*up,tint*(.65+.47*t),
              rng.choice((0,1)),bow*(stop-t)**2*length)
    for side in (-1,1):
        count = max(3,round((3.8 if small else 6.9)*scale))
        for j in range(count):
            t = .07+.807*(j+rand(.05,.94))/count
            size = min((.18+.49*scale)*rand(.8,1.26)*(1-.49*t**3),length*(1.16-t))
            spread = rand(.65,1.03)*(1-.39*t*t)
            root = at(t)
            dy = side*size*spread
            dx = min(rand(.59,.91)*size,length*(1.042-t))
            depth = rand(.17,.63) if spruce else rand(.01,.36)
            depth += .61*drop - .06*tier
            end = root + dx*d + dy*a - up*(depth*size)
            axis = a - d*side*spread + up*side*rand(-1.14,.62)
            light = tint*(.48+.65*t)*rand(.84,1.19)
            arch = size*(rand(.03,.15) if spruce else rand(-.07,.09))
            powder = not small and j%2 == 0 and rng.random() < (.51 if spruce else .625)
            texture = 1 if powder or rng.random() < .38 else rng.choice((0,2))
            # Keep the silhouette of the hanging sprays. The atlas already
            # bakes the hundreds of needles, snow tufts and their self shade.
            spray(mesh,root,end,size*rand(.34,.46),axis,light,texture,arch if not small and j%3 == 0 else 0.)
            if not small and j%2 == 0:
                root2 = .49*root + .51*end + arch*up
                tip = end + size*(d*rand(-.17,.27)+side*a*rand(-.13,.22)-up*rand(.095,.59 if spruce else .36))
                spray(mesh,root2,tip,size*rand(.19,.31),up+d*rand(-.94,.67),light*.9,rng.choice((0,2)))
    for i in range(3):
        target = at(rand(.959,1.057)) + scale*((i-1.5)*rand(.06,.14)*a + up*rand(-.23,.06))
        spray(mesh,at(.72),target,.127*scale,a+up*rand(-1.5,1.5),tint,rng.randrange(3),-.026*scale)


def tree(spruce, seed):
    rng = Random(seed)
    rand = rng.uniform
    mesh = Mesh()
    height = 10.55 if spruce else 9.84
    levels = 20 if spruce else 18
    radius = 2.09 if spruce else 2.18
    lean = np.array([rand(-.29,.29),rand(-.22,.22),0])
    wind = unit(lean)
    def trunk(t):
        return lean*t*t + np.array([.076*sin(t*7),.049*sin(t*13),t*height])
    ts = [0,.023,.08,.136,.27,.4,.54,.66,.79,.88,.96,.995]
    bark(mesh,[trunk(t) for t in ts],[(.171 if spruce else .205)*(.98-t*.94+.61*max(0,1-16*t)) for t in ts],
         16,[.51,.86,.61,.33,.23,.26,.24,.31,.33,.49,.62,.74])
    heading = rand(0,tau)
    for i in range(levels):
        t = i/levels
        h = .151+.817*(1-(1-t)**1.135)
        width = radius*(.098+.902*(1-t)**(.936 if spruce else .82))
        count = round((7.7 if spruce else 8.1)-4.1*t**1.95)
        heading += 2.4+rand(-.38,.38)
        for j in range(count):
            angle = heading+j*tau/count+rand(-.21,.21)
            position = trunk(h+rand(-.018,.018))
            length = width*rand(.786,1.127)*(1+.077*cos(3*angle+3.6*t))
            bough(mesh,rng,position,angle,length,t,spruce,False,wind)
        if i < levels-2:
            for _ in range(rng.randint(1,3)):
                bough(mesh,rng,trunk(h+.023),rand(0,tau),width*rand(.51,.89),t,spruce,True,wind)
    for i in range(23):
        angle = 2.4*i
        t = .913+.0035*i
        d = np.array([cos(angle),sin(angle),0.])
        start = trunk(t)
        end = start + (.29-.011*i)*d + up*rand(.154,.303)
        spray(mesh,start,end,.107,np.cross(up,d),np.ones(3),rng.choice((0,1)),.016,True)
        if i%3 == 0:
            drift(mesh,rng,lambda u:start+u*(end-start)-.021*u*d,.083,.087,.98,3)
    drift(mesh,rng,lambda u:trunk(.982+.03*u)+np.array([.058,-.032,0])*u,.079,.076,1.,4)
    coords = np.asarray(mesh.verts)
    span = (4.63,4.47) if spruce else (4.8,4.69)
    stretch = span/np.ptp(coords[:,:2],axis=0)
    coords[:,:2] *= stretch
    coords[:,3:5] /= stretch
    mesh.verts = coords
    return mesh


def bake(mesh, texture, eye, right, vertical, w, h):
    p, normal, light, uv, faces = mesh.arrays()
    x = (np.einsum('ij,j->i',p,right)+.04)*w
    y = (.5-np.einsum('ij,j->i',p,vertical))*h
    z = np.einsum('ij,j->i',p,eye)
    uv = uv*np.array(texture.shape[1::-1])
    atlas = np.zeros((h,w,4),'u1')
    depth = np.full((h,w), -1e6)
    for indices in faces:
        i, j, k = indices
        x0, x1 = max(0,int(x[indices].min())), min(w,int(x[indices].max()+1))
        y0, y1 = max(0,int(y[indices].min())), min(h,int(y[indices].max()+1))
        if x0 >= x1 or y0 >= y1:
            continue
        ax, bx, ay, by = x[j]-x[i], x[k]-x[i], y[j]-y[i], y[k]-y[i]
        det = ax*by - ay*bx
        if abs(det) < 1e-7:
            continue
        v, u = np.ogrid[y0:y1,x0:x1]
        u, v = u+.5-x[i], v+.5-y[i]
        s, t = (u*by-v*bx)/det, (ax*v-ay*u)/det
        rows, cols = np.where((s>=0)&(t>=0)&(s+t<=1))
        if not len(rows):
            continue
        s, t = s[rows,cols], t[rows,cols]
        weights = np.column_stack((1-s-t,s,t))
        rows, cols = rows+y0, cols+x0
        u, v = np.einsum('ij,jk->ik',weights,uv[indices]).astype(int).T
        texels = texture[v,u]
        distances = np.einsum('ij,j->i',weights,z[indices])
        mask = (texels[:,3] > 100) & (distances > depth[rows,cols])
        if not mask.any():
            continue
        rows, cols, weights = rows[mask], cols[mask], weights[mask]
        depth[rows,cols] = distances[mask]
        normals = unit(np.einsum('ij,jk->ik',weights,normal[indices]))
        normals *= np.sign(np.einsum('ij,j->i',normals,eye))[:,None]
        sun = np.clip(np.einsum('ij,j->i',normals,[-.32,-.32,.89]),0,1)
        ambient = .46+.16*normals[:,2] + .47*sun
        color = texels[mask,:3]*(ambient[:,None]*np.einsum('ij,jk->ik',weights,light[indices]))**.45
        atlas[rows,cols,:3] = np.clip(color,0,255)
        atlas[rows,cols,3] = 255
    return atlas


def distant_atlas(texture):
    result = np.zeros((1536,1536,4),'u1')
    for i, seed in enumerate((242,381,174,707)):
        branch = Mesh()
        bough(branch,Random(seed),np.zeros(3),0,2.,.56,i%2,False,np.array([.8,.6,0.]))
        verts = np.asarray(branch.verts)
        x,y,z = verts[:,:3].T
        z -= x*np.dot(z,x)/np.dot(x,x)
        x *= .886/x.max()
        branch.verts = verts
        for j in range(2):
            sign = 2*j-1
            eye = [0,-.8*sign,.6]
            side = .6*y*sign+.8*z
            scale = .477/np.abs(side).max()
            vert = [0,.6*scale*sign,.8*scale]
            image = bake(branch,texture,eye,[1,0,0],vert,1536,768)
            image = np.array(Image.fromarray(image).resize((768,384),Image.Resampling.LANCZOS))
            image[image[:,:,3] < 32] = 0
            image[:8] = image[-8:] = image[:,:8] = image[:,-8:] = 0
            x0 = 768*(i%2)
            y0 = 384*(2*(i//2)+j)
            result[y0:y0+384,x0:x0+768] = bleed(image,5)
    result[:12,:12] = (99,80,64,255)
    result[:,:,:3] &= 248
    return result


def stand(species=None):
    mesh = Mesh(cards=True)
    rng = Random(619 if species == "spruce" else 650)
    rand = rng.uniform
    for row,count in enumerate((1,) if species else (10,11,9)):
        for i in range(count):
            x = 0. if species else (i/(count-1)-.5)*31.1 + rand(-.62,.62)
            y = 0. if species else (row-1)*2.44 + rand(-.79,.79)
            height = rand(6.7,11.4) if row == 0 else rand(8.8,14.57)
            if species:
                height = 10.55 if species == "spruce" else 9.84
            width = height*rand(.152,.232)
            tint = np.array([.87,.96,1.])*rand(.77,1.07)
            lean = np.array([rand(-.81,.81),rand(-.67,.67),0.])
            base = np.array([x,y,0])
            bend = rand(-.15,.15)
            def trunk(t):
                return base+t*t*lean+np.array([bend*sin(6*t),.093*sin(9*t),t*height])
            last = []
            for t in (0,.42,.74,.994):
                ring = []
                for j in range(5):
                    a = tau*j/5
                    d = np.array([cos(a),sin(a),0.])
                    ring.append(mesh.v(trunk(t)+height*.014*(1.06-t)*d,d,tint*.52,(.003,.006)))
                if last:
                    mesh.join(last,ring)
                last = ring
            phase = rand(0,tau)
            wind = rand(0,tau)
            taper = rand(.66,1.03)
            drop = rand(.16,.43)
            root = rand(.118,.199)
            n = round(height*(10.8 if species else 7.2))
            for k in range(n):
                t = (k+rand(-.33,.33))/n
                phase += rand(1.87,2.93)
                d = np.array([cos(phase),sin(phase),0.])
                a = np.cross(up,d)
                start = trunk(root+(.996-root)*t)
                length = width*(.059+.941*(1-t)**taper)*rand(.68,1.14)
                length *= 1+.14*cos(phase-wind)+.066*sin(t*27+phase)
                droop = drop+rand(-.152,.173)-.76*t**4
                droop = min(droop,start[2]*.43/length)
                reach = length*(d - droop*up + rand(-.18,.18)*a)
                bow = rand(-.096,.11)*length
                radius = min(.65*length,.48*sqrt(length))*rand(.87,1.27)*(1 if species else 1.14)
                radius = min(radius, start[2]+min(0.,reach[2])+min(0.,bow)-.012)
                variation = rng.randrange(4)
                gain = tint*rand(.85,1.14)*(.79+.31*t)
                for j in (0,1):
                    slant = (2*j-1)*rand(.61,.98)
                    axis = up*cos(slant)+a*sin(slant)
                    normal = unit(np.cross(d,axis))
                    last = []
                    for u in ((0,.52,1.) if species else (0.,1.)):
                        center = start+reach*u+up*(bow*4*u*(1-u))
                        ring = []
                        for sign in (1,-1):
                            uv = ((variation%2+.022+.974*u)*.5,(2*(variation//2)+j+.5-.497*sign)*.25)
                            pos = center + axis*sign*radius
                            ring.append(mesh.v(pos,normal+.56*sign*axis+.53*d*u,gain*(.73+.53*u),uv))
                        if last:
                            mesh.join(last,ring,False)
                        last = ring
    coords = np.array(mesh.verts)
    low, high = coords.min(0),coords.max(0)
    # Keep single trunks at the origin so LODs share the same base.
    if not species:
        coords[:,:2] -= (high[:2]+low[:2])*.5
    span = {None: (35.,10.124,14.843), "fir": (4.8,4.69,10.), "spruce": (4.63,4.47,10.7)}
    stretch = span[species]/(high[:3]-low[:3])
    coords[:,:3] *= stretch
    coords[:,3:6] /= stretch
    mesh.verts = coords
    return mesh


if __name__ == '__main__':
    texture = atlas()
    out.mkdir(exist_ok=True)
    (out / 'needles.png').write_bytes(png(texture))
    save('fir', tree(False,274), texture, 'needles.png')
    save('spruce', tree(True,619), texture, 'needles.png')
    distant = distant_atlas(texture)
    save('treeline', stand(), distant)
    branches = np.array(Image.fromarray(distant).resize((768,768), Image.Resampling.LANCZOS))
    (out / 'branches.png').write_bytes(png(branches))
    for species in ('fir', 'spruce'):
        save(species + '_lod', stand(species), branches, 'branches.png')
