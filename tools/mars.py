"""Build Ares Basin. Run Blender in background with --python tools/mars.py."""
from math import cos, sin, pi, tau
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Matrix

root = Path(__file__).resolve().parents[1] / 'assets' / 'mars'
rng = np.random.default_rng(449)
table = rng.uniform(-1, 1, (512, 512))
bpy.ops.wm.read_factory_settings(use_empty=True)


def noise(x, y, size, period=512):
    x, y = x / size, y / size
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = x - i, y - j
    u, v = u*u*(3-2*u), v*v*(3-2*v)
    return sum(table[(i+a) % period, (j+b) % period] * abs(1-a-u) * abs(1-b-v)
               for a in range(2) for b in range(2))


def smooth(x):
    t = np.clip(x, 0, 1)
    return t*t*(3-2*t)


def image(name, rgb):
    pic = bpy.data.images.new(name, rgb.shape[1], rgb.shape[0])
    pic.colorspace_settings.name = 'Non-Color'
    pic.pixels.foreach_set(np.dstack((rgb, np.ones(rgb.shape[:2]))).astype('f').ravel())
    pic.pack()
    return pic


def earth():
    # Orthographic painting of the Americas, with turbulent cloud bands.
    y, x = np.indices((512, 512))/256 - 1
    z = np.sqrt(np.maximum(0, 1-x*x-y*y))
    u = x + sum(noise(x,y,s)*s*.35 for s in (.085,.035,.018,.009))
    v = -y + noise(y,x,.036)*.024
    land = np.zeros_like(x, dtype=bool)
    for polygon in [
        [(-.98,-.42),(-.73,-.66),(-.56,-.78),(-.18,-.9),(.05,-.73),(-.19,-.64),(-.1,-.43),(.04,-.61),(.19,-.42),(.05,-.35),(-.12,-.21),(-.08,-.1),(-.21,-.18),(-.36,-.13),(-.33,-.03),(-.15,.06),(-.2,.12),(-.52,-.06),(-.7,-.29),(-.78,-.51)],
        [(-.22,.08),(-.05,.03),(.13,.07),(.26,.21),(.45,.26),(.35,.47),(.26,.54),(.14,.75),(-.07,.94),(-.12,.64),(-.11,.45),(-.28,.24)],
        [(.2,-.94),(.57,-.8),(.41,-.61),(.29,-.54)],
        [(.84,-.28),(1,-.36),(1,.47),(.76,.23),(.64,.06),(.68,-.11)]]:
        for (a,b),(c,d) in zip(polygon,polygon[1:]+polygon[:1]):
            land ^= ((v>b)!=(v>d)) & (u < (c-a)*(v-b)/(d-b+1e-9)+a)
    swirl = noise(x,y,.34)*.13 + noise(x,y,.12)*.035
    clouds = sum(noise(x+swirl,2*y+swirl,s)*s**.34 for s in (.23,.11,.05,.02,.01,.005))
    cloud = smooth(.16+clouds*1.05+abs(y)**7)
    ground = np.where(land[:,:,None], [.35,.46,.34], [.035,.26,.57])
    rgb = ground + (1-ground)*cloud[:,:,None]
    pic = image('Terra', rgb)
    pic.filepath_raw = str(root / 'earth.png')
    pic.file_format = 'PNG'
    pic.save()


def dust():
    # Tileable density at two scales for the moving cirrus and a stationary star field.
    y, x = np.indices((512, 512))/512
    warp = noise(x, y, 1/4, 4)*.055
    density = sum(noise(x, y+warp, 1/k, k)*(8/k)**.46 for k in (8,16,32,64,128,256))
    stars = np.random.default_rng(82).random(x.shape)
    pic = image('Dust', np.stack([smooth(.46+density*.39), smooth((stars-.993)*143), x*0],axis=-1))
    pic.filepath_raw = str(root / 'dust.png')
    pic.file_format = 'PNG'
    pic.save()


earth()
dust()
verts, faces, colors = [], [], []
pose = Matrix.Identity(4)


def canyon_texture():
    # Narrow sedimentary beds cut by wider faults. All fields wrap at the tile boundary.
    y,x = np.indices((512,512))/512
    warp = .025*noise(x,y,1/4,4) + .007*noise(x,y,1/16,16)
    v = y + warp
    fractures = noise(x+warp*.4,y*.25,1/32,8)
    beds = noise(x*.125,v,1/64,8)
    ash = noise(x,v,1/128,128)
    broken = np.exp(-abs(fractures+.21*ash)*9)
    relief = beds*.63 + ash*.24 - broken*.65 + noise(x,v,1/16,16)*.54
    ledges = np.roll(relief,-2,axis=0) - np.roll(relief,2,axis=0)
    tone = np.clip(.775 + .21*relief + .34*ledges, .15, 1)
    return np.stack((tone,tone*(.94+.11*beds),tone*(.91+.15*beds)),axis=-1)


def batch(name, rough=.58, metal=.0, glow=0, terrain=False, stone=False, cliff=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces, shade_flat=not (terrain or stone))
    if stone:
        # Share normals on weathered slopes, keeping the fracture edges sharp.
        mesh.set_sharp_from_angle(angle=1.13)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    data = mesh.color_attributes.new(name='Pigment', type='BYTE_COLOR', domain='POINT')
    data.data.foreach_set('color', np.column_stack((colors,np.ones(len(verts)))).astype('f').ravel())
    mat = bpy.data.materials.new(name)
    mat.use_backface_culling = False
    graph = mat.node_tree
    shader = graph.nodes.get('Principled BSDF')
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    if glow:
        shader.inputs['Emission Color'].default_value = ((1,.39,.091,1) if name == "Cabin lights" else (.21,.79,1,1))
        shader.inputs['Emission Strength'].default_value = glow
    if terrain or stone:
        y,x = np.indices((512,512))/512
        ripple = noise(x,y,1/8,8)*.035
        grain = sum(noise(x,y+ripple,1/k,k) for k in (8,16,32,64,128,256))
        dust = np.clip(.83+.085*grain+.06*np.sin((y+ripple)*tau*33)+(np.random.default_rng(93) if cliff else rng).normal(0,.07,x.shape),0,1)
        if stone:
            seam = noise(x,y+ripple,1/32,32)
            dust = np.clip(dust + .13*grain - .34*np.exp(-abs(seam)*12), .14, 1)
        tex = graph.nodes.new('ShaderNodeTexImage')
        tex.image = image('Canyon beds', canyon_texture()) if cliff else image('Wind etching', np.stack([dust]*3,axis=-1))
        graph.links.new(tex.outputs[0],shader.inputs['Base Color'])
        uv = np.array(verts) @ np.array([[.26,.03],[-.03,.26],[.08,.32]])
        if cliff:
            # Follow the elevation of the escarpment, with slight geological tilt.
            uv = np.array(verts) @ np.array([[.075,.004],[.052,-.003],[.005,.084]])
        if stone:
            uv *= 2.6
        layer = mesh.uv_layers.new(name='Sand')
        idx = np.empty(len(mesh.loops),dtype='i')
        mesh.loops.foreach_get('vertex_index',idx)
        layer.data.foreach_set('uv',uv[idx].astype('f').ravel())
    mesh.materials.append(mat)
    verts.clear()
    faces.clear()
    colors.clear()


def geom(points, polygons, color):
    offset = len(verts)
    verts.extend(tuple(pose @ Vector(p)) for p in points)
    faces.extend(tuple(offset+i for i in f) for f in polygons)
    colors.extend([color]*len(points))


def box(center, size, color, rotation=0):
    rot = Matrix.Rotation(rotation,3,'Z')
    geom([Vector(center)+rot @ Vector((x*size[0]/2,y*size[1]/2,z*size[2]/2))
          for z in (-1,1) for y in (-1,1) for x in (-1,1)],
         [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)],color)


def pipe(a,b,r,color,n=12,end=None):
    rot = (Vector(b)-Vector(a)).to_track_quat('Z','Y').to_matrix()
    points = [Vector(p)+rot @ Vector((rad*cos(tau*i/n),rad*sin(tau*i/n),0))
              for p,rad in [(a,r),(b,r if end is None else end)] for i in range(n)]
    geom(points, [tuple(reversed(range(n))),tuple(range(n,2*n))]+
         [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)], color)


# Denser grid at the ice lip. Terraces break up the eroded crater wall.
def axis(extent):
    positive = np.r_[np.arange(0,extent,.18),np.arange(extent,34,.65),np.arange(34,75,1.08),np.arange(75,124,2.4)]
    return np.r_[-positive[:0:-1],positive]


x,y = np.meshgrid(axis(7),axis(26))
r = np.hypot(x,y)
d = np.maximum(abs(x)-3.78,abs(y)-24.9)
edge = d + .75*noise(x,y,3)+.33*noise(x,y,1)+.14*noise(x,y,.32)
h = -.29+.49*smooth((edge+.55)*1.4)+.074*noise(x,y,.43)+.14*noise(x,y,2)
h += smooth((d-3)/8)*(1.05+.98*noise(x,y,8)+.52*noise(x,y,3))
warp = noise(x,y,8)*2.4
cliff = smooth((noise(x+warp,y,16)+.22)*2.7)
wall = smooth((r-32)/26)*(9+11*cliff+6*noise(x,y,21)+3*noise(x,y,5)+1.3*noise(x,y,1.8))
wall *= 1-.75*np.exp(-((x-.115*y)/13)**2)-.61*np.exp(-((x+.78*y)/16)**2)
# Wind-cut gullies and differential erosion at resistant layers of sandstone.
fold = noise(x,y,12)*1.3 + noise(x,y,3)*.45
flutes = abs(noise(x+fold, y*.55, 2.9))**.65
wall += smooth((r-34)/12)*(3.15*flutes - 1.57 + .81*noise(x,y,1.1))
h += wall+.48*np.sin(wall*2.2) + .29*np.sin(wall*4.6)
h = np.where(d < -1.10,-.45,h)
shade = .83+.14*noise(x,y,1.4)+.21*noise(x,y,6)+.13*np.sin(h*5+warp)
shade *= 1 + .2*np.sin(wall*3.6 + warp*.6) + .11*noise(x,y,2.5)
shade *= .48+.52*smooth((edge+.14)*2.8)
strata = h + .44*fold
beds = .78 + .24*np.sin(strata*1.5) + .17*np.sin(strata*3.7)
shade *= 1 + smooth((r-30)/14)*(beds - .5*flutes + .16)
rgb = shade[:,:,None]*[.62,.159,.058]
rgb += smooth((.37-abs(edge+.09))*4)[:,:,None]*[.28,.24,.19]
positions = np.stack((x,y,h),axis=-1).reshape(-1,3)
ids = np.arange(x.size).reshape(x.shape)
quads = np.stack((ids[:-1,:-1],ids[:-1,1:],ids[1:,1:],ids[1:,:-1]),axis=-1)
# Leave the underside open to the reflection camera.
land = quads[h.ravel()[quads].max(axis=2)>0]
high = r.ravel()[land].min(axis=1)>33
for far, name in [(False, 'Basin floor'), (True, 'Ochre escarpment')]:
    used, index = np.unique(land[high == far], return_inverse=True)
    verts.extend(positions[used].tolist())
    colors.extend(rgb.reshape(-1,3)[used].tolist())
    faces.extend(index.reshape(-1,4).tolist())
    batch(name,.94,terrain=True,cliff=far)


def ground_height(a, b):
    # Interpolate the terrain grid so even small pebbles sit on the slope.
    j, i = np.searchsorted(x[0], a)-1, np.searchsorted(y[:,0], b)-1
    u = (a-x[i,j]) / (x[i,j+1]-x[i,j])
    v = (b-y[i,j]) / (y[i+1,j]-y[i,j])
    return (1-v)*((1-u)*h[i,j]+u*h[i,j+1]) + v*((1-u)*h[i+1,j]+u*h[i+1,j+1])


def boulder(a, b, z, size, tint):
    # Broken strata with a tilted fracture plane and a chipped shoulder.
    large = size > .26
    n = 9 if large else 5
    rings = [(-.63,.88),(.12,1),(.36,.86),(.42,.93),(.68,.66)] if large else [(-.55,1),(.4,.71)]
    tilt, yaw = rng.uniform(-.29,.29), rng.uniform(0,tau)
    stretch = rng.uniform(.54,1.1)
    height = rng.uniform(.52,1.15)
    radii = rng.uniform(.74,1.2,n)
    angles = np.arange(n)*tau/n + yaw + rng.uniform(-.15,.15,n)
    points, tris, pigment = [], [], []
    for k,(level,radius) in enumerate(rings):
        for j,t in enumerate(angles):
            x = radius*radii[j]*cos(t)+rng.uniform(-.06,.06)
            y = radius*radii[j]*sin(t)*stretch
            dz = level*height + x*tilt + rng.uniform(-.045,.045)
            points.append((a+size*x,b+size*y,z+size*dz))
            pigment.append(tint * [.48,.92,.56,1.22,1.13][k] * rng.uniform(.83,1.16))
            if k:
                u,v = (k-1)*n+j,(k-1)*n+(j+1)%n
                tris.extend([(u,v,v+n),(u,v+n,u+n)])
    cap = len(points)
    points.append((a+.09*size,b-.1*size,z+size*height*.81))
    pigment.append(tint*[1.31,1.55,1.62])
    tris.extend((cap-n+j,cap-n+(j+1)%n,cap) for j in range(n))
    geom(points,tris,tint)
    colors[-len(points):] = pigment


for i in range(2950):
    a = rng.choice([-1,1])*rng.uniform(3.5,24 if i < 1700 else 8)
    b = rng.uniform(-32,32)
    z = ground_height(a,b)
    if z < .03: continue
    size = rng.uniform(.045,.95)**3 * min(1.64,(abs(a)-3)*.21) if i < 1700 else rng.uniform(.03,.13)
    if size < .023: continue
    # Leave the vehicle bays and stair landings clear of large blocks.
    if min(np.hypot(a+6.17,b+11), np.hypot(a-5.84,b-19)) < 2.7:
        size *= .22
    tint = rng.uniform(.18,.58)*np.array([1,.33,.17])
    boulder(a,b,z,size,tint)
batch('Basalt scree',.95,stone=True)

ivory = (.85,.815,.73)
steel = (.24,.27,.3)
black = (.027,.032,.043)
amber = (.98,.19,.026)
gold = (.88,.45,.064)
glass = (.023,.12,.21)
lamps = []


def place(x,y,z,angle=0):
    global pose
    pose = Matrix.Translation((x,y,z)) @ Matrix.Rotation(angle,4,'Z')


def lamp(center,size):
    lamps.append((pose,center,size))


def rover():
    box((0,0,.99),(1.59,2.45,.54),ivory)
    box((0,0,1.28),(1.72,2.56,.09),black)
    for side in [-1,1]:
        x = side*1.17
        for j in [-1,0,1]:
            y = j*1.14
            pipe((x-.21,y,.39),(x+.21,y,.39),.395,black,24)
            for i in range(22):
                t = tau*i/22
                for k in [-1,1]:
                    pipe((x,y+.397*sin(t),.39+.397*cos(t)),
                         (x+k*.214,y+.397*sin(t+.13),.39+.397*cos(t+.13)),.021,steel,5)
            for radius,offset,c in [(.299,.22,steel),(.251,.23,black),(.14,.25,ivory),(.078,.27,gold)]:
                pipe((x,y,.39),(x+side*offset,y,.39),radius,c,20)
            pivot = (side*.92,y*.61+.24,.96)
            pipe((x,y,.39),pivot,.084,steel)
            pipe(pivot,(side*.71,0,1.03),.086,ivory)
            pipe((side*.78,y*.78,.98),(side*.86,y*.78,.98),.147,gold)
        for j in range(5):
            box((side*.62,j*.47-.95,1.36),(.36,.41,.09),ivory)
        lamp((side*.62,-1.245,1.1),(.21,.04,.095))
    for i in range(10):
        box((0,1.3+i*.052,1.05),(.86,.027,.62),steel)
    # Copper bus bars, instrument covers and braided umbilicals.
    for side in [-1,1]:
        for i in range(6):
            box((side*.806,i*.35-.85,1.06),(.036,.30,.29),steel)
            box((side*.835,i*.35-.85,1.06),(.025,.24,.21),gold if i%3 == 0 else ivory)
        for i in range(12):
            a = i*pi/6
            pipe((side*.46+.17*cos(a),-1.263,.96+.17*sin(a)),
                 (side*.46+.17*cos(a),-1.294,.96+.17*sin(a)),.019,steel,6)
        for j in range(10):
            def cable(t):
                return (side*(.22+.51*t),-1.29-.1*sin(t*pi),1.21-.36*sin(t*pi))
            pipe(cable(j/10),cable((j+1)/10),.019,amber,6)
    # Gold thermal blankets, heat exchangers and instrument cable runs.
    for i in range(11):
        box((-.07,i*.1+.14,1.39),(.76,.074,.15),steel if i%2 else gold)
    for x in [-.58,.58]:
        for i in range(8):
            pipe((x-.094,i*.28-1,1.41),(x+.094,i*.28-1,1.41),.022,black,6)
        pipe((x,-1.29,1.31),(x,-1.29,1.58),.035,steel)
        box((x,-1.29,1.58),(.26,.22,.14),black)
        lamp((x,-1.405,1.58),(.15,.012,.06))
    pipe((-.33,-.71,1.31),(-.33,-.71,2.63),.108,ivory)
    for z in [1.43,1.66,2.34,2.52]:
        pipe((-.33,-.71,z),(-.33,-.71,z+.085),.152,black)
    box((-.33,-.71,2.74),(.91,.49,.42),ivory)
    box((-.33,-.71,2.99),(.56,.36,.11),gold)
    for x in [-.57,-.09]:
        pipe((x,-.93,2.74),(x,-1.1,2.74),.164,black,20)
        pipe((x,-1.1,2.74),(x,-1.12,2.74),.114,glass,20)
        pipe((x,-1.12,2.74),(x,-1.139,2.74),.073,black,20)
        lamp((x-.035,-1.141,2.78),(.028,.01,.016))
    for z in (2.05,2.18):
        pipe((-.33,-.71,z),(-.33,-.71,z+.042),.122,amber)
    pipe((.4,.36,1.33),(.4,.36,1.87),.06,steel)
    pipe((.4,.36,1.87),(.57,.21,2.04),.16,ivory,24,.46)
    pipe((-.55,.87,1.34),(-.55,.87,2.55),.022,steel)
    for a,b in [((.2,-1.24,.95),(.79,-1.72,1.47)),((.79,-1.72,1.47),(-.25,-2.05,.83))]:
        pipe(a,b,.105,ivory)
        pipe(b,Vector(b)+Vector((0,-.17,0)),.17,black)
    box((-.25,-2.24,.82),(.38,.25,.36),gold)


place(-6.17,-11,.21,.86)
rover()
place(5.84,19,.21,-.68)
rover()
batch('Expedition vehicles',.42,.24)


def flag():
    pipe((0,0,-.25),(0,0,4.56),.046,steel)
    pipe((0,0,4.55),(0,0,4.68),.074,gold)
    pipe((0,0,4.5),(2.74,0,4.5),.022,steel)
    def cloth(u,v):
        return (u*2.72,.14*sin(u*14+v)*u+.04*sin(21*u),4.48-v*1.43-.09*sin(3*u)+.04*sin(14*u)*u)
    for j in range(13):
        for i in range(50):
            color = (.018,.038,.18) if i<20 and j<7 else ((.78,.015,.026) if j%2==0 else (1,1,1))
            geom([cloth((i+a)/50,(j+b)/13) for a,b in [(0,0),(0,1),(1,1),(1,0)]],[(0,1,2,3)],color)
    for row in range(9):
        for col in range(6-row%2):
            u,v = (col+1+row%2*.5)/17.5,(row+1)*7/130
            pts = [cloth(u,v)]
            for k in range(10):
                rad = .014 if k%2==0 else .006
                pts.append(cloth(u+rad*sin(k*pi/5),v-1.9*rad*cos(k*pi/5)))
            geom([(a,b-.009,c) for a,b,c in pts],[(0,1+(k+1)%10,1+k) for k in range(10)],(1,1,1))


place(4.38,-6,.12,-.42)
flag()
place(-5.7,22,.12,.19)
flag()
batch('Stars and stripes',.83)


windows = []
panes = []


def observatory(radius):
    # Staggered triangular glazing with exposed metal ribs.
    n = 16
    rings = []
    for j in range(5):
        a = j*pi/10
        ring = []
        for i in range(n):
            t = (i+.5*(j%2))*tau/n
            ring.append((radius*cos(a)*cos(t),radius*cos(a)*sin(t),4.43+radius*.72*sin(a)))
        rings.append(ring)
    for j,(low,high) in enumerate(zip(rings,rings[1:])):
        for i in range(n):
            a,b = low[i],low[(i+1)%n]
            c,d = high[(i+j%2)%n],high[(i+j%2-1)%n]
            panes.append((pose, [a,b,c,d]))
            for end in (b,c,d):
                pipe(a,end,.041,ivory,6)
    pipe((0,0,4.42+radius*.68),(0,0,4.57+radius*.68),radius*.32,steel,24)


def habitat(radius, roof):
    def drum(z,h,r,color,end=None):
        pipe((0,0,z),(0,0,z+h),radius*r,color,48,None if end is None else radius*end)
    drum(-.9,1.6,.88,steel)
    drum(.7,3.55,1,ivory)
    drum(.77,.32,1.01,amber)
    drum(1.93,.08,1.018,black)
    drum(2,.99,1.012,glass)
    drum(2.73,.055,1.016,steel)
    drum(3.86,.099,1.01,amber)
    drum(4.09,.11,1.027,steel)
    drum(3,.16,1.02,black)
    for i in range(24):
        t = i*tau/24
        x,y = cos(t)*radius,sin(t)*radius
        box((x,y,2.42),(.17,.13,3.51),steel,t)
        mid = t+pi/24
        if i%3 != 0:
            for j in range(4):
                box((1.005*radius*cos(mid),1.005*radius*sin(mid),3.27+.107*j),
                    (.06,.54,.046),black,mid)
        if i%3==0:
            pipe((x*1.17,y*1.17,-1),(x,y,1.8),.15,ivory)
        if i%5 != 1:
            windows.append((pose, (1.014*radius*cos(mid),1.014*radius*sin(mid),2.41),
                            (.035,radius*.193,.32 if i%4 else .49),mid))
        if i%6 == 0:
            pipe((x*1.08,y*1.08,1.23),(x*1.08,y*1.08,3.94),.21,steel)
            for z in [1.3,2.1,3.02,3.85]:
                pipe((x*1.08,y*1.08,z),(x*1.08,y*1.08,z+.096),.25,gold)
        if roof == 'relay':
            pipe((x,y,4.24),(x*.31,y*.31,5.32),.054,steel)
    drum(4.18,.2,1.065,black)
    drum(4.38,.08,1.04,ivory)
    if roof == 'dome':
        observatory(radius*.92)
    elif roof == 'bridge':
        drum(4.46,.66,.68,steel)
        drum(5.12,.33,.76,ivory,.96)
        drum(5.45,.96,.96,glass)
        drum(6.41,.23,1.04,ivory,.93)
        drum(6.64,.26,.82,amber,.63)
        for i in range(16):
            t = i*tau/16
            x,y = .96*radius*cos(t),.96*radius*sin(t)
            box((x,y,5.93),(.13,.11,1.13),steel,t)
            lamp((x,y,6.44),(.17,.17,.12))
        for i in [-1,1]:
            x = i*radius*.58
            pipe((x,0,6.7),(x,0,8.2+i*.4),.066,steel)
            lamp((x,0,8.2+i*.4),(.16,.16,.15))
    else:
        drum(4.18,1.16,1.03,ivory,.32)
        drum(5.34,.27,.34,steel)
        drum(5.61,.14,.31,amber)
        for i in range(4):
            x = (i-1.5)*.32
            pipe((x,0,5.73),(x,0,6.4+i*.56),.029,black)
    # Projecting awning and side rails over the pressure door.
    box((0,-radius-.95,3.28),(2.92,1.56,.19),steel)
    for side in [-1,1]:
        pipe((side*1.16,-radius-.72,2.18),(side*1.16,-radius-1.59,3.24),.077,amber)
        lamp((side*1.09,-radius-.76,1.56),(.065,.065,1.77))
    box((0,-radius,1.6),(2.47,1.45,3.22),ivory)
    box((0,-radius-.74,1.52),(1.89,.12,2.8),black)
    box((0,-radius-.82,1.47),(1.55,.12,2.39),amber)
    pipe((0,-radius-.88,1.91),(0,-radius-.96,1.91),.36,glass,24)
    # Hatch dogs, threshold grating and access stairs.
    for side in [-1,1]:
        for z in [.56,1.38,2.34]:
            box((.77*side,-radius-.92,z),(.24,.11,.12),steel)
        pipe((side*1.01,-radius-1,.98),(side*1.01,-radius-3,-.32),.046,amber)
        for j in range(3):
            y = -radius-1-j
            pipe((side*1.01,y,-j*.65),(side*1.01,y,.98-j*.65),.042,steel)
    for j in range(8):
        box((0,-radius-.98-.29*j,.13-j*.185),(2.15,.31,.145),steel)
        box((0,-radius-1.14-.29*j,.15-j*.185),(2.12,.035,.055),gold)
    for i in range(12):
        a = i*tau/12
        pipe((.417*cos(a),-radius-.88,1.91+.417*sin(a)),
             (.417*cos(a),-radius-.95,1.91+.417*sin(a)),.037,ivory,6)
    # Paired locking bars and black chevrons on the warning stripe.
    for side in [-1,1]:
        pipe((side*.54,-radius-.91,1.06),(side*.54,-radius-.91,2.43),.039,steel)
    box((0,-radius-.91,.87),(.97,.032,.16),gold)
    for i in range(5):
        box(((i-2)*.18,-radius-.936,.87),(.087,.022,.16),black)
    lamp((0,-radius-.84,2.97),(1.56,.11,.092))


for x,y,r,angle,roof in [(15,4,4.2,-.77,'dome'),(14,15,3.45,-.44,'relay'),
                         (-16,11,4.4,.86,'bridge'),(-9,27,3,.56,'dome')]:
    place(x,y,1.16,angle)
    habitat(r,roof)
place(0,0,0)
pipe((15,4,3.1),(14,15,3.1),1.47,ivory,20)
for j in range(9):
    pipe((14.5,7+j*.64,3.1),(14.5,7.12+j*.64,3.1),1.67,steel,20)
for x,y in [(-14,1),(10,-4),(11,25)]:
    for i in range(3):
        place(x+i*3.66,y,1.84,.18)
        pipe((0,0,-2),(0,0,0),.1,steel)
        box((0,0,0),(3.5,2.3,.1),steel)
        for j in range(8):
            for k in range(5):
                box(((j-3.5)*.43,(k-2)*.45,.062),(.403,.42,.04),glass)
for side in [-1,1]:
    for y in [-19,-15,-4,4,12,19]:
        place(side*4.4,y,0)
        pipe((0,0,-.24),(0,0,.71),.087,black)
        pipe((0,0,.45),(0,0,.64),.091,amber)
        lamp((0,0,.8),(.19,.19,.21))
        box((0,0,.93),(.23,.23,.064),steel)
# Triangulated relay tower with a tracking dish.
place(-9,12,.22)
for j in range(3):
    a,b = j*tau/3,(j+1)*tau/3
    def corner(t,z):
        return ((1.05-.075*z)*cos(t),(1.05-.075*z)*sin(t),z)
    for k in range(9):
        pipe(corner(a,k),corner(a,k+1),.059,amber if k%2 else ivory,6)
        pipe(corner(a,k),corner(b,k+1),.029,steel,6)
        pipe(corner(a,k),corner(b,k),.037,ivory,6)
pipe((0,0,9),(0,0,10),.17,steel)
pipe((0,0,10),(.44,-.58,10.56),.34,ivory,32,1.48)
pipe((.44,-.58,10.56),(.48,-.63,10.61),1.42,steel,32)
pipe((.44,-.58,10.56),(1.02,-1.34,11.31),.06,ivory)
lamp((1.02,-1.34,11.31),(.17,.17,.17))
batch('Ares Station',.47,.17)
for pose, points in panes:
    geom(points, [(0,1,2),(0,2,3)], glass)
batch('Observatory glass',.12,.8)
for pose,center,size in lamps:
    box(center,size,ivory)
batch('Cryo beacons',glow=3)
for pose,center,size,angle in windows:
    box(center,size,ivory,angle)
batch('Cabin lights',glow=1.7)


def bake_ice(scene):
    """Record sun visibility, bank proximity and beacon spill over the 12 x 56 m ice."""
    width, height = 256, 1024
    field = np.zeros((height, width, 3))
    # Blender +Y becomes -Z in Bevy. Keep this aligned with MARS_SUN.
    sun = Vector((-.79, 1, .35)).normalized()
    dirs = [Vector((cos(t), sin(t), .14)).normalized() for t in np.arange(8)*tau/8]
    beams = [(sun + d*.021).normalized() for d in dirs[::2]]
    for row in range(height):
        y = ((row+.5)/height - .5)*56
        beacon = min(abs(y-b) for b in (-19,-15,-4,4,12,19))
        for col in range(width):
            x = ((col+.5)/width - .5)*12
            point = Vector((x,y,.012))
            lit = sum(scene.ray_cast(point, d, 100)[3] is None for d in beams)/len(beams)
            proximity = 0
            if abs(x)>1.8 or abs(y)>22:
                for d in dirs:
                    distance = scene.ray_cast(point, d, 1.65)[3]
                    if distance is not None:
                        proximity += (1-distance/1.65)**2
            spill = np.exp(-.92*((abs(x)-4.4)**2 + beacon**2))
            field[row,col] = (lit, min(1, proximity*.34), spill)
    for _ in range(3):
        for axis in (0,1):
            field = .5*field + .25*(np.roll(field,1,axis)+np.roll(field,-1,axis))
    pic = image('Basin irradiance', field)
    pic.filepath_raw = str(root / 'irradiance.png')
    pic.file_format = 'PNG'
    pic.save()


def bake_occlusion():
    """Bake local sky visibility into the existing vertex colors, including contact shadows."""
    from mathutils.bvhtree import BVHTree

    objects = list(bpy.context.scene.objects)
    points, polygons = [], []
    for obj in objects:
        offset = len(points)
        points.extend(v.co for v in obj.data.vertices)
        polygons.extend(tuple(offset+i for i in p.vertices) for p in obj.data.polygons)
    scene = BVHTree.FromPolygons(points, polygons)
    bake_ice(scene)
    # Cosine-weighted hemisphere, with a short range to avoid darkening the whole basin.
    samples = 24
    rays = [Vector((cos(i*2.39996)*t**.5, sin(i*2.39996)*t**.5, (1-t)**.5))
            for i in range(samples) for t in [(i+.5)/samples]]
    for obj in objects:
        if obj.name in ('Cryo beacons', 'Cabin lights', 'Stars and stripes'):
            continue
        mesh = obj.data
        terrain = obj.name in ('Basin floor', 'Ochre escarpment')
        reach = 4.5 if terrain else 1.7
        data = mesh.color_attributes['Pigment'].data
        print('Baking', obj.name, flush=True)
        pigments = np.empty((len(mesh.vertices),4),dtype='f')
        data.foreach_get('color', pigments.ravel())
        for vertex in mesh.vertices:
            normal = vertex.normal
            if normal.length_squared < .1:
                continue
            basis = normal.to_track_quat('Z', 'Y')
            start = vertex.co + normal * (.024 if terrain else .006)
            blocked = 0
            for ray in rays:
                distance = scene.ray_cast(start, basis @ ray, reach)[3]
                if distance is not None:
                    blocked += 1 - distance / reach
            sky = .85 + .33 * normal.z
            pigments[vertex.index,:3] *= sky * max(.18, (1 - blocked / samples)**1.55)
        data.foreach_set('color', pigments.ravel())


bake_occlusion()
bpy.ops.export_scene.gltf(filepath=str(root/'ares-basin.glb'),export_format='GLB',
                          export_animations=False,export_vertex_color='ACTIVE')
