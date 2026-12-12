import json
import struct
import sys
from functools import lru_cache
from math import cos, sin, pi, tau, sqrt, hypot
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fireside import Model, tile, indexed, tint, split, out, size


snow = 'f6fbff'
ice = 'c5daec'
fir = 'ac633c'
heart = '79412b'
soot = '45281e'
cream = 'e2be89'
oak = 'c58b54'
iron = '36353a'
brass = 'c88c43'
gold = 'ffcf77'
slate = '707077'


def hearth(tag, w, h):
    y, x = np.mgrid[:h, :w]
    u, v = (x+.5)/w, (y+.5)/h
    dust = np.random.default_rng(92).normal(size=x.shape)
    edge = np.minimum(np.minimum(u,1-u),np.minimum(v,1-v))
    if tag == 'wick':
        glow = 1.24-1.32*np.hypot(1.12*(u-.5),1.4*(v-.5))
    else:
        glow = .67 + .09*np.sin(3.5*u+v) + .16*np.cos(5*(v-.4))
        glow -= .23*np.exp(-edge*23) + .13*(1-v)**5
        if tag == 'den':
            s = np.abs(u-.31)
            glow += .23*np.exp(-10*np.hypot(s,v-.51))
            shade = (s < .07+.3*(.64-v)) & (v>.5) & (v<.64)
            glow = np.where(shade,.655+.132*np.cos(16*(v-.44))+.04*np.sin(s*212),glow)
            glow -= .47*((v<.498)&(s<.009))+.32*((v<.17)&(s<.06))
            glow -= .48*((v<.14)&(u<.48))
            for i in range(7):
                dx,dy = u-.77,v-.14
                ang = 1.01-.32*i
                dx,dy = dx*cos(ang)+dy*sin(ang),dy*cos(ang)-dx*sin(ang)
                glow *= 1-.63*np.exp(-((dx/.018)**2+((dy-.061)/.079)**2))
            glow *= np.where((abs(u-.77)<.045+.13*v)&(v<.115),.32,1)
        else:
            glow += .14*np.cos(7*(u-.5))
        if tag in ('den','linen'):
            s = np.minimum(u,1-u)
            drape = .074 + .33*(v-.29)**2 + .019*np.sin(10*v+5*u)
            pleat = 26*s/drape
            fold = .55 + .1*np.cos(pleat) + .043*np.sin(pleat*2.06) + .036*np.cos(pleat*.5)
            fold += .24*v + .05*np.cos(6*v)
            fold -= .26*(abs(v-.32)<.017)
            glow = np.where(s<drape,fold-.24*np.exp(-edge*23),glow)
            glow *= 1-.42*np.exp(-64*abs(drape-s))
        if tag == 'loft':
            x,y = (u-.587)*4.3,(v-.642)*3.13
            radius = np.hypot(x,y)
            angle = (np.arctan2(x,y)*7+pi)%tau-pi
            facet = np.abs(angle)/7
            extent = .287/(np.cos(facet)+3.94*np.sin(facet))
            paper = .417+.178*(angle<0)+.225*(1-radius/.287)
            holes = (np.abs(np.sin(38*radius))<.5)&(np.abs(angle)<.35)
            glow = np.where((np.abs(x)<.005)&(y>0),.32,glow)
            glow = np.where(radius<extent,np.where(holes,1,paper),glow)
        glow += .009*dust
    return 246+3*dust, 46+2*dust, 0, np.clip(glow,0,1), .006*dust, .006*dust


def palette():
    dim = 1024
    layout = [('wood',0,0,1024,512), ('end',0,512,256,256), ('stone',256,512,256,256),
              ('snow',512,512,256,256), ('metal',768,512,256,128), ('bark',768,640,256,128),
              ('den',0,768,256,256), ('linen',256,768,256,256), ('loft',512,768,256,256), ('wick',768,768,256,256)]
    atlas = np.zeros((6,dim,dim))
    rect = {}
    for tag,x,y,w,h in layout:
        rect[tag] = tuple(v*size/dim for v in (x+9,y+9,w-18,h-18))
        layers = hearth(tag,w,h) if y==768 else tile(tag,w,h)
        for channel,data in zip(atlas,layers):
            channel[y:y+h,x:x+w] = data
    tone,rough,metal,glow,dx,dy = atlas
    mat = bpy.data.materials.new('Solstue • heartwood & candlelight')
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    inputs = nodes.get('Principled BSDF').inputs
    def texture(tag, values, colors, linear=True):
        node = nodes.new('ShaderNodeTexImage')
        node.image = indexed('Cabin '+tag, values, colors)
        if linear:
            node.image.colorspace_settings.name = 'Non-Color'
        return node.outputs['Color']
    shade = np.clip(np.rint(tone/5),0,51)
    link(texture('albedo',shade,np.arange(52)[:,None]*np.full((1,3),5),False),inputs['Base Color'])
    packed = np.clip(np.rint(rough/12),0,21) + 22*np.clip(np.rint(metal/25),0,10)
    split_color = nodes.new('ShaderNodeSeparateColor')
    link(texture('finish',packed,[(255,r*12,m*25) for m in range(11) for r in range(22)]),split_color.inputs[0])
    link(split_color.outputs['Green'],inputs['Roughness'])
    link(split_color.outputs['Blue'],inputs['Metallic'])
    values = np.array([-.92,-.67,-.48,-.32,-.205,-.125,-.057,0,.057,.125,.205,.32,.48,.67,.92])
    bins = (values[1:]+values[:-1])*.5
    xy = np.digitize(dx*.75,bins) + len(values)*np.digitize(dy*.75,bins)
    normals = np.array([(x,y,1) for y in values for x in values])
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    normal = nodes.new('ShaderNodeNormalMap')
    link(texture('relief',xy,127.5*(1+normals)),normal.inputs['Color'])
    link(normal.outputs[0],inputs['Normal'])
    ramp = [(0,0,0),(114,36,6),(214,87,13),(255,157,43),(255,218,126),(255,246,194)]
    hues = np.stack([np.interp(np.linspace(0,5,96),np.arange(6),v) for v in zip(*ramp)],axis=1)
    link(texture('embers',np.rint(glow*95),hues,False),inputs['Emission Color'])
    inputs['Emission Strength'].default_value = 2.1
    return mat, rect


class Cabin(Model):
    def __init__(self):
        self.name = 'Solstue'
        self.mat, self.rect = palette()
        self.points = {}
        self.faces = []
        self.uv = []
        self.colors = []
        self.rng = Random(492)
        self.place()

    def place(self, x=0, y=0, z=0, turn=0):
        self.origin = Vector((x,y,z))
        self.along = Vector((cos(turn),sin(turn),0))
        self.back = Vector((-sin(turn),cos(turn),0))

    def face(self, kind, points, color, uv=None):
        if len(points)>4:
            center = sum(map(Vector,points),Vector())/len(points)
            mid = np.mean(uv,axis=0)
            for i,p in enumerate(points):
                self.face(kind,[center,points[i-1],p],color,[mid,uv[i-1],uv[i]])
            return
        points = [self.origin+self.along*x+self.back*y+Vector((0,0,z)) for x,y,z in points]
        super().face(kind,points,color,uv)

    def export(self):
        mesh = bpy.data.meshes.new(self.name)
        points = np.asarray(list(self.points))
        mesh.from_pydata(points,[],self.faces,shade_flat=False)
        assert not mesh.validate(verbose=True)
        mesh.set_sharp_from_angle(angle=pi*.32)
        mesh.materials.append(self.mat)
        uv = mesh.uv_layers.new(name='Joinery')
        uv.uv.foreach_set('vector',np.array(self.uv,dtype='f').ravel())
        mesh.update()
        bvh = BVHTree.FromPolygons(points,self.faces)
        samples = []
        for i in range(16):
            r = sqrt((i+.5)/16)
            samples.append(Vector((r*cos(2.4*i),r*sin(2.4*i),sqrt(1-r*r))))
        @lru_cache(None)
        def ambient(index, n):
            n = Vector(n)
            p = Vector(points[index])+n*.0014
            q = n.to_track_quat('Z','Y')
            hits = [bvh.ray_cast(p,q@d,.59)[3] for d in samples]
            return 1-.66*sum(1/(1+4*hit) for hit in hits if hit is not None)/len(samples)
        ao = [ambient(loop.vertex_index,tuple(c.vector)) for c,loop in zip(mesh.corner_normals,mesh.loops)]
        values = np.ones((len(ao),4),dtype='f')
        values[:,:3] = np.array(self.colors)*np.array(ao)[:,None]/255
        colors = mesh.color_attributes.new(name='Patina',type='BYTE_COLOR',domain='CORNER')
        colors.data.foreach_set('color_srgb',values.ravel())
        obj = bpy.data.objects.new(self.name,mesh)
        bpy.context.collection.objects.link(obj)
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        with TemporaryDirectory() as directory:
            path = Path(directory)/'cabin.glb'
            bpy.ops.export_scene.gltf(filepath=str(path),export_format='GLB',use_selection=True,export_yup=True,
                export_animations=False,export_vertex_color='ACTIVE',export_tangents=True)
            raw = path.read_bytes()
        verify(raw)
        (out/path.name).write_bytes(raw)


def verify(raw):
    header, version, length, n = struct.unpack_from('<4sIII',raw)
    assert (header,version,length)==(b'glTF',2,len(raw))
    doc = json.loads(raw[20:20+n])
    assert len(doc['nodes'])==len(doc['meshes'])==len(doc['meshes'][0]['primitives'])==1
    assert all(i['mimeType']=='image/png' and 'bufferView' in i for i in doc['images'])
    mat = doc['materials'][0]
    assert {'emissiveTexture','normalTexture'} <= mat.keys()
    assert {'metallicRoughnessTexture','baseColorTexture'} <= mat['pbrMetallicRoughness'].keys()
    prim = doc['meshes'][0]['primitives'][0]
    def read(i):
        field = doc['accessors'][i]
        view = doc['bufferViews'][field['bufferView']]
        offset = 28+n+field.get('byteOffset',0)+view.get('byteOffset',0)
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
    assert -.3<pos[:,1].min()<0 and len(idx)<100000
    print('cabin',length,'bytes',len(idx),'triangles',len(pos),'vertices',pos.min(0),pos.max(0),mat,flush=True)


def beam(a, b, width, depth, c, bevel=.012, kind='wood'):
    a,b = Vector(a),Vector(b)
    axis = (b-a).normalized()
    x = Vector((0,0,1)).cross(axis).normalized() if abs(axis.z)<.999 else Vector((1,0,0))
    y = axis.cross(x)
    length = (b-a).length
    e = min(bevel,width*.32,depth*.32)
    w,d = width/2,depth/2
    coords = [(w,d-e),(w-e,d),(-w+e,d),(-w,d-e),(-w,-d+e),(-w+e,-d),(w-e,-d),(w,-d+e)] if e else [(w,d),(-w,d),(-w,-d),(w,-d)]
    n = len(coords)
    rings = [[v+x*i+y*j for i,j in coords] for v in (a,b)]
    for side,ring in zip((-1,1),rings):
        uv = [(.5+.85*i/max(width,depth),.5+.85*j/max(width,depth)) for i,j in coords]
        m.face('end' if kind=='wood' else kind,ring[::side],tint(c,.9),uv[::side])
    u = min(.96,length/(2.9 if kind=='wood' else .78))
    for j in range(n):
        k = (j+1)%n
        span = hypot(coords[j][0]-coords[k][0],coords[j][1]-coords[k][1])
        v = min(.96,span/(1.18 if kind=='wood' else .56))
        p,q = rng.random()*(1-u),rng.random()*(1-v)
        m.face(kind,[rings[0][j],rings[0][k],rings[1][k],rings[1][j]],c,[(p,q),(p,q+v),(p+u,q+v),(p+u,q)])


def across(x,y,z,l,d,h,c,e=.01,kind='wood'):
    beam((x-l/2,y,z),(x+l/2,y,z),d,h,c,e,kind)


def post(x,y,z0,z1,w,d,c,e=.01,kind='wood'):
    beam((x,y,z0),(x,y,z1),w,d,c,e,kind)


def bolt(x,y,z,r=.018):
    m.spin([(r,0,iron),(r,.36*r,brass),(.73*r,.57*r,gold)],6,(x,y,z),(0,-1,0),pi/6)


def drift(a,b,w,h,n=9):
    a,b = Vector(a),Vector(b)
    side = Vector((0,0,1)).cross(b-a).normalized()
    phase = rng.uniform(0,tau)
    for i in range(n+1):
        t = .5-.5*cos(pi*i/n)
        root = a.lerp(b,t)
        r = (.05+.95*max(0,sin(pi*i/n))**.65)*(1+.16*cos(17*t+phase)+.1*sin(29*t))
        ring = [root+side*(w*r*cos(tau*j/8)) + Vector((0,0,h*r*sin(tau*j/8))) for j in range(8)]
        if i:
            m.bridge('snow',last,ring,snow,snow,np.linspace(0,1,9),(i-1)/n,i/n)
        if i in (0,n):
            m.face('snow',ring if i else ring[::-1],snow,[(.5+.4*cos(tau*j/8),.5+.4*sin(tau*j/8)) for j in range(8)])
        last = ring


ridge = 5.56
pitch = .735
front = -1.81
rear = 2.61
wall = 3.16
terrace = -2.845


def powder():
    xs = [(-3.68,.002),(-3.77,.047),(-3.799,.116),(-3.771,.22),(-3.68,.302)]
    xs += [(i*.12,.34) for i in range(-30,31)]
    xs += [(-x,h) for x,h in xs[:5][::-1]]
    ys = [(-3.105,.001),(-3.185,.045),(-3.223,.14),(-3.197,.235),(-3.127,.308)]
    ys += [(-3.04+.14*i,.34) for i in range(43)]
    ys += [(-y-.2,h) for y,h in ys[:5][::-1]]
    grid = []
    for i,(x,hx) in enumerate(xs):
        row = []
        for j,(y,hy) in enumerate(ys):
            q = x + .032*sin(3*y+1.4*x) + .025*sin(9*y+2*x) + .014*cos(15*y+x)
            t = y + .026*cos(3*x+4*y) + .024*sin(8*x-2*y) + .018*cos(13*x+y)
            h = hx*hy/.34
            h *= 1+.135*sin(x*3+y*.91)+.093*cos(3*y+2*x)+.07*cos(x*4.7-5*y)+.032*cos(13*y-7*x)
            h += (hx*hy)**.5*(.43*cos(1.4*x+2*y)**6+.22*sin(3*x-4*y)**8)*(.25+.75*(abs(x)/3.8)**3)
            z = ridge-pitch*sqrt(min(abs(q),3.65)**2+.021)+h
            shade = tint(snow,.78+.22*min(1,h*4.2))
            row.append(((q,t,z),shade,((i+.1)/len(xs),(j+.1)/len(ys))))
            if i and j:
                points,colors,uv = zip(grid[-1][j-1],grid[-1][j],row[j],row[j-1])
                m.face('snow',points[::-1],list(colors[::-1]),uv[::-1])
        grid.append(row)
    for i in range(len(xs)-1):
        for j in (0,-1):
            a,b = grid[i][j][0],grid[i+1][j][0]
            p,q = [(max(-3.61,min(3.61,x)),(-3.05 if j==0 else 2.85),z-.043) for x,y,z in [a,b]]
            s = 1 if j==0 else -1
            m.face('snow',[a,b,q,p][::-s],ice,[(0,0),(1,0),(1,1),(0,1)])
    for i in (0,-1):
        for j in range(len(ys)-1):
            a,b = grid[i][j][0],grid[i][j+1][0]
            p,q = [(x*.958,max(-3.05,min(2.85,y)),z-.05) for x,y,z in [a,b]]
            s = 1 if i==0 else -1
            m.face('snow',[a,b,q,p][::s],ice,[(0,0),(1,0),(1,1),(0,1)])


def icicles(x,y,z,count):
    for j in range(count):
        r = rng.uniform(.009,.024)
        h = rng.uniform(.055,.235)
        m.spin([(.002,-h,'92b2cb'),(.58*r,-.39*h,'c0deeb'),(r,-.02,ice),(r,.053,snow)],6,(x,y,z),kind='snow',wobble=.13)
        y += rng.uniform(.049,.114)


def roof():
    powder()
    for s in (-1,1):
        def rake(a,b,y,w,d,drop,c,e=.008):
            beam((s*a,y,ridge-pitch*a-drop),(s*b,y,ridge-pitch*b-drop),w,d,c,e)
        rake(-.034,3.675,-.1,6.02,.147,.072,heart)
        for j in range(19):
            x = (j+.5)*.191
            beam((x*s,-3.112,ridge-pitch*x-.148),(x*s,2.91,ridge-pitch*x-.148),.176,.054,tint(fir,rng.uniform(.72,1)),.006)
        for y in (-2.87,-2.26,-1.58,-.89,-.2,.49,1.18,1.87,2.56):
            rake(-.02,3.587,y,.135,.149,.234,heart)
        beam((s*3.615,-3.15,2.765),(s*3.615,2.95,2.765),.138,.234,fir)
        beam((s*3.685,-3.137,2.795),(s*3.685,2.943,2.795),.053,.057,cream)
        for y in [-3.094,2.894]:
            sign = -1 if y<0 else 1
            rake(-.049,3.695,y,.132,.243,.132,fir)
            rake(-.038,3.68,y+.073*sign,.049,.051,.211,cream)
            rake(-.008,3.702,y+.075*sign,.056,.061,.053,heart)
        for y in (-2.954,-2.365,-1.13,.75,2.07):
            icicles(s*3.75,y,2.936,rng.randint(2,6))
    for x in (-2.81,-1.27,0,1.27,2.81):
        beam((x,-3.218,ridge-pitch*abs(x)-.334),(x,2.975,ridge-pitch*abs(x)-.334),.201,.225,heart)
        across(x,-3.22,ridge-pitch*abs(x)-.333,.152,.018,.178,oak,.002)
        bolt(x,-3.231,ridge-pitch*abs(x)-.333,.022)
    for s in (-1,1):
        for x in (.566,1.956,3.225):
            for t in (-1,0,1):
                u = x+.118*t
                z = ridge-pitch*u-.128
                a = Vector((s*u,-3.163,z))
                dx = Vector((.068*s,0,-.05))*(1 if not t else .64)
                dy = Vector((.027*s,0,.037))*(1 if not t else .64)
                m.face('wood',[a-dx,a-dy,a+dx,a+dy][::s],cream if not t else oak,[(0,.5),(.5,0),(1,.5),(.5,1)])


def chimney():
    m.place(-1.93,.55)
    post(0,0,3.59,5.919,.65,.705,'4f4944',.025,'stone')
    colors = ['97867a','716867','796f68','887e79','928a80','a49987','75706c','796257']
    for j in range(10):
        z = 4.056+j*.185
        for k in range(4):
            m.place(-1.93,.55,turn=pi*k/2)
            y = .354 if k%2 else .382
            half = .359 if k%2==0 else .383
            p = rng.uniform(-.12,.12) if (j+k)%2==0 else rng.choice([-.207,.197])
            r = .064 if (j+k)%2 else 0
            for a,b in [(-half+r,p),(p,half-r)]:
                across((a+b)/2,-y+.046,z,b-a-.009,rng.uniform(.102,.122),rng.uniform(.169,.183),rng.choice(colors),.024,'stone')
    m.place(-1.93,.55)
    for z,w,h,c,kind in [(5.849,.776,.085,slate,'stone'),(5.928,.864,.094,'655c57','stone'),(5.99,.885,.046,iron,'metal'),(6.027,.811,.057,snow,'snow')]:
        across(0,0,z,w,w+.055,h,c,.015,kind)
    for y in [-.331,.334]:
        drift((-.398,y,6.043),(.39,y,6.043),.129,.082)
    m.spin([(.279,6.008,iron),(.279,6.068,iron),(.248,6.1,slate),(.232,6.236,iron),(.253,6.255,slate),(.255,6.3,iron),(.201,6.3,iron),(.199,6.08,'181716')],20)
    m.place()


def walls():
    across(0,(front+rear)/2,1.672,6.223,rear-front-.093,2.86,soot)
    for k in range(4):
        m.place(*[(0,front),(wall,.4),(0,rear),(-wall,.4)][k],turn=k*pi/2)
        length = 6.32 if k%2==0 else 4.42
        across(0,0,.094,length,.186,.453,'5e5954',.018,'stone')
        for row in range(2):
            n = round(length/.55)+row
            divisions = [-length/2]+[length*(i/n-.5)+rng.uniform(-.105,.105) for i in range(1,n)]+[length/2]
            for a,b in zip(divisions,divisions[1:]):
                across((a+b)/2,-.051,-.042+row*.222,b-a-.011,rng.uniform(.133,.189),.218,rng.choice(['736b62','948779','7b736f','958984','6b6866']),.029,'stone')
        across(0,0,.364,length+.265,.278,.159,heart,.018)
        for j in range(14):
            z = .544+j*.197
            l = length+(.429 if (j+k)%2 else .114)
            c = tint(fir,rng.uniform(.88,1.118))
            across(0,rng.uniform(-.008,.008),z,l,.197,.196,c,.023)
            if (j+k)%2:
                for s in (-1,1):
                    across(s*(l/2-.018),0,z,.042,.202,.193,tint(oak,rng.uniform(.85,1.066)),.022)
        if k%2:
            for x in (-1.079,1.052):
                window(x,1.869,1.347,1.314,'den' if x<0 else 'linen')
            continue
        for j in range(-15,16):
            x = j*.195
            top = ridge-pitch*abs(x)-.103
            post(x,0,3.148,top,.193,.166,tint(fir,rng.uniform(.79,1.04)))
            if j%2:
                post(x+.097,-.092,3.22,top-.023,.053,.058,heart,.006)
        across(0,-.03,3.137,6.455,.224,.194,heart)
        across(0,-.126,3.223,6.126,.078,.06,oak)
        loft()
        for s in (-1,1):
            window(s*1.94,1.892,1.659,1.399,'den' if (s<0)==(k==0) else 'linen')
        if k==0:
            door()
        else:
            window(0,2.025,.904,.954,'linen')
    m.place()


def glass(tag,x,y,z,w,h):
    m.face(tag,[(x+w*i,y,z+h*j) for i,j in ((-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5))],'b26324',[(0,0),(1,0),(1,1),(0,1)])


def window(x,z,w,h,tag):
    glass(tag,x,-.149,z,w,h)
    across(x,-.094,z,w+.22,.096,h+.195,soot)
    for s in (-1,1):
        post(x+s*(w/2+.055),-.151,z-h/2-.067,z+h/2+.085,.113,.137,oak)
        post(x+s*w/2,-.174,z-h/2,z+h/2,.052,.086,cream,.005)
        across(x,-.161,z+s*(h/2+.047),w+.275,.135,.102,oak)
        across(x,-.173,z+s*h/2,w+.049,.082,.052,cream,.005)
        for f in (-1,1):
            bolt(x+s*(w/2+.064),-.221,z+f*(h/2-.064),.012)
    across(x,-.198,z-h/2-.112,w+.39,.29,.073,heart)
    across(x,-.175,z+h/2+.136,w+.382,.219,.079,heart)
    across(x,-.207,z+h/2+.1,w+.322,.15,.04,cream,.004)
    for i in (-1,0,1) if w>1.15 else (0,):
        post(x+i*w/4,-.171,z-h/2,z+h/2,.068 if i==0 else .029,.057,cream if i==0 else oak,.004)
    for i in [-1,1]:
        across(x,-.175,z+i*h/6,w,.053,.033,oak,.004)
    drift((x-w/2-.173,-.278,z-h/2-.07),(x+w/2+.155,-.28,z-h/2-.073),.069,.042,11)
    drift((x-w/2-.175,-.192,z+h/2+.17),(x+w/2+.177,-.191,z+h/2+.174),.107,.059,12)


def loft():
    w = 1.044
    shape = [(-w,3.451),(w,3.451),(w,4.203),(0,4.971),(-w,4.203)]
    m.face('loft',[(x,-.15,z) for x,z in shape],'ab5c23',[(.5+x/2.1,(z-3.45)/1.53) for x,z in shape])
    across(0,-.157,3.401,2.373,.154,.121,oak)
    across(0,-.198,3.338,2.516,.259,.073,heart)
    across(0,-.192,3.459,2.165,.051,.045,cream)
    across(0,-.181,4.185,2.155,.078,.061,cream)
    across(0,-.176,3.815,2.101,.066,.034,oak)
    post(0,-.179,3.452,4.975,.08,.076,cream)
    for s in (-1,1):
        post(s*w,-.173,3.433,4.246,.081,.128,cream)
        post(s*(w+.07),-.154,3.374,4.22,.102,.131,oak)
        for x in (.36,.708):
            post(s*x,-.182,3.463,4.978-pitch*x,.04,.069,oak,.005)
        for h,d,c,l in [(4.974,.063,cream,1.069),(5.053,.107,oak,1.224),(5.129,.067,heart,1.294)]:
            beam((0,-.171,h),(s*l,-.171,h-pitch*l),.159,d,c,.008)
        bolt(s*(w+.067),-.224,3.542)
    drift((-1.19,-.263,3.375),(1.243,-.26,3.374),.062,.055,13)


def door():
    post(0,-.112,.46,2.782,1.33,.158,soot)
    for i in range(8):
        post((i-3.5)*.132,-.189,.51,2.573,.131,.091,tint('51706a',rng.uniform(.85,1.1)),.008)
    for s in (-1,1):
        post(.603*s,-.186,.45,2.716,.123,.178,oak)
        post(.535*s,-.234,.48,2.637,.054,.099,cream,.004)
        post(.49*s,-.236,.524,2.565,.084,.052,'35524e',.007)
        for z in (.578,1.562,2.513):
            bolt(.609*s,-.278,z,.014)
    for z in (.57,1.461,2.511):
        across(0,-.235,z,.986,.054,.104,'385351')
    across(0,-.205,2.662,1.418,.178,.143,oak)
    across(0,-.202,2.767,1.566,.21,.089,heart)
    across(0,-.256,.496,1.204,.256,.058,heart)
    glass('linen',0,-.261,1.976,.761,.822)
    for s in (-1,1):
        post(.383*s,-.266,1.54,2.415,.05,.047,oak,.004)
        across(0,-.27,1.976+.412*s,.794,.052,.052,oak,.004)
    post(0,-.278,1.565,2.39,.039,.043,cream,.003)
    across(0,-.278,1.976,.756,.039,.038,cream,.003)
    for z in (.674,1.369,2.489):
        across(-.337,-.276,z,.474,.028,.05,iron,.005,'metal')
        for x in (-.471,-.231,-.138):
            bolt(x,-.294,z,.011)
    post(.397,-.269,1.204,1.491,.086,.043,iron,.006,'metal')
    m.spin([(.044,0,brass),(.049,.016,gold),(.024,.034,brass),(.022,.091,brass)],12,(.397,-.28,1.411),(0,-1,0))
    across(.32,-.374,1.411,.199,.043,.037,brass,.009,'metal')


def lantern():
    post(0,.184,-.19,.286,.143,.065,iron,.009,'metal')
    m.tube([(0,.184,.262),(0,.047,.303),(0,-.001,.283),(0,0,.189)],.023,iron,(1,0,0),8)
    m.spin([(.035,-.242,brass),(.039,-.223,iron),(.143,-.192,iron),(.145,-.175,brass),(.141,-.155,iron),(.109,-.144,iron)],12)
    m.spin([(.15,.134,iron),(.157,.157,brass),(.19,.164,iron),(.19,.177,iron),(.096,.21,iron),(.056,.24,brass),(.036,.261,iron)],12)
    n = 6
    for i in range(n):
        def corner(k,s):
            a = k*tau/n
            return Vector((s*cos(a),s*sin(a),.143 if s>.122 else -.151))
        a,b,c,d = corner(i,.116),corner(i+1,.116),corner(i+1,.151),corner(i,.151)
        m.face('wick',[a,b,c,d],'edac4b',[(0,0),(1,0),(1,1),(0,1)])
        m.tube([a,a.lerp(d,.12),a.lerp(d,.94),d],[.017,.011,.011,.017],iron,(1,0,0))
        for t in (.13,.82):
            m.tube([a.lerp(d,t),b.lerp(c,t)],.006,brass,(0,0,1))


def rail(l):
    across(0,0,.666,l,.083,.086,heart)
    across(0,0,1.225,l,.113,.091,heart)
    across(0,0,1.294,l+.025,.163,.053,oak)
    for s in (-1,1):
        beam((s*(l/2-.086),-.024*s,.695),(-s*(l/2-.086),-.024*s,1.191),.048,.076,fir,.007)
    post(0,-.059,.676,1.236,.102,.059,heart)
    for z in (.739,.956,1.175):
        bolt(0,-.09,z,.014)
    drift((-l/2+.04,0,1.321),(l/2-.078,0,1.324),.089,.073,12)


def porch():
    across(0,-2.448,.255,6.358,1.134,.246,soot)
    for j in range(8):
        across(0,-1.954-j*.142,.435,6.45,.139,.091,tint(oak,rng.uniform(.85,1.05)),.009)
    across(0,-2.989,.31,6.467,.126,.184,heart)
    for x in (-3.021,-.939,.939,3.021):
        post(x,terrace,-.185,.284,.368,.354,slate,.034,'stone')
        post(x,terrace,.45,3.051,.203,.21,fir,.016)
        for z,h,w,c,kind in [(.543,.137,.259,heart,'wood'),(.631,.046,.235,iron,'metal'),(2.69,.069,.237,heart,'wood'),(2.732,.023,.251,oak,'wood'),(2.82,.151,.258,heart,'wood')]:
            post(x,terrace,z-h/2,z+h/2,w,w,c,.01,kind)
        for z in (.553,2.814):
            bolt(x,terrace-.13,z,.022)
        for z in (.654,1.213):
            bolt(x,terrace-.105,z,.017)
    across(0,terrace,2.978,6.498,.208,.225,heart,.016)
    across(0,terrace-.079,3.082,6.309,.097,.061,oak)
    for s in (-1,1):
        beam((s*3.014,-2.837,2.302),(s*2.449,-2.837,2.902),.145,.151,oak)
        beam((s*.934,-2.837,2.437),(s*1.365,-2.837,2.903),.125,.136,oak)
        beam((s*3.014,-2.837,2.398),(s*3.014,-2.32,2.96),.118,.134,oak)
        beam((s*2.548,-2.814,3.07),(s*1.047,-2.814,4.50),.177,.163,heart)
        post(s*2.12,-2.814,3.068,3.707,.133,.153,heart)
        for x in (.939,3.021):
            bolt(s*x,terrace-.111,2.985,.029)
        m.place(.939*s,-3.132,2.188)
        lantern()
        m.place(1.98*s,terrace)
        rail(2.066)
        m.place(3.021*s,-2.34,turn=pi/2)
        rail(.962)
        m.place()
        drift((s*.924,-2.957,.469),(s*3.215,-2.989,.477),.117,.103,16)
        drift((s*3.13,-2.954,.472),(s*3.131,-1.958,.479),.139,.133,10)
    for s in (-1,1):
        for x in (1.365,2.478):
            a = Vector((s*x,terrace-.106,2.97))
            dx = Vector((.115,0,0))
            dy = Vector((0,0,.064))
            m.face('wood',[a-dx,a-dy,a+dx,a+dy],oak,[(0,.5),(.5,0),(1,.5),(.5,1)])
            bolt(a.x,a.y-.001,a.z,.024)
    for j in range(2):
        z = .159*(2-j)
        y = -3.18-j*.31
        across(0,y,z/2-.064,1.571,.309,z+.046,heart)
        across(0,y,z-.045,1.763,.344,.091,oak,.015)
        for s in (-1,1):
            drift((s*.578,y-.061,z-.004),(s*.882,y-.068,z+.002),.099,.064,7)
    for s in (-1,1):
        x = .945*s
        post(x,-3.495,-.128,.99,.142,.142,fir)
        post(x,-3.495,.912,.983,.182,.181,heart)
        post(x,-3.495,.976,1.052,.196,.195,oak)
        bolt(x,-3.567,.86)
        beam((x,-2.906,1.273),(x,-3.499,.935),.115,.092,heart)
        beam((x,-2.914,.735),(x,-3.482,.397),.082,.059,heart)
        drift((x,-3.479,.994),(x,-2.958,1.302),.063,.049,8)
        drift((x,-3.609,1.05),(x,-3.39,1.049),.134,.099,9)


def stack():
    m.place(-3.541,-.301,turn=-pi/2)
    for y in (-.16,.16):
        across(0,y,.053,1.736,.129,.169,heart)
    for x in (-.805,.805):
        beam((x,-.307,.166),(x,.3,.166),.112,.133,oak)
        post(x,-.165,.16,.964,.092,.118,fir)
        bolt(x,-.231,.909)
    for row,count in enumerate((6,5,6,5,4)):
        for j in range(count):
            x = .241*(j-(count-1)*.5)+rng.uniform(-.011,.011)
            z = .258+.199*row+rng.uniform(-.013,.013)
            r = rng.uniform(.114,.128)
            n = rng.choice([2,2,3,3,4])
            angle = rng.random()*tau
            angles = [angle+i*tau/n+rng.uniform(-.24,.24) for i in range(n)]
            for a,b in zip(angles,angles[1:]+[angles[0]+tau]):
                split(m,x,z,r,a+.016,b-a-.016)
            if row==4 or (row>=2 and j in (0,count-1)):
                drift((x,-.292,z+r-.021),(x,.269,z+r-.018),.11,.058,8)
    m.place()


if __name__=='__main__':
    assert bpy.app.background and bpy.context.mode=='OBJECT' and bpy.context.scene.unit_settings.scale_length==1
    m = Cabin()
    rng = m.rng
    for build in (walls,porch,roof,chimney,stack):
        build()
        print(build.__name__,sum(len(f)-2 for f in m.faces),flush=True)
    m.export()
