import json
import struct
import sys
import zlib
from functools import lru_cache
from math import cos, sin, pi, tau, hypot, sqrt
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


out = Path(__file__).resolve().parents[1] / 'assets' / 'lake'
size = 512
iron, patina, brass, gild = '30383c', '4b5556', 'b98040', 'f2bc6c'
snow = 'f7fcff'


def indexed(name, indices, palette):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind+data))
    h, w = indices.shape
    stream = b''.join(b'\0'+row.tobytes() for row in indices[::-1].astype('uint8'))
    header = struct.pack('>2I5B', w, h, 8, 3, 0, 0, 0)
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
    data += chunk(b'PLTE', np.clip(np.rint(palette), 0, 255).astype('uint8').tobytes())
    data += chunk(b'IDAT', zlib.compress(stream, 9)) + chunk(b'IEND', b'')
    with TemporaryDirectory() as directory:
        path = Path(directory) / (name+'.png')
        path.write_bytes(data)
        image = bpy.data.images.load(str(path))
        image.pack()
    return image


def tile(kind, w, h):
    rng = np.random.default_rng(73+sum(kind.encode()))
    y, x = np.mgrid[:h, :w]
    u, v = (x+.5)/w, (y+.5)/h
    def noise(a, b=None, s=u, t=v):
        b = b or a
        grid = rng.normal(size=(b, a))
        i, j = np.floor(a*s).astype(int), np.floor(b*t).astype(int)
        m, n = (a*s-i), (b*t-j)
        m, n = m*m*(3-2*m), n*n*(3-2*n)
        return sum(grid[(j+k)%b, (i+l)%a]*abs(1-k-n)*abs(1-l-m) for k in range(2) for l in range(2))
    def cells(a, b, s, t):
        field = rng.uniform(.1, .9, size=(b, a, 2))
        f, g = a*s, b*t
        i, j = np.floor(f).astype(int), np.floor(g).astype(int)
        first, second = np.full_like(f, 8.), np.full_like(f, 8.)
        for m in (-1, 0, 1):
            for n in (-1, 0, 1):
                p = field[(j+n)%b, (i+m)%a]
                k = np.hypot(i+m+p[:,:,0]-f, j+n+p[:,:,1]-g)
                first, second = np.minimum(first, k), np.minimum(second, np.maximum(k, first))
        return second-first
    dust, clouds, grit = noise(w, h), noise(6), noise(48)
    metal = glow = 0
    if kind == 'wood':
        s = v + .024*noise(4, 7) + .005*noise(10, 26) + .001*noise(40, 85)
        knot = 0
        for a, b, r in [(.19,.23,1),(.47,.81,.8),(.72,.48,1.2),(.84,.19,.53),(.39,.32,.4)]:
            q = (v-b)/r
            d = np.hypot(.91*(u-a)/r,q) + .003*noise(24)
            s -= .052*np.tanh(q/.022)*np.exp(-d/.064)
            knot += (1+.3*np.cos(d*370))*np.exp(-(d/.026)**2)
        lines = np.sin(tau*(s*24+.45*noise(3,14,u,s)))
        rings = ((lines+1)*.5)**7
        pores = np.maximum(0, noise(18,175,u,s)-.64)
        checks = np.maximum(0, noise(6,213,u,s)-1.32)
        fiber = noise(21,118,u,s)
        tone = 216 + 13*noise(7,24,u,s) + 9*fiber + 5*dust - 44*rings - 32*pores - 73*checks - 98*knot
        height = .19*fiber + .05*dust - .47*rings - .5*pores - 1.3*checks - .6*knot
        rough = 164 + .49*(224-tone) + 9*clouds
    elif kind == 'end':
        a, b = u-.5, v-.5
        d = np.hypot(a+.015*noise(4), b+.008*clouds)
        angle = np.arctan2(b, a)
        lines = (.5+.5*np.cos(d*171+.38*grit))**5
        cracks = 0
        for t in rng.uniform(-pi, pi, 11):
            cracks += np.exp(-((d*np.sin(angle-t)+.003*noise(16))/.0035)**2)*(d*np.cos(angle-t)>rng.uniform(.05,.43))
        tone = 224 + 13*clouds + 8*dust - 41*lines - 126*cracks - 55*np.exp(-d*27)
        height = .1*dust - .28*lines - 1.25*cracks
        rough = 193 + 8*clouds
    elif kind == 'bark':
        warp = v + .018*clouds + .006*noise(21) + .002*dust
        grain = noise(9,57,u,warp)
        fissure = np.exp(-cells(6,29,u,warp)*11)
        tone = 179 + 21*clouds + 16*grit + 19*grain + 8*dust - 87*fissure
        height = .38*grain + .16*grit + .08*dust - 1.05*fissure
        rough = 209 + 10*grit
    elif kind == 'stone':
        vein = np.exp(-abs(u+.3*v-.72+.04*clouds+.007*grit)*129)
        pits = np.maximum(0,noise(123)-.75)
        tone = 211 + 15*clouds + 13*noise(17) + 10*grit + 12*dust - 39*pits + 47*vein
        height = 1.8*clouds + .54*noise(25) + .24*grit + .13*dust - .59*pits + .16*vein
        rough = 202 + 10*clouds + 11*grit
    elif kind in ('ash','char'):
        s, t = u+.011*clouds+.003*grit, v+.012*noise(8)+.003*dust
        count = 14 if kind=='ash' else 7
        gap = cells(count, 15, s, t)
        hot = np.clip(.57+.39*clouds+.16*grit,0,1)
        fissure = np.exp(-gap*14)
        tone = 135 + 47*clouds + 28*grit + 16*dust - 54*fissure
        height = .32*clouds + .19*grit + .12*dust - 1.25*fissure
        rough = 226 + 10*grit
        glow = (fissure+.21*np.exp(-gap*3))*hot
        if kind == 'ash':
            glow = glow*1.55 + np.maximum(0, hot-.69)
        else:
            glow *= np.clip(.72+.66*noise(4)+.13*dust,.03,1.55)
    elif kind == 'glass':
        d = np.hypot((u-.51)*1.24, (v-.49)*1.62)
        glow = np.clip(1.22 - 1.27*d + .043*clouds + .017*dust + .026*grit,.045,1)
        tone = 239 + 4*dust
        rough = 44 + 4*grit
        height = .38*clouds + .08*grit + .018*dust
    elif kind == 'metal':
        stain = np.clip(.33*clouds+.17*grit,0,1)
        tone = 238+6*grit+4*dust-61*stain
        rough = 84+64*stain+7*grit
        metal = 199-95*stain
        height = .05*grit + .028*dust - .12*stain
    else:
        assert kind == 'snow'
        tone = 247 + 4*clouds + 3*dust
        height = .59*clouds + .06*dust + .09*grit
        rough = 192 + 9*grit
    dy, dx = np.gradient(height)
    return tone, rough, metal, glow, -dx, -dy


def material(name):
    layout = [('wood',0,0,512,256), ('end',0,256,256,256), ('snow',256,256,128,128)]
    if name == 'logs':
        layout += [('bark',256,384,256,128)]
    else:
        layout += [('metal',256,384,256,128)]
    if name == 'spotlight':
        layout += [('glass',384,256,128,128)]
    if name == 'firepit':
        layout = [('stone',0,0,256,256), ('ash',256,0,256,256), ('char',0,256,512,256)]
    atlas = np.zeros((6,size,size))
    rect = {}
    for tag, x, y, w, h in layout:
        rect[tag] = (x+8,y+8,w-16,h-16)
        for channel, pixels in zip(atlas,tile(tag,w,h)):
            channel[y:y+h,x:x+w] = pixels
    tone, rough, metal, glow, dx, dy = atlas
    mat = bpy.data.materials.new(name+' • winter')
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    surface = nodes.get('Principled BSDF').inputs
    def texture(tag, values, palette, linear=True):
        node = nodes.new('ShaderNodeTexImage')
        node.image = indexed(name+' '+tag, values, palette)
        if linear:
            node.image.colorspace_settings.name = 'Non-Color'
        return node.outputs['Color']
    shade = np.clip(np.rint(tone/5),0,51)
    link(texture('pigment',shade,np.arange(52)[:,None]*np.full((1,3),5),False),surface['Base Color'])
    packed = np.clip(np.rint(rough/12),0,21) + 22*np.clip(np.rint(metal/25),0,10)
    palette = [(255,r*12,m*25) for m in range(11) for r in range(22)]
    split = nodes.new('ShaderNodeSeparateColor')
    link(texture('finish',packed,palette),split.inputs[0])
    link(split.outputs['Green'],surface['Roughness'])
    link(split.outputs['Blue'],surface['Metallic'])
    values = np.array([-.92,-.67,-.48,-.32,-.205,-.125,-.057,0,.057,.125,.205,.32,.48,.67,.92])
    bins = (values[1:]+values[:-1])*.5
    xy = np.digitize(dx,bins) + len(values)*np.digitize(dy,bins)
    normals = np.array([(x,y,1) for y in values for x in values])
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    normal = nodes.new('ShaderNodeNormalMap')
    link(texture('relief',xy,127.5*(1+normals)),normal.inputs['Color'])
    link(normal.outputs[0],surface['Normal'])
    if glow.max():
        ramp = [(0,0,0),(201,147,101),(255,212,167),(255,235,202),(255,250,236)] if name=='spotlight' else [(0,0,0),(144,18,2),(245,52,6),(255,121,15),(255,209,88)]
        palette = np.stack([np.interp(np.linspace(0,4,64),np.arange(5),v) for v in zip(*ramp)],axis=1)
        link(texture('radiance',np.clip(np.rint(glow*63),0,63),palette,False),surface['Emission Color'])
        surface['Emission Strength'].default_value = 1
    return mat, rect


@lru_cache(None)
def rgb(c):
    return tuple(bytes.fromhex(c)) if isinstance(c,str) else c


def tint(c, k):
    return tuple(min(255,x*k) for x in rgb(c))


class Model:
    def __init__(self, name):
        self.name = name
        self.mat, self.rect = material(name)
        self.points = {}
        self.faces = []
        self.uv = []
        self.colors = []
        self.rng = Random(891)

    def face(self, kind, points, color, uv=None):
        points = list(map(Vector,points))
        if uv is None:
            n = (points[1]-points[0]).cross(points[-1]-points[0])
            a,b = sorted(range(3),key=lambda i:abs(n[i]))[:2]
            uv = [(.5+p[a]*.35, .5+p[b]*.35) for p in points]
        if len(points)>4:
            center = sum(points,Vector())/len(points)
            mid = np.mean(uv,axis=0)
            for i,p in enumerate(points):
                self.face(kind,[center,points[i-1],p],color,[mid,uv[i-1],uv[i]])
            return
        indices = tuple(self.points.setdefault(tuple(round(v,6) for v in p),len(self.points)) for p in points)
        assert len(set(indices)) == len(indices) and len(uv)==len(indices)
        self.faces.append(indices)
        x,y,w,h = self.rect[kind]
        for u,v in uv:
            assert -.001 <= u <= 1.001 and -.001 <= v <= 1.001, (kind,u,v)
            self.uv.append(((x+w*u)/size,(y+h*v)/size))
        self.colors.extend(map(rgb,color) if isinstance(color,list) else [rgb(color)]*len(points))

    def bridge(self, kind, a, b, ca, cb, u, v, t):
        for i in range(len(a)):
            j = (i+1)%len(a)
            self.face(kind,[a[i],a[j],b[j],b[i]],[ca,ca,cb,cb],[(u[i],v),(u[i+1],v),(u[i+1],t),(u[i],t)])

    def spin(self, profile, n=20, center=(0,0,0), axis=(0,0,1), phase=0, kind='metal', wobble=0):
        z = Vector(axis).normalized()
        x = Vector((0,1,0)).cross(z).normalized() if abs(z.y)<.99 else Vector((1,0,0))
        y = z.cross(x)
        origin = Vector(center)
        d = np.cumsum([0]+[hypot(a-c,b-d) for (a,b,_),(c,d,_) in zip(profile,profile[1:])])
        d /= d[-1]
        for k,(r,h,c) in enumerate(profile):
            ring = []
            for i in range(n):
                a = phase+tau*i/n
                f = wobble*(.55*sin(3*a+h*8)+.27*sin(7*a)+.18*cos(11*a))
                ring.append(origin + z*(h+f*r*.46) + (x*cos(a)+y*sin(a))*r*(1+f))
            if k:
                self.bridge(kind,prev,ring,last,c,np.linspace(0,1,n+1),d[k-1],d[k])
            if k in (0,len(profile)-1):
                uv = [(.5+.46*cos(i*tau/n),.5+.46*sin(i*tau/n)) for i in range(n)]
                s = 1 if k else -1
                self.face(kind,ring[::s],c,uv[::s])
            prev,last = ring,c

    def tube(self, path, radius, c, normal, n=6):
        points = list(map(Vector,path))
        dist = np.cumsum([0]+[(a-b).length for a,b in zip(points,points[1:])])
        for i,p in enumerate(points):
            tangent = (points[min(i+1,len(path)-1)]-points[max(0,i-1)]).normalized()
            y = tangent.cross(Vector(normal)).normalized()
            x = y.cross(tangent)
            r = radius[i] if isinstance(radius,list) else radius
            ring = [p + r*(x*cos(tau*k/n)+y*sin(tau*k/n)) for k in range(n)]
            if i:
                self.bridge('metal',prev,ring,c,c,np.linspace(0,1,n+1),dist[i-1]/dist[-1],dist[i]/dist[-1])
            if i in (0,len(points)-1):
                self.face('metal',ring if i else ring[::-1],c,[(.5+.43*cos(tau*k/n),.5+.43*sin(tau*k/n)) for k in range(n)])
            prev = ring

    def export(self):
        mesh = bpy.data.meshes.new(self.name)
        points = np.asarray(list(self.points))
        points[:,2] -= points[:,2].min()
        mesh.from_pydata(points,[],self.faces,shade_flat=False)
        assert not mesh.validate(verbose=True)
        mesh.set_sharp_from_angle(angle=pi*.323)
        mesh.materials.append(self.mat)
        uv = mesh.uv_layers.new(name='Atlas')
        uv.uv.foreach_set('vector',np.array(self.uv,dtype='f').ravel())
        mesh.update()
        bvh = BVHTree.FromPolygons(points,self.faces)
        samples = []
        for i in range(24):
            r = sqrt((i+.5)/24)
            samples.append(Vector((r*cos(2.4*i),r*sin(2.4*i),sqrt(1-r*r))))
        @lru_cache(None)
        def occlusion(index, n):
            n = Vector(n)
            p = Vector(points[index])+n*.0011
            q = n.to_track_quat('Z','Y')
            hits = [bvh.ray_cast(p,q@d,.29)[3] for d in samples]
            return 1-.62*sum(1/(1+8*hit) for hit in hits if hit is not None)/len(samples)
        ao = [occlusion(loop.vertex_index,tuple(c.vector)) for c,loop in zip(mesh.corner_normals,mesh.loops)]
        values = np.ones((len(ao),4),dtype='f')
        values[:,:3] = np.array(self.colors)*np.array(ao)[:,None]/255
        colors = mesh.color_attributes.new(name='Weathering',type='BYTE_COLOR',domain='CORNER')
        colors.data.foreach_set('color_srgb',values.ravel())
        obj = bpy.data.objects.new(self.name,mesh)
        bpy.context.collection.objects.link(obj)
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        with TemporaryDirectory() as directory:
            path = Path(directory)/(self.name+'.glb')
            bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,
                export_animations=False,export_vertex_color='ACTIVE',export_tangents=True)
            raw = path.read_bytes()
        verify(self.name,raw)
        out.mkdir(exist_ok=True)
        (out/path.name).write_bytes(raw)


def beam(m, a, b, width, depth, color, bevel=.012, kind='wood', wear=0):
    a,b = Vector(a),Vector(b)
    axis = (b-a).normalized()
    x = Vector((0,0,1)).cross(axis).normalized() if abs(axis.z)<.95 else Vector((1,0,0))
    y = axis.cross(x)
    length = (b-a).length
    edge = min(bevel,length*.23,width*.28,depth*.28)
    cuts = [(0,.8,.83),(.28*edge,.27,.98),(edge,0,1)]
    cuts += [(i*length/9,0,1) for i in range(1,9)] if wear else []
    cuts += [(length-k,s,f) for k,s,f in cuts[:3][::-1]]
    if kind=='metal':
        cuts = [cuts[i] for i in (0,2,-3,-1)]
    offset = m.rng.random()*.15
    starts = [m.rng.random()*.47 for _ in range(4)]
    for i,(t,shrink,factor) in enumerate(cuts):
        ring,coords = [],[]
        for q,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for step in (0,1,2):
                angle = pi*.5*(q+step*.5)
                r = edge*(1-shrink)
                dx = sx*(width/2-edge)+r*cos(angle)
                dy = sy*(depth/2-edge)+r*sin(angle)
                dx += wear*sx*(.66*sin(11*t+sy)+.34*cos(21*t+sx))
                dy += wear*.22*cos(9*t+sx)
                ring.append(a+axis*t+x*dx+y*dy)
                coords.append((dx,dy))
        color1 = tint(color,factor)
        if i in (0,len(cuts)-1):
            s = 1 if i else -1
            scale = .9/hypot(width,depth)
            m.face('end' if kind=='wood' else kind,ring[::s],color1,[(.5+dx*scale,.5+dy*scale) for dx,dy in coords[::s]])
        if i:
            for j in range(12):
                k = (j+1)%12
                q = ((j-1)//3)%4
                def uv_at(l,d):
                    v = d[q%2]*(-1 if q in (0,1) else 1)
                    return (offset + l*min(.85/length,1.44), starts[q]+.26+v*min(1.14/(width,depth)[q%2]*.4,2.5))
                m.face(kind,[last[j],last[k],ring[k],ring[j]],[color0,color0,color1,color1],
                       [uv_at(prev,old[j]),uv_at(prev,old[k]),uv_at(t,coords[k]),uv_at(t,coords[j])])
        last,prev,old,color0 = ring,t,coords,color1


def drift(m, a, b, width, height, n=12):
    start,end = Vector(a),Vector(b)
    side = Vector((0,0,1)).cross(end-start).normalized()
    phase = m.rng.random()*tau
    for i in range(n+1):
        f = i/n
        t = .5-.5*cos(pi*f)
        root = start.lerp(end,t)
        swell = .04+.96*sin(f*pi)**.63
        w = width*swell*(.98+.15*sin(t*19+phase)+.1*cos(t*41))
        h = height*swell*(1+.18*cos(t*15+phase)+.12*sin(t*31))
        ring = []
        for j in range(9):
            q = tau*j/9
            p = root+side*(w*cos(q)+.1*width*sin(16*t+phase))
            p.z = max(.0001,p.z+h*sin(q)*(.96+.12*cos(q*3+phase+t*14)))
            ring.append(p)
        if i:
            m.bridge('snow',last,ring,snow,snow,np.linspace(0,1,10),(i-1)/n,f)
        if i in (0,n):
            m.face('snow',ring if i else ring[::-1],snow)
        last = ring


def fastener(m,p,axis,r):
    m.spin([(r,0,iron),(r,.24*r,patina),(.88*r,.33*r,iron)],10,p,axis)
    m.spin([(r*.69,r*.27,brass),(r*.69,r*.59,brass),(r*.52,r*.72,gild)],6,p,axis,phase=.3)


def spotlight(model):
    base = (0, 0, 0)
    model.spin([(.174, 0, iron), (.188, .016, iron), (.188, .046, patina), (.173, .055, iron),
                (.099, .057, iron), (.084, .068, patina), (.079, .084, iron), (.052, .094, brass),
                (.051, .218, patina), (.063, .225, iron), (.064, .248, iron)], 32, base)
    for index in range(4):
        angle = pi * (.25 + .5 * index)
        fastener(model, (.143*cos(angle), .143*sin(angle), .055), (0, 0, 1), .013)
    beam(model, (-.174, 0, .259), (.174, 0, .259), .056, .028, iron, .007, 'metal')
    pivot = Vector((0., 0., .453))
    axis = Vector((0., -1., -.117)).normalized()
    up = Vector((0., axis.z, -axis.y))
    model.spin([(.098,-.155,iron),(.117,-.14,patina),(.128,-.116,iron),(.13,-.073,patina),
                (.142,-.053,iron),(.142,.055,iron),(.149,.07,patina),(.152,.076,iron),
                (.152,.103,iron),(.15,.107,brass),(.15,.113,brass),(.147,.117,iron),(.141,.118,iron)], 40, pivot, axis)
    for offset in [-.123,-.103,-.083,-.063]:
        model.spin([(.124,offset,iron),(.14,offset+.004,patina),(.14,offset+.008,iron)], 32, pivot, axis)
    for side in [-1,1]:
        beam(model, (side*.163,0,.248), (side*.163,0,.48), .022,.058, iron,.006,'metal')
        model.spin([(.041,.133,iron),(.044,.154,patina),(.039,.181,iron)],20,pivot,(side,0,0))
        fastener(model,pivot+Vector((side*.181,0,0)),(side,0,0),.022)
    model.spin([(.13,.118,'fff1c6'),(.13,.12,'fffaf1'),(.113,.129,'ffffff')],40,pivot,axis,kind='glass')
    for index in range(6):
        angle = tau*index/6
        center = pivot + axis*.116 + Vector((cos(angle)*.138,0,0)) + up*(sin(angle)*.138)
        fastener(model,center,axis,.006)
    model.tube([(0,.071,.066), (0,.132,.083), (0,.19,.145), (0,.201,.264), (0,.172,.369), (0,.142,.406)],.013,iron,(1,0,0),8)
    drift(model,(-.143,.096,.042),(.144,.083,.044),.064,.046,12)
    drift(model,(-.104,.046,.527),(.111,.013,.535),.09,.078,15)


def bench(m):
    beam(m,(-1.085,0,.409),(1.085,0,.409),.442,.124,'ba7b4b',.022,wear=.008)
    beam(m,(-.909,0,.183),(.909,0,.183),.107,.088,'885332',.01,wear=.002)
    for s in (-1,1):
        x = .748*s
        beam(m,(x,-.252,.052),(x,.252,.052),.185,.104,'875a3f',.016,wear=.003)
        beam(m,(x,0,.074),(x,0,.31),.146,.304,'a56c42',.014)
        beam(m,(x,-.221,.31),(x,.221,.31),.204,.081,'98623e',.012,wear=.002)
        beam(m,(x*.86,0,.194),(x*.59,0,.349),.066,.075,'99613a',.009)
        beam(m,(s*.852,-.081,.183),(s*.852,.081,.183),.026,.061,'643d24',.006)
        for j in (-1,1):
            fastener(m,(x,j*.151,.173),(0,j,0),.023)
            fastener(m,(x,j*.114,.468),(0,0,1),.014)
        drift(m,(x-.093,.201,.102),(x+.086,.199,.103),.039,.024,7)
        drift(m,(x-.094,-.199,.101),(x+.081,-.206,.101),.036,.019,6)
        drift(m,(s*1.04,-.176,.468),(s*1.031,.198,.469),.042,.026,9)
    for a,b,y,w,h in [(-1.074,-.27,.196,.054,.047),(-.46,.451,.201,.038,.029),(.294,1.07,.19,.055,.044),
                      (-1.06,-.69,-.189,.036,.02),(-.72,-.49,-.201,.022,.012),(.53,1.063,-.193,.03,.024),(.18,.48,-.205,.016,.01)]:
        drift(m,(a,y,.467),(b,y,.468),w,h)


def split(m,x,z,r,angle,arc):
    rng = m.rng
    a,b = -.283+rng.uniform(-.035,.035),.283+rng.uniform(-.03,.03)
    tilt = rng.uniform(-.055,.055)
    shift = rng.uniform(-.014,.014)
    grain_angle = 23*x + z*57
    mid = angle+arc/2
    cuts = max(4,round(arc*2.45))
    rays = [angle+i*arc/cuts for i in range(cuts+1)]
    rad = [r*rng.uniform(.956,1.035) for _ in rays]
    tinting = rng.choice(['ca945c','e2ac6b','e8bb82','d49961','f4c888','d9a773'])
    bark = rng.choice(['6d4730','775338','815d43','946949','6e503c'])
    v0 = rng.uniform(0,.32)
    def point(d, dx, dz):
        return Vector((x+dx+tilt*d, d+shift+dx*.08, z+dz))
    def section(d, side):
        def ray(t,s):
            return point(d,cos(t)*s,sin(t)*s)
        inner = [ray(t,v-.011) for t,v in zip(rays,rad)]
        outer = [ray(t,v) for t,v in zip(rays,rad)]
        core = ray(mid,.007)
        def rings(p):
            dx,dy = (p.x-x-tilt*d)/r,(p.z-z)/r
            return (.5+.42*(dx*cos(grain_angle)-dy*sin(grain_angle)),.5+.42*(dy*cos(grain_angle)+dx*sin(grain_angle)))
        for j in range(cuts):
            points = [core,inner[j],inner[j+1]][::side]
            m.face('end',points,tinting,[rings(p) for p in points])
            points = [inner[j],outer[j],outer[j+1],inner[j+1]][::side]
            m.face('bark',points,bark,[rings(p) for p in points])
        return [core,inner[0],*outer,inner[-1]]
    front,back = section(a,1),section(b,-1)
    for j in range(len(front)):
        k = (j+1)%len(front)
        wood = j==0 or k==0
        color = tint(tinting,.92) if wood else bark
        lo,hi = (v0,v0+.54) if wood else ((j-1)/(cuts+2),j/(cuts+2))
        m.face('wood' if wood else 'bark',[front[j],back[j],back[k],front[k]],color,[(0,lo),(1,lo),(1,hi),(0,hi)])


def logs(m):
    for side in (-1,1):
        beam(m,(-.744,side*.177,.044),(.744,side*.177,.044),.104,.088,'946241',.012)
        beam(m,(side*.692,-.23,.122),(side*.692,.23,.122),.091,.096,'815135',.01)
    for row,count in enumerate((5,4,3,2)):
        for i in range(count):
            x = (i-(count-1)*.5)*.262+m.rng.uniform(-.007,.007)
            z = .21+.217*row+m.rng.uniform(-.005,.005)
            r = m.rng.uniform(.121,.134)
            n = m.rng.choice([2,2,3,3,4])
            phase = m.rng.uniform(0,tau)
            angles = [phase+j*tau/n+m.rng.uniform(-.24,.24) for j in range(n)]
            for start,end in zip(angles,angles[1:]+[angles[0]+tau]):
                split(m,x,z,r,start+.019,end-start-.038)
            for side in (-1,1):
                if row==3 or (row and i in (0,count-1) and side==(1 if i else -1)):
                    offset = side*r*(.35 if row==3 else .74)
                    h = z+sqrt(r**2-offset**2)-.006
                    drift(m,(x+offset,-.283,h),(x+offset*.94,.277,h),.074 if row==3 else .045,.037 if row==3 else .021,9)


def fieldstone(m,lo,hi,z,h,radial,depth,color):
    rng = m.rng
    plan = [(0,.11),(.07,0),(.46,-.01),(.89,.025),(1,.145),(1,.82),(.82,1),(.53,.99),(.15,1),(0,.78)]
    plan = [(u+rng.uniform(-.031,.031),v+rng.uniform(-.069,.069)) for u,v in plan]
    layers = []
    for scale,level in [(.8,0),(.99,.16),(1,.69),(.86,.94),(.61,1)]:
        ring = []
        for u,v in plan:
            a = lo+(hi-lo)*(.5+(u-.5)*scale)+rng.uniform(-.005,.005)
            r = radial + (.5-v)*depth*scale+rng.uniform(-.007,.007)
            height = z+h*level+rng.uniform(-.008,.008)
            ring.append(Vector((cos(a)*r,sin(a)*r,max(0,height))))
        layers.append(ring)
    start = rng.uniform(.01,.24)
    phase = rng.random()*tau
    def planar(p):
        return (.5+(p.x-radial*cos((hi+lo)*.5))*1.38, .5+(p.y-radial*sin((hi+lo)*.5))*1.38)
    for i,ring in enumerate(layers):
        if i in (0,4):
            points = ring if i else ring[::-1]
            m.face('stone',points,color,[planar(p) for p in points])
        if not i:
            continue
        for j in range(len(ring)):
            prev = layers[i-1]
            points = [prev[j-1],prev[j],ring[j],ring[j-1]]
            s = ((j-1)%len(ring))%5
            def uv(p, side):
                return (start+.148*(s+side), .25+.1*cos(phase)+1.65*p.z)
            def pigment(p):
                heat = max(0,min(1,(.692-hypot(p.x,p.y))/.108))
                return tuple(c*(1-heat*k) for c,k in zip(rgb(color),(.05,.4,.56)))
            m.face('stone',points,[pigment(p) for p in points],[planar(p) if i==4 else uv(p,k) for p,k in zip(points,(0,1,1,0))])


def burnt(m,a,b,r):
    rng = m.rng
    a,b = Vector(a),Vector(b)
    axis = (b-a).normalized()
    x = Vector((0,0,1)).cross(axis).normalized()
    y = axis.cross(x)
    n = 13
    radii = [rng.uniform(.86,1.115)*r for _ in range(n)]
    color = rng.choice(['71625a','584e4a','554137','58443e'])
    for i,(t,s) in enumerate(((0,.81),(.044,1),(.38,.94),(.67,.87),(.94,.92),(1,.79))):
        ring = []
        for j,rad in enumerate(radii):
            f = tau*j/n
            pos = a.lerp(b,t) + axis*rng.uniform(-.009,.009)
            ring.append(pos+(x*cos(f)+y*sin(f))*s*rad*rng.uniform(.965,1.06))
        if i in (0,5):
            points = ring if i else ring[::-1]
            m.face('char',points,'866457',[(.5+.29*cos(tau*j/n),.5+.44*sin(tau*j/n)) for j in range(n)])
        if i:
            for j in range(n):
                k = (j+1)%n
                m.face('char',[prev[j],prev[k],ring[k],ring[j]],color,[(last,j/n),(last,(j+1)/n),(t,(j+1)/n),(t,j/n)])
        prev,last = ring,t


def firepit(m):
    rng = m.rng
    colors = ['928b80','797573','968b80','a8a19a','877f79','777779','a99c8e','999594']
    for row,n in enumerate((14,13)):
        angles = [j*tau/n+row*.21+rng.uniform(-.034,.034) for j in range(n)]
        for a,b in zip(angles,angles[1:]+[angles[0]+tau]):
            fieldstone(m,a+.002,b-.002,.121*row,rng.uniform(.137,.175) if row else .142,
                       rng.uniform(.652,.683),rng.uniform(.226,.269),rng.choice(colors))
    m.spin([(.57,.009,'322820'),(.606,.031,'4b4542'),(.578,.063,'544d48'),(.513,.084,'6c5c54')],32,kind='ash',wobble=.04)
    for i in range(63):
        a,r = i*2.4,sqrt((i+.5)/63)*.511
        p = Vector((cos(a)*r,sin(a)*r,.077))
        s = rng.uniform(.02,.062)
        c = rng.choice(['9d7963','4d443f','514c49','846a5a'])
        m.spin([(s,-.012,c),(.89*s,.26*s,c),(.53*s,.67*s,c)],6,p,kind='ash',wobble=.26)
    for a,b,r in [((-.315,-.314,.133),(.387,-.134,.15),.077),((-.407,.096,.146),(.381,.216,.137),.086),
                  ((-.12,-.423,.192),(-.283,.282,.228),.065),((.287,-.343,.21),(.092,.372,.277),.075),
                  ((-.32,.201,.294),(.314,-.123,.326),.067)]:
        burnt(m,a,b,r)


def verify(name, raw):
    header, version, size, length = struct.unpack_from('<4sIII',raw)
    assert (header,version,size)==(b'glTF',2,len(raw))
    doc = json.loads(raw[20:20+length])
    assert doc['nodes']==[dict(mesh=0,name=name)] and not doc.get('extensionsUsed')
    assert len(doc['meshes'][0]['primitives'])==1
    assert all(i['mimeType']=='image/png' and 'bufferView' in i for i in doc['images'])
    mat = doc['materials'][0]
    assert 'normalTexture' in mat and {'metallicRoughnessTexture','baseColorTexture'} <= mat['pbrMetallicRoughness'].keys()
    assert ('emissiveTexture' in mat)==(name in ('spotlight','firepit'))
    prim = doc['meshes'][0]['primitives'][0]
    def read(i):
        field = doc['accessors'][i]
        view = doc['bufferViews'][field['bufferView']]
        offset = 28 + length + field.get('byteOffset',0) + view.get('byteOffset',0)
        dtype = {5123:'<u2',5125:'<u4',5126:'<f4'}[field['componentType']]
        return np.frombuffer(raw,dtype,view['byteLength']//np.dtype(dtype).itemsize,offset).reshape(field['count'],-1)
    attr = prim['attributes']
    assert 'COLOR_0' in attr
    pos = read(attr['POSITION'])
    uv = read(attr['TEXCOORD_0'])
    idx = read(prim['indices']).reshape(-1,3)
    assert idx.max()<len(pos) and np.isfinite(pos).all() and uv.min()>=0 and uv.max()<=1
    for tag in ('TANGENT','NORMAL'):
        assert np.allclose(np.linalg.norm(read(attr[tag])[:,:3],axis=1),1,atol=.001)
    a,b,c = pos[idx].transpose(1,0,2)
    assert np.all(np.linalg.norm(np.cross(b-a,c-a),axis=1)>1e-10)
    assert pos[:,1].min()==0
    print(name,size,'bytes',len(idx),'triangles',len(pos),'vertices',pos.min(0),pos.max(0),flush=True)


if __name__ == '__main__':
    props = {'spotlight':spotlight,'bench':bench,'logs':logs,'firepit':firepit}
    assert bpy.app.background and bpy.context.mode=='OBJECT' and bpy.context.scene.unit_settings.scale_length==1
    for name in sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else props:
        model = Model(name)
        props[name](model)
        model.export()
