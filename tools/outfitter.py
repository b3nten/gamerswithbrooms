import sys
from math import cos, sin, pi, tau
from pathlib import Path
from random import Random

import bpy
import numpy as np
from mathutils import Vector as V, Matrix

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fireside import Model, beam, indexed, rgb, tile, tint, size


cream, red, green = 'fff1cf', 'd2382c', '225951'
ash, maple, walnut = 'ffc77a', 'e19b50', '97522d'
leather, saddle, welt = '8d4827', 'b56736', '562d1f'
iron, steel, silver = '323b40', '94a1a4', 'e6e6d9'
brass, gold = 'c28947', 'ffcf7b'
X, Y, Z = [V(v) for v in ((1,0,0),(0,1,0),(0,0,1))]


def finish(name):
    rect = {}
    tone, rough, metal, dx, dy = np.zeros((5,size,size))
    palette = [(i*4,)*3 for i in range(64)]
    atlas = [('wood',0,0,512,256),('metal',256,256,128,128),('hide',384,256,128,128),
             ('end',256,384,128,128),('duck',384,384,128,128)]
    atlas.append(('glaze' if name=='flask' else 'tartan' if name=='sled' else 'paint',0,256,256,256))
    rng = np.random.default_rng(881)
    for tag,x,y,w,h in atlas:
        rect[tag] = x+6,y+6,w-12,h-12
        s = np.s_[y:y+h,x:x+w]
        j,i = np.mgrid[:h,:w]
        grit = rng.normal(size=(h,w))
        if tag in ('wood','end','metal'):
            c,r,m,_,a,b = tile(tag,w,h)
            if tag=='wood':
                c,r,a,b = c+10,r*.78,a*.63,b*.63
            if tag=='metal' and name=='flask':
                c,r,a,b = 245+grit*4+rng.normal(size=(h,1))*6,r*.64,a*.36,b*.28
            tone[s],rough[s],metal[s],dx[s],dy[s] = np.clip(np.round(c/4),0,63),r,m,a,b
            continue
        if tag=='tartan':
            def stripe(t):
                k = t%80
                return np.select([abs(k-40)<2,abs(k-40)<5,abs(k-40)<14,abs(k-40)<17,
                                  abs(k-40)<20,abs(k-40)==23,abs(k-7)<2,k==74],
                                 [3,2,1,0,2,2,4,3],0)
            a,b = stripe(i),stripe(j)
            weave = np.cos((i-j)*pi/2)
            swatches = np.array([rgb(c) for c in ('cf3331','224448','202532','fff0c3','f2b45c')])
            c = 64
            for k in range(5):
                for l in range(k+1):
                    mask = ((a==k)&(b==l))|((a==l)&(b==k))
                    for mix in np.linspace(.08,.92,4):
                        for f in (.81,.98,1.14):
                            palette.append((swatches[k]*mix+swatches[l]*(1-mix))*f)
                    mix = np.rint(1.5+np.where(a==k,weave,-weave)*1.35)
                    tone[s][mask] = (c+3*mix+np.clip(np.rint(1+.59*grit),0,2))[mask]
                    c += 12
            rough[s],height = 229+grit*10,.18*weave+.14*grit
        else:
            if tag=='duck':
                thread = np.cos(i*pi*.6)*np.cos(j*pi*.6)
                c,r,height = 229+grit*11+thread*16,208+grit*12,.23*thread+.12*grit
            elif tag=='hide':
                p = grit+.53*np.roll(grit,1,0)+.52*np.roll(grit,1,1)
                c,r,height = 223+13*p,139+17*p,.102*p
            else:
                fleck = (grit>2.2)*rng.uniform(54,149,(h,w)) if tag=='glaze' else 0
                c,r,height = 246+grit*3-fleck,68+grit*7+fleck*.36,.02*grit-.0007*fleck
            tone[s],rough[s] = np.clip(np.rint(c/4),0,63),r
        dy[s],dx[s] = np.gradient(-height)
    mat = bpy.data.materials.new(name+' • outfitter')
    mat.use_backface_culling = True
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    bsdf = nodes.get('Principled BSDF').inputs
    def sample(tag,indices,colors):
        node = nodes.new('ShaderNodeTexImage')
        node.image = indexed(name+' '+tag,indices,colors)
        if tag!='pigment':
            node.image.colorspace_settings.name = 'Non-Color'
        return node.outputs[0]
    link(sample('pigment',tone,palette),bsdf['Base Color'])
    split = nodes.new('ShaderNodeSeparateColor')
    packed = np.clip(np.rint(rough/11),0,23)+24*np.clip(np.rint(metal/26),0,9)
    link(sample('finish',packed,[(255,r*11,m*26) for m in range(10) for r in range(24)]),split.inputs[0])
    link(split.outputs['Green'],bsdf['Roughness'])
    link(split.outputs['Blue'],bsdf['Metallic'])
    values = np.array([-.8,-.55,-.33,-.22,-.14,-.08,-.035,0,.035,.08,.14,.22,.33,.55,.8])
    levels = (values[1:]+values[:-1])/2
    normals = np.array([(a,b,1) for b in values for a in values])
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    bump = nodes.new('ShaderNodeNormalMap')
    link(sample('relief',np.digitize(dx,levels)+15*np.digitize(dy,levels),127.5*(normals+1)),bump.inputs['Color'])
    link(bump.outputs[0],bsdf['Normal'])
    return mat,rect


class Gear(Model):
    def __init__(self,name):
        self.name = name
        self.mat,self.rect = finish(name)
        self.points = {}
        self.faces,self.uv,self.colors = [],[],[]
        self.rng = Random(719)
        self.frame()

    def frame(self,origin=(0,0,0),lean=0,turn=0):
        self.origin = V(origin)
        self.rotation = Matrix.Rotation(lean,3,'Y') @ Matrix.Rotation(turn,3,'Z')

    def face(self,kind,points,color,uv=None):
        if len(points)>4:
            return super().face(kind,points,color,uv)
        world = [self.rotation @ V(p)+self.origin for p in points]
        super().face(kind,world,color,uv)

    def export(self):
        bounds = np.array(list(self.points))
        center = (bounds.min(0)+bounds.max(0))*.5
        self.points = {tuple(p-center):i for p,i in self.points.items()}
        super().export()


def bezier(*controls,n=10):
    a,b,c,d = map(V,controls)
    return [a*(1-t)**3+b*(3*t*(1-t)**2)+c*(3*t*t*(1-t))+d*t**3 for t in np.linspace(0,1,n+1)]


def sweep(m,path,width,depth,color,normal,kind='metal',n=8,flat=False):
    path = list(map(V,path))
    dist = np.cumsum([0]+[(p-q).length for p,q in zip(path,path[1:])])
    u = np.linspace(0,1,n+1)
    for i,p in enumerate(path):
        tangent = (path[min(i+1,len(path)-1)]-path[max(0,i-1)]).normalized()
        y = tangent.cross(normal).normalized()
        x = y.cross(tangent)
        a = width[i] if isinstance(width,list) else width
        b = depth[i] if isinstance(depth,list) else depth
        if flat:
            section = [(sx*a,sy*b) for sx,sy in ((1,.56),(.88,1),(-.88,1),(-1,.56),(-1,-.56),(-.88,-1),(.88,-1),(1,-.56))]
        else:
            section = [(a*cos(t),b*sin(t)) for t in u[:-1]*tau]
        ring = [p+x*r+y*s for r,s in section]
        if i:
            m.bridge(kind,prev,ring,color,color,u,dist[i-1]/dist[-1],dist[i]/dist[-1])
        if i==0 or i==len(path)-1:
            sign = 1 if i else -1
            m.face(kind,ring[::sign],color,[(.5+.43*r/a,.5+.43*s/b) for r,s in section[::sign]])
        prev = ring


def stud(m,p,axis,r,color=brass):
    m.spin([(r,-r*.16,color),(r,r*.19,color),(.7*r,r*.38,tint(color,1.22))],8,p,axis)


def buckle(m,p,w,h):
    p = V(p)
    path = [p+X*(x*w)+Z*(z*h) for x,z in ((0,-1),(.82,-1),(1,-.77),(1,.77),(.82,1),
            (-.82,1),(-1,.77),(-1,-.77),(-.82,-1),(.015,-1))]
    m.tube(path,w*.137,gold,Y)
    m.tube([p-Z*h,p-Y*.002+Z*h*1.1],w*.102,brass,X)


def band(m,path,w,color=leather,normal=X):
    sweep(m,path,w,min(.003,w*.22),color,normal,'hide',flat=True)


def blanket(m):
    for layer in range(3):
        rows = []
        for j in range(21):
            u = j/20
            x = -.586+.38*u+.005*layer
            wave = .004*sin(12*u)+.003*cos(25*u+layer)
            z = .263+.031*layer+wave
            drop = .123-.023*layer+.018*sin(5*u+.8)+.006*cos(19*u)
            path = [(.193,z-.003),(.174,z),(.114,z+.005),(.068,z+.006*sin(16*u)),
                    (.024,z),(-.034,z+.003),(-.1,z),(-.145,z+.003),(-.187,z),
                    (-.211-.014*layer,z-.004),(-.231-.021*layer,z-.017),
                    (-.24-.026*layer,z-.039),(-.243-.03*layer,z-.05-drop*.4),(-.242-.032*layer,.242-drop)]
            row = []
            for i,(y,h) in enumerate(path):
                f = min(1,max(0,(i-8)/4))
                point = V((x+.006*sin(y*22+u*4),y+wave*f+.004*cos(27*u+y*10),h))
                row.append((point,V((0,-sin(f*pi/2),cos(f*pi/2)))))
            rows.append(row)
        def pos(j,i,side):
            p,n = rows[j][i]
            return p+n*(.014*side*(.74 if j in (0,20) or i in (0,13) else 1))
        def uv(j,i):
            return (.043+.032*j+.083*layer,.04+[0,.034,.14,.228,.304,.406,.52,.60,.675,.715,.764,.809,.88,.93][i])
        for j in range(20):
            for i in range(13):
                quad = [(j,i),(j,i+1),(j+1,i+1),(j+1,i)]
                for side in (1,-1):
                    m.face('tartan',[pos(a,b,side) for a,b in quad[::side]],'ffffff',[uv(a,b) for a,b in quad[::side]])
        hem = [(j,0) for j in range(21)]+[(20,i) for i in range(1,14)]+[(j,13) for j in range(19,-1,-1)]+[(0,i) for i in range(12,-1,-1)]
        for (a,b),(c,d) in zip(hem,hem[1:]):
            s,t = uv(a,b),uv(c,d)
            du,dv = (.023,0) if a==c else (0,.023)
            m.face('tartan',[pos(a,b,1),pos(c,d,1),pos(c,d,-1),pos(a,b,-1)],'e7dcd4',[s,t,(t[0]+du,t[1]+dv),(s[0]+du,s[1]+dv)])
        if layer==2:
            for i in range(39):
                p = pos(i//2,13,0).lerp(pos(i//2+1,13,0),.5*(i%2))
                end = p+V((.004*sin(i*3),-.004*cos(i),-m.rng.uniform(.021,.039)))
                color = (cream,red,'81252b','2d3940','e6bc8b')[(i//2)%5]
                sweep(m,[p+Z*.004,p-Z*.008,end],[.003,.004,.002],[.003,.003,.0017],color,Y,'duck',5)


def cushion(m,center,radius,color,kind='duck',wrinkles=.003):
    x,y,z = center
    w,d,h = radius
    perimeter = []
    for i in range(24):
        angle = tau*i/24
        def rounded(a):
            return np.sign(a)*abs(a)**.46
        perimeter.append((rounded(cos(angle)),rounded(sin(angle))))
    for k,(t,s) in enumerate(((-1,.73),(-.945,.91),(-.78,.996),(-.43,1),(.04,1.025),(.43,1),(.8,.986),(.95,.90),(1,.72))):
        ring = []
        for i,(a,b) in enumerate(perimeter):
            r = wrinkles*(.5*sin(2*i+t)+sin(i*3+t*4)+.68*sin(t*13+i*.67))
            ring.append(V((x+a*(w*s+r),y+b*(d*s+r),z+h*t+r*.56)))
        if k:
            m.bridge(kind,prev,ring,color,color,np.linspace(0,1,len(ring)+1),(k-1)/8,k/8)
        if k in (0,8):
            side = 1 if k else -1
            m.face(kind,ring[::side],color,[(.5+.41*a,.5+.41*b) for a,b in perimeter[::side]])
        prev = ring


def pack(m):
    m.frame((.072,.008,.245),turn=-.044)
    canvas = '59634b'
    cushion(m,(0,0,.154),(.202,.138,.158),canvas)
    cushion(m,(0,0,.035),(.207,.145,.037),leather,'hide',.0016)
    cushion(m,(0,.003,.299),(.218,.154,.058),'757955')
    cushion(m,(0,-.131,.254),(.19,.03,.076),'747954')
    sweep(m,[(-.188,-.145,.279),(-.183,-.15,.223),(-.163,-.151,.199),(-.12,-.154,.187),
             (-.023,-.154,.182),(.097,-.151,.186),(.151,-.148,.19),(.18,-.148,.214),(.188,-.144,.27)],.005,.005,leather,Y,'hide',6)
    band(m,[(-.089,0,.337),(-.062,0,.379),(-.045,0,.388),(.041,0,.391),(.062,0,.38),(.088,0,.336)],.016,leather,Y)
    for s in (-1,1):
        x = s*.1
        cushion(m,(x,-.147,.107),(.082,.046,.074),'676e51')
        cushion(m,(x,-.177,.149),(.086,.023,.035),'899164',wrinkles=.0018)
        tab = [(x,-.182,.176),(x,-.201,.155),(x,-.197,.114),(x,-.195,.082)]
        band(m,tab,.015,saddle)
        stud(m,(x,-.199,.098),-Y,.007)
        x = s*.148
        path = [(x,y,z) for y,z in ((-.217,-.017),(-.216,.001),(-.201,.05),(-.201,.103),(-.207,.148),
                (-.203,.172),(-.167,.201),(-.166,.28),(-.158,.317),(-.151,.337),(-.133,.354),(-.094,.36),
                (-.03,.362),(.08,.362),(.123,.355),(.152,.339),(.16,.297),(.157,.164),(.177,.04),(.214,.001),(.214,-.019),(.203,-.026),(-.202,-.026),(-.217,-.016))]
        band(m,path,.018,leather)
        buckle(m,(x,-.168,.241),.022,.021)
        band(m,[(x,-.17,.262),(x,-.172,.225),(x,-.179,.201),(x+s*.005,-.2,.169)],.013,saddle)
        for h in (.281,.306):
            stud(m,(x,-.166,h),-Y,.004)
        stud(m,(x,0,.365),Z,.007)
        cushion(m,(s*.201,.004,.125),(.033,.092,.094),canvas)
        cushion(m,(s*.216,.004,.193),(.025,.094,.037),'879065',wrinkles=.001)
        band(m,[(s*a,0,z) for a,z in ((.191,.226),(.23,.221),(.244,.199),(.238,.149),(.237,.103))],.017,leather,Y)
        stud(m,(s*.24,0,.126),X*s,.008)
    cushion(m,(0,-.163,.249),(.045,.004,.023),saddle,'hide',.0003)
    for t in (-1,1):
        stud(m,(t*.035,-.168,.249),-Y,.003,gold)
    m.frame()


def sled(m):
    for s in (-1,1):
        y = .19*s
        rail = [(-.665,y,.044),(-.65,y,.024),(-.614,y,.016),(-.51,y,.016),(.293,y,.016)]
        for t in np.linspace(-pi/2,pi*.99,29):
            r = .152-.078*max(0,(t-1.45)/1.67)**1.45
            rail.append((.507+r*cos(t),y,.168+r*sin(t)))
        sweep(m,rail,.014,.016,red,Y,flat=True)
        edge = []
        for i,p in enumerate(rail):
            tangent = (V(rail[min(i+1,len(rail)-1)])-V(rail[max(0,i-1)])).normalized()
            edge.append(V(p)-tangent.cross(Y)*.016)
        sweep(m,edge,.015,.0038,steel,Y,flat=True)
        for x in (-.468,-.065,.31):
            path = [(x+a,y,h) for a,h in ((-.077,.031),(-.055,.035),(-.033,.061),(-.011,.145),(.01,.168),(.045,.176))]
            sweep(m,path,.013,.019,red,Y,flat=True)
            beam(m,(x+.051,y,.028),(x-.052,y,.172),.018,.014,'8b2b24',.003,'metal')
            for a,z in ((-.061,.029),(-.021,.097),(-.02,.184)):
                stud(m,(x+a,y+s*.014,z),Y*s,.009,gold)
        beam(m,(-.594,y,.184),(.397,y,.184),.038,.043,red,.006)
        beam(m,(.311,y,.183),(.438,y,.184),.027,.024,red,.005,'metal')
        stud(m,(.435,y+s*.014,.18),Y*s,.014,brass)
    for x in (-.47,-.065,.304):
        beam(m,(x,-.227,.205),(x,.227,.205),.064,.038,walnut,.008)
        for s in (-1,1):
            stud(m,(x,.227*s,.205),Y*s,.009)
    for i,c in enumerate((red,ash,maple,'fbc178',maple,ash,red)):
        y = (i-3)*.062
        x = .406-.003*(i-3)**2
        beam(m,(-.647+.002*(i-3)**2,y,.234),(x,y,.234),.055,.024,c,.0045)
        for a in (-.47,.304):
            stud(m,(a,y,.246),Z,.006)
    m.spin([(.023,-.263,walnut),(.029,-.256,ash),(.026,-.219,maple),(.022,-.193,maple),
            (.022,.193,ash),(.026,.219,maple),(.029,.256,ash),(.023,.263,walnut)],16,(.497,0,.317),Y,kind='wood')
    for s in (-1,1):
        stud(m,(.497,.262*s,.317),Y*s,.013)
        m.spin([(.029,0,brass),(.029,.009,gold)],12,(.497,.209*s,.317),Y*s)
        for j in range(3):
            y = (.136+.012*j)*s
            sweep(m,[(.497+.029*cos(t),y,.317+.029*sin(t)) for t in np.linspace(0,tau+.1,13)],.0065,.0065,'e3bb82',Y,'duck',6)
    rope = bezier((.478,-.154,.338),(.401,-.162,.274),(.313,-.127,.26),(.347,-.056,.256))
    rope += bezier(rope[-1],(.381,.018,.258),(.291,.112,.25),(.391,.132,.278))[1:]
    rope += bezier(rope[-1],(.419,.135,.29),(.462,.15,.323),(.477,.15,.337))[1:]
    sweep(m,rope,.0085,.0085,'f9ce8c',Z,'duck')
    for j in range(2):
        twist = []
        for i in range(len(rope)-1):
            tangent = (rope[i+1]-rope[i]).normalized()
            y = tangent.cross(Z).normalized()
            for k in range(4):
                t = (4*i+k)*.84+pi*j
                twist.append(rope[i].lerp(rope[i+1],k/4)+.007*(cos(t)*y+sin(t)*y.cross(tangent)))
        sweep(m,twist,.0026,.0026,'dbac72',Z,'duck',5)
    blanket(m)
    pack(m)


def ski(m,side):
    m.frame((side*.177,side*.05,.006),lean=-side*.15,turn=side*.103)
    profile = [(0,.033,.004,.005),(.008,.038,.005,.006),(.042,.039,.004,.007),
               (.186,.039,0,.008),(.39,.037,0,.009),(.64,.035,.009,.012),(.79,.034,.014,.014),
               (.88,.034,.015,.014),(.955,.034,.014,.014),(1.04,.035,.012,.012),
               (1.27,.037,.006,.01),(1.51,.04,0,.008),(1.62,.042,0,.007),
               (1.678,.043,.003,.007),(1.694,.043,.005,.007),(1.719,.043,.009,.007),
               (1.726,.043,.01,.007),(1.75,.043,.015,.007),(1.79,.042,.028,.006),
               (1.831,.038,.049,.0055),(1.861,.031,.073,.005),(1.886,.021,.104,.0045),
               (1.901,.012,.129,.004),(1.906,.005,.148,.0035)]
    section = [(1,0),(.978,.78),(.89,1),(.081,1),(0,.78),(-.081,1),(-.89,1),(-.978,.78),(-1,0),
               (-.98,-.69),(-.88,-1),(-.76,-1),(-.68,-1),(-.11,-1),(.11,-1),(.68,-1),(.76,-1),(.88,-1),(.98,-.69)]
    stains = [walnut,'72391d','9f5428','733c27','733c27','9f5428','72391d',walnut,leather,
              ash,walnut,cream,maple,'a56532',maple,cream,walnut,ash,leather]
    for i,(z,w,d,h) in enumerate(profile):
        ring = [V((u*w,v*h-d,z)) for u,v in section]
        if i in (0,len(profile)-1):
            s = 1 if i else -1
            m.face('end',ring[::s],walnut,[(.5+u*.45,.5+v*.35) for u,v in section[::s]])
        if i:
            for j,c in enumerate(stains):
                k = (j+1)%len(ring)
                if j in (11,15) and i>2:
                    c = red
                paint = i in (1,2,14,15,16,17,21,22,23)
                if paint:
                    c = cream if i in (14,16) else red if i!=23 else brass
                if j in (0,7,8,18) and i<21:
                    c = walnut
                def uv(p):
                    return (.014+p.z*.506,.45+side*.136+p.x*3+p.y*.97)
                def texture(p):
                    if j in (0,7,8,18):
                        return (.02+p.z*.5,.48+.85*p.y)
                    return uv(p)
                points = [last[j],last[k],ring[k],ring[j]]
                m.face('paint' if paint else 'wood',points,c,[texture(p) for p in points])
        last = ring
    for z,c in ((.112,red),(1.577,red)):
        y = -.0115 if z<1 else -.0092
        for s in (-1,1):
            for i in range(2):
                q = z+i*.038
                p = [V((a*s,y,b)) for a,b in ((0,q),(.028,q-.026),(.028,q-.01),(0,q+.016))]
                m.face('paint',p[::s],c,[(.2,.3),(.56,.14),(.62,.49),(.21,.6)])
    for z,w in ((.674,.027),(.882,.032)):
        beam(m,(0,-.031,z-.05),(0,-.031,z+.05),w*2,.009,iron,.002,'metal')
        for s in (-1,1):
            stud(m,(s*.019,-.036,z-.032),-Y,.004)
    for s in (-1,1):
        sweep(m,[(s*x,-y,z) for x,y,z in ((.014,.037,.864),(.034,.04,.883),(.043,.053,.888),(.046,.084,.896),(.039,.101,.907))],.025,.003,brass,Z,flat=True)
        stud(m,(s*.047,-.073,.895),X*s,.007)
    band(m,[(-.037,-.048,.881),(-.052,-.086,.876),(-.054,-.119,.872),(-.045,-.141,.87),
            (-.023,-.156,.869),(.012,-.159,.87),(.041,-.146,.873),(.054,-.124,.875),(.051,-.081,.88),(.036,-.05,.886)],.019,saddle,Z)
    buckle(m,(.005,-.163,.87),.024,.024)
    heel = [(-.047,-.087,.89),(-.058,-.073,.818),(-.06,-.071,.723),(-.052,-.074,.656),(-.043,-.089,.627),
            (-.019,-.107,.618),(.009,-.109,.618),(.042,-.093,.631),(.052,-.074,.665),(.055,-.064,.738),(.048,-.083,.89)]
    band(m,heel,.012,leather,Y)
    for s in (-1,1):
        stud(m,(s*.05,-.083,.882),X*s,.007,gold)
        beam(m,(s*.019,-.04,.924),(s*.019,-.072,.924),.007,.009,brass,.001,'metal')
    m.frame()


def pole(m,side):
    m.frame((side*.269,-.023,0),lean=-side*.041,turn=side*.29)
    m.spin([(.002,0,iron),(.006,.038,steel),(.009,.093,silver),(.011,.116,steel),(.011,.13,brass)],12)
    for i,(z,r) in enumerate(((.122,.0085),(.4,.011),(.811,.011),(1.285,.012))):
        ring = [V((r*cos(tau*j/12),r*sin(tau*j/12),z)) for j in range(12)]
        if i:
            for j in range(12):
                a,b = .3+j*.015,.315+j*.015
                m.face('wood',[prev[j-1],prev[j],ring[j],ring[j-1]],ash,
                       [(last,a),(last,b),(z*.75,b),(z*.75,a)])
        prev,last = ring,z*.75
    for z,h,c in ((.127,.012,red),(.149,.008,walnut),(.398,.005,walnut),(.806,.008,walnut),
                  (1.208,.009,red),(1.224,.006,red),(1.248,.027,brass)):
        m.spin([(.012,z,c),(.013,z+.001,c),(.013,z+h,c)],12,kind='metal' if c==brass else 'paint')
    m.spin([(.013,1.269,leather),(.021,1.277,saddle),(.021,1.287,leather),(.017,1.301,saddle),
            (.016,1.334,leather),(.018,1.371,saddle),(.021,1.391,leather),(.021,1.409,leather),(.014,1.42,saddle)],16,kind='hide')
    m.spin([(.021,1.403,brass),(.022,1.41,gold),(.019,1.417,brass),(.013,1.421,brass)],16)
    for j in range(7):
        z = 1.294+j*.014
        r = .0175+.003*abs(j-2.55)/3.8
        m.spin([(r,z,welt),(r+.0005,z+.002,saddle)],12,kind='hide')
    stud(m,(0,0,1.421),Z,.007,gold)
    loop = bezier((0,-.015,1.398),(-.044*side,-.061,1.404),(-.077*side,-.069,1.23),(-.044*side,-.082,1.212))
    loop += bezier(loop[-1],(.033*side,-.107,1.18),(.056*side,-.051,1.4),(0,-.015,1.395))[1:]
    band(m,loop,.01,leather,Y)
    stud(m,(0,-.022,1.397),-Y,.007)
    def basket(r,t,h=.096):
        return V((r*cos(t),r*sin(t),h))
    sweep(m,[basket(.075,t) for t in np.linspace(0,tau+.01,31)],.005,.0045,maple,Z,'wood')
    for i in range(8):
        t = tau*i/8
        a,b = basket(.008,t,.111),basket(.075,t)
        band(m,[a,b],.005,leather,V((-sin(t),cos(t),0)))
        sweep(m,[basket(.067,t),basket(.05,t+pi/8),basket(.067,t+pi/4)],.0025,.0025,saddle,Z,'hide',5)
        stud(m,b,Z,.004)
    m.frame()


def skis(m):
    for s in (-1,1):
        ski(m,s)
        pole(m,s)


def badge(m,radius,z,scale,base,ink):
    def spot(u,v,d):
        a = u*scale/radius
        return V(((radius+d)*sin(a),-(radius+d)*cos(a),z+v*scale))
    def decal(points,color,d):
        m.face('glaze',[spot(x,y,d) for x,y in points],color,[(.5+x*.38,.5+y*.38) for x,y in points])
    if base:
        def edge(i,a):
            return a*.84*cos(tau*i/40),a*sin(tau*i/40)
        for i in range(40):
            decal([edge(i,.93),edge(i,1),edge(i+1,1),edge(i+1,.93)],base,.00032)
    for x,y,size in [(-.36,-.34,.7),(0,-.36,1.07),(.36,-.34,.65)]:
        top = y+.14*size
        decal([(x-.037,y),(x+.037,y),(x+.037,top),(x-.037,top)],base or ink,.001)
        for i in range(3):
            w = (.23-i*.043)*size
            h = top+.193*i*size
            points = [(x-w,h),(x+w,h)]
            if i<2:
                points.extend([(x+t*w*.48,h+.193*size) for t in (1,-1)])
            else:
                points.append((x,h+.37*size))
            decal(points,base or ink,.001)
    for h,w in ((-.461,.47),(-.571,.29)):
        for u in range(-3,3):
            a,b = u*w/3,(u+1)*w/3
            decal([(a,h),(b,h),(b,h+.034),(a,h+.034)],base or ink,.0009)


def mug(m,origin,turn,side,c):
    m.frame(origin,turn=turn)
    rim = '172e41'
    m.spin([(.032,0,rim),(.038,0,rim),(.039,.001,cream),(.04,.003,c),(.0405,.007,c),
            (.043,.071,c),(.0436,.076,c),(.0444,.077,rim),(.045,.0785,rim),(.0446,.08,rim),
            (.0435,.0808,rim),(.042,.0806,rim),(.041,.0798,rim),(.0406,.078,rim),(.0406,.077,cream),
            (.0401,.068,cream),(.037,.012,cream),(.036,.007,cream),(.033,.005,cream)],40,kind='glaze')
    def handle(path,r,color):
        sweep(m,[(side*x,0,z) for x,z in path],r,.0033,color,Y,'glaze',flat=True)
    handle([(.042,.065),(.051,.069),(.059,.07),(.065,.0685),(.07,.064),(.072,.058),(.072,.047),
            (.07,.037),(.066,.028),(.059,.021),(.052,.018),(.041,.017)],.006,c)
    for z in (.017,.066):
        m.spin([(.008,0,c),(.008,.002,c),(.005,.004,c)],12,(side*(.039+z*.04),0,z),side*X,kind='glaze')
    m.spin([(.039,.056,'6a3416'),(.03985,.06,'af692c'),(.0397,.061,'b67332'),(.039,.06,'713918'),
            (.038,.0595,'502618'),(.034,.0595,'341c16')],40,kind='glaze')
    for i in range(23):
        t = -.22+i*.066+m.rng.uniform(-.035,.035)+side*.87
        r = m.rng.uniform(.035,.038)
        s = m.rng.uniform(.00034,.0013)
        m.spin([(s,.05955,'ba7d3e'),(.8*s,.05985,'d6a66a'),(.4*s,.0599,'7e502b')],6,(r*cos(t),r*sin(t),0),kind='glaze')
    badge(m,.0421,.042,.022,None,cream if c==red else green)
    m.frame()


def flask(m):
    m.frame((-.035,.046,0),turn=-.13)
    m.spin([(.039,0,iron),(.047,0,iron),(.049,.002,steel),(.05,.005,silver),(.05,.017,silver),
            (.0495,.019,steel),(.0495,.021,steel),(.05,.023,silver),(.049,.025,silver),(.047,.026,steel)],48)
    m.spin([(.047,.025,green),(.048,.027,green),(.048,.227,green),(.0475,.233,green),
            (.045,.239,green),(.039,.246,green),(.034,.251,green),(.033,.255,green)],48,kind='glaze')
    for h in (.036,.213):
        m.spin([(.0481,h,brass),(.0486,h+.0008,gold),(.0485,h+.002,brass),(.048,h+.0024,brass)],48)
    m.spin([(.033,.25,iron),(.036,.252,silver),(.037,.256,silver),(.036,.259,steel),(.032,.26,iron),
            (.033,.265,iron),(.041,.266,steel),(.042,.268,silver),(.042,.271,silver),(.041,.272,steel),
            (.041,.274,steel),(.042,.275,silver),(.042,.31,silver),(.041,.315,silver),(.039,.318,silver),
            (.036,.32,steel),(.024,.32,steel),(.023,.319,steel),(.022,.318,steel)],48)
    for h in (.261,.264):
        m.spin([(.033,h,iron),(.034,h+.001,iron),(.033,h+.0017,iron)],36,kind='glaze')
    for h in (.29,.294,.298):
        m.spin([(.042,h,steel),(.0424,h+.00075,silver),(.042,h+.0015,steel)],48)
    badge(m,.048,.164,.029,cream,green)
    for z in (.062,.192):
        m.spin([(.012,.044,iron),(.012,.05,steel),(.01,.054,silver),(.009,.057,steel)],16,(0,0,z),-X)
        stud(m,(-.059,-.007,z),-Y,.0055)
    path = [(-x,0,z) for x,z in ((.055,.062),(.064,.064),(.072,.073),(.077,.086),(.078,.101),
            (.078,.153),(.077,.168),(.072,.181),(.064,.19),(.055,.192))]
    sweep(m,path,.008,.006,iron,Y,'glaze',flat=True)
    sweep(m,path[2:-2],.009,.0075,'593420',Y,'hide',flat=True)
    for i in range(8):
        z = .098+.008*i
        sweep(m,[(-.078,0,z),(-.078,0,z+.002)],.0094,.0079,leather,Y,'hide',flat=True)
    m.frame()
    mug(m,(-.105,-.061,0),.21,-1,cream)
    mug(m,(.052,-.036,0),-.27,1,red)


if __name__ == '__main__':
    props = {'sled':sled,'skis':skis,'flask':flask}
    assert bpy.app.background and bpy.context.mode=='OBJECT' and bpy.context.scene.unit_settings.scale_length==1
    for name in sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else props:
        model = Gear(name)
        props[name](model)
        model.export()
