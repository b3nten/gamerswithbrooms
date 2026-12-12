"""Build Ares Basin. Run Blender in background with --python tools/mars.py."""
from math import cos, sin, pi, tau
from pathlib import Path
import runpy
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


def image(name, rgb, alpha=None):
    pic = bpy.data.images.new(name, rgb.shape[1], rgb.shape[0], alpha=alpha is not None)
    pic.colorspace_settings.name = 'Non-Color'
    if alpha is None:
        alpha = np.ones(rgb.shape[:2])
    else:
        # Preserve independent material data through transparent PNG texels.
        pic.alpha_mode = 'CHANNEL_PACKED'
    pic.pixels.foreach_set(np.dstack((rgb, alpha)).astype('f').ravel())
    pic.pack()
    return pic


# The rotating globe has its own NumPy/Pillow bake in tools/earth.py.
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


dust()
verts, faces, colors = [], [], []
pose = Matrix.Identity(4)


def rock_surface(cliff, stone):
    """Tileable colour and tangent-space relief from one field of erosion."""
    y,x = np.indices((512,512))/512
    warp = .025*noise(x,y,1/4,4) + .007*noise(x,y,1/16,16)
    v = y + warp
    if cliff or stone:
        fractures = noise(x+warp*.4,y*.25,1/32,8)
        beds = noise(x*.125,v,1/64,8)
        ash = noise(x,v,1/128,128)
        broken = np.exp(-abs(fractures+.21*ash)*9)
        relief = beds*.63 + ash*.24 - broken*.65 + noise(x,v,1/16,16)*.54
        if cliff:
            # Thin, dark tuff bands wrap around the exposed caprock.
            layer = noise(x*.125,v,1/32,4) + .12*ash
            relief += .42*layer - .93*np.exp(-abs(layer+.23)*12)
        ledges = np.roll(relief,-2,axis=0) - np.roll(relief,2,axis=0)
        tone = np.clip(.78 + .21*relief + .28*ledges, .15, 1)
        rgb = np.stack((tone,tone*(.94+.11*beds),tone*(.91+.15*beds)),axis=-1)
        return rgb,relief*(.44 if cliff else .55)
    # Windward faces are smooth. Oxides settle preferentially in the troughs.
    grain = sum(noise(x,v,1/k,k)*(8/k)**.34 for k in (8,16,32,64,128,256))
    ripple = np.sin((v + .012*grain)*tau*22)
    sand = np.random.default_rng(987).normal(0,1,x.shape)
    pebbles = np.maximum(0, noise(x,v,1/128,128)-.55)
    height = .27*grain + .18*ripple + .068*sand + 1.5*pebbles
    tone = np.clip(.87+.089*grain+.037*ripple+.043*sand-.61*pebbles,.19,1)
    return np.stack((tone,tone*(1-.17*pebbles),tone*(.93-.22*pebbles)),axis=-1),height


def station_surface():
    """Worn composite panels, shallow seams, fasteners and scuffing."""
    y,x = np.indices((256,256))/256
    mottling = sum(noise(x,y,1/k,k) for k in (4,8,16,32,64,128))
    u = abs((x*2)%1-.5)
    v = abs((y*4)%1-.5)
    seam = smooth((u-.478)*81)+smooth((v-.464)*59)
    rivet = smooth((.022-np.hypot(u-.432,(v-.379)*.5))*130)
    etch = np.maximum(noise(x*.125,y,1/128,16)-.55,0)
    patina = smooth((mottling-.54)*.67)
    tone = np.clip(.965-.41*seam-.14*rivet-.075*patina-.23*etch,.21,1)
    rgb = np.stack((tone,tone-.046*patina,tone-.092*patina),axis=-1)
    return rgb,.16*rivet-.14*seam+.023*mottling-.11*etch


def add_surface(graph, shader, name, surface):
    rgb,height = surface
    dx = np.roll(height,1,axis=1) - np.roll(height,-1,axis=1)
    dy = np.roll(height,1,axis=0) - np.roll(height,-1,axis=0)
    normal = np.stack((dx,dy,np.ones_like(dx)),axis=-1)
    normal /= np.linalg.norm(normal,axis=-1,keepdims=True)
    base = graph.nodes.new('ShaderNodeTexImage')
    base.image = image(name+' pigment',np.clip(rgb,0,1))
    graph.links.new(base.outputs[0],shader.inputs['Base Color'])
    tex = graph.nodes.new('ShaderNodeTexImage')
    tex.image = image(name+' relief',.5+.5*normal)
    bump = graph.nodes.new('ShaderNodeNormalMap')
    graph.links.new(tex.outputs[0],bump.inputs['Color'])
    graph.links.new(bump.outputs[0],shader.inputs['Normal'])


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
    engineering = name in ('Ares Station','Expedition vehicles')
    if terrain or stone or engineering:
        surface = station_surface() if engineering else rock_surface(cliff,stone)
        add_surface(graph,shader,name,surface)
        points = np.array(verts)
        idx = np.empty(len(mesh.loops),dtype='i')
        mesh.loops.foreach_get('vertex_index',idx)
        if engineering:
            # Project material in the plane of each metal plate.
            normals = np.empty((len(mesh.polygons),3),dtype='f')
            mesh.polygons.foreach_get('normal',normals.ravel())
            axis = np.argmax(abs(normals),axis=1).repeat([len(f) for f in faces])
            x,y,z = points[idx].T
            uv = np.stack([np.where(axis==0,y,x),np.where(axis==2,y,z)],axis=-1)
            uv *= .37 if name == 'Ares Station' else .89
        elif cliff:
            uv = points[idx] @ np.array([[.095,.004],[.018,-.003],[.005,.084]])
        elif stone:
            uv = points[idx] @ np.array([[.54,.15],[-.35,.33],[.041,.69]])
        else:
            uv = points[idx] @ np.array([[.26,.03],[-.03,.26],[.08,.32]])
        layer = mesh.uv_layers.new(name='Surface')
        layer.data.foreach_set('uv',uv.astype('f').ravel())
    if engineering:
        # glTF requires triangle or quad faces to derive tangent frames on end caps.
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts)>4])
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.polygons.foreach_set('use_smooth',np.ones(len(mesh.polygons),dtype=bool))
        mesh.set_sharp_from_angle(angle=.93)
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


def pipe(a,b,r,color,n=10,end=None):
    if r <= .057 and n <= 12:
        n = 5
    elif r <= .14 and n <= 12:
        n = 7
    rot = (Vector(b)-Vector(a)).to_track_quat('Z','Y').to_matrix()
    points = [Vector(p)+rot @ Vector((rad*cos(tau*i/n),rad*sin(tau*i/n),0))
              for p,rad in [(a,r),(b,r if end is None else end)] for i in range(n)]
    # Most small pipes are joined end-to-end. Omit hidden caps and share
    # the side normals on vehicle trims and cylindrical pressure vessels.
    caps = [] if r <= .049 else [tuple(reversed(range(n))),tuple(range(n,2*n))]
    geom(points, caps+
         [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)], color)


# Denser grid at the ice lip. Terraces break up the eroded crater wall.
def axis(extent):
    positive = np.r_[np.arange(0,extent,.235),np.arange(extent,34,.91),np.arange(34,74,1.79),np.arange(74,115,5.9)]
    return np.r_[-positive[:0:-1],positive]


x,y = np.meshgrid(axis(7),axis(26))
r = np.hypot(x,y)
d = np.maximum(abs(x)-3.78,abs(y)-24.9)
edge = d + .75*noise(x,y,3)+.33*noise(x,y,1)+.14*noise(x,y,.32)
h = -.29+.49*smooth((edge+.55)*1.4)+.074*noise(x,y,.43)+.14*noise(x,y,2)
h += smooth((d-3)/8)*(1.05+.98*noise(x,y,8)+.52*noise(x,y,3))
warp = noise(x,y,8)*2.4
cliff = smooth((noise(x+warp,y,16)+.22)*2.7)
# Incised channels cut the edge of the plateau, leaving the top intact.
fold = noise(x,y,12)*1.3 + noise(x,y,3)*.45
flutes = abs(noise(x+fold, y*.55, 2.9))**.65
buttress = smooth((noise(x+.36*fold,y*.56,5)+.11)*3.3)
rim = r + 3*noise(x,y,9) + 3.8*(flutes-.5) + 7*(buttress-.5)
talus = smooth((rim-32)/23)
shelf = smooth((rim-42)/8)
cap = smooth((rim-52)/5)
wall = talus*(6+5*cliff+4*noise(x,y,21)) + shelf*(4+2*cliff)
wall += cap*(1.4 + 5*smooth((noise(x+warp,y,11)+.09)*4))
wall += talus*(3.8*(buttress-.5) + noise(x,y,4))
wall *= 1-.80*np.exp(-((x-.115*y)/13)**2)-.61*np.exp(-((x+.78*y)/16)**2)
# Taper fine erosion towards the top to keep the skyline weathered.
h = h*(1-.49*cap) + wall + talus*(1-.72*cap)*(1.1*noise(x,y,2)+.48*np.sin(wall*2))
h = np.where(d < -1.10,-.45,h)
shade = .83+.14*noise(x,y,1.4)+.21*noise(x,y,6)+.13*np.sin(h*5+warp)
shade *= 1 + .2*np.sin(wall*3.6 + warp*.6) + .11*noise(x,y,2.5)
shade *= .48+.52*smooth((edge+.14)*2.8)
strata = h + .44*fold
beds = .78 + .24*np.sin(strata*1.5) + .17*np.sin(strata*3.7)
shade *= 1 + smooth((r-30)/14)*(beds - .5*flutes + .16)
oxide = smooth(.5+.34*noise(x,y,3.25)+.34*np.sin(1.72*strata))
rgb = shade[:,:,None]*([.46,.098,.048]+oxide[:,:,None]*[.26,.109,.049])
# Dark basalt seams follow the eroded layers on the scarp.
seams = smooth((.135-abs(np.sin(strata*.66)))*9)*smooth((r-34)/14)
rgb *= 1-seams[:,:,None]*[.61,.48,.24]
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


def ground_height(a, b, x=x, y=y, h=h):
    # Interpolate the terrain grid so even small pebbles sit on the slope.
    j, i = np.searchsorted(x[0], a)-1, np.searchsorted(y[:,0], b)-1
    u = (a-x[i,j]) / (x[i,j+1]-x[i,j])
    v = (b-y[i,j]) / (y[i+1,j]-y[i,j])
    return (1-v)*((1-u)*h[i,j]+u*h[i,j+1]) + v*((1-u)*h[i+1,j]+u*h[i+1,j+1])


def boulder(a, b, z, size, tint):
    # Broken strata with a tilted fracture plane and a chipped shoulder.
    large = size > .26
    n = 7 if large else 4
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
            # Keep the two thin shoulder rings in order even on flat rocks.
            jitter = .012 if large and k in (2,3) else .045
            dz = level*height + x*tilt + rng.uniform(-jitter,jitter)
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


for i in range(1510):
    a = rng.choice([-1,1])*rng.uniform(3.5,24 if i < 1120 else 8)
    b = rng.uniform(-32,32)
    z = ground_height(a,b)
    if z < .03: continue
    size = rng.uniform(.045,.95)**3 * min(1.64,(abs(a)-3)*.21) if i < 1120 else rng.uniform(.03,.13)
    if size < .023: continue
    # Leave the vehicle bays and stair landings clear of large blocks.
    if min(np.hypot(a+7.7,b+11), np.hypot(a-5.84,b-19)) < 2.7:
        size *= .22
    tint = rng.uniform(.19,.66)*np.array([1,.39,.22])
    boulder(a,b,z,size,tint)
# Buried plates at the bank, with clusters of smaller splinters below.
for a,b,size in [(-6.36,-17,1.04),(6.5,-15,1.14),(6.12,-10,.82),(-5.82,-5,.74),
                (5.43,1,.71),(-6.5,9,1.33),(6.21,9,.84),(-5.65,17,.88),(-6.69,20,1.01)]:
    for j in range(18):
        u = a + rng.uniform(-.78,.78)
        v = b + rng.uniform(-1.18,1.18)
        scale = size*(1 if j==0 else rng.uniform(.16,.67)**1.66)
        z = ground_height(u,v)
        tint = rng.uniform(.28,.52)*np.array([1,.36,.18])
        boulder(u,v,z,scale,tint)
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
            for i in range(18):
                t = tau*i/18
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
    # Radiator covers and hinged dust shrouds over the sample carousel.
    for side in (-1,1):
        for i in range(3):
            x = side*(.45+.13*i)
            box((x,-1.275,.88),(.056,.056,.24),steel)
        for level in (.77,.95,1.19):
            box((side*.76,-1.23,level),(.19,.16,.064),gold)
        box((side*.58,-.72,2.74),(.042,.44,.54),amber)
        pipe((.17*side-.33,-.71,2.95),(.17*side-.33,-.71,3.09),.04,steel)
    for i in range(5):
        box((-.4+.073*i,-2.38,.82),(.045,.15,.21),steel)
    pipe((-.83,-.83,1.35),(-.83,-.83,2.27),.022,ivory)
    lamp((-.83,-.83,2.27),(.072,.072,.09))



place(-7.7,-11,.22,.78)
rover()
place(5.84,19,.21,-.68)
rover()
batch('Expedition vehicles',.41,.19)


# The client attaches animated cloth to each mast in ares_basin().
for x,y in ((4.38,-6),(-5.7,22)):
    place(x,y,.12)
    pipe((0,0,-.25),(0,0,4.56),.046,steel)
    pipe((0,0,4.55),(0,0,4.68),.074,gold)
    for z in (3.05,4.48):
        pipe((0,0,z-.035),(0,0,z+.035),.063,gold)
batch('Masts',.44,.32)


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


def designation(center, number, size):
    # Stencilled airlock numbers built from a small segmented alphabet.
    x,y,z = center
    for i,digit in enumerate(number):
        segments = {'0':'abcdef','1':'bc','2':'abged','3':'abgcd','4':'fgbc'}[digit]
        u = x + (i-.5)*size*.77
        for seg in segments:
            if seg in 'agd':
                box((u,y,z+size*(1-'agd'.index(seg))*.46),(.52*size,.025,.09*size),ivory)
            else:
                v = -1 if seg in 'fe' else 1
                w = -1 if seg in 'ec' else 1
                box((u+.25*v*size,y,z+.23*w*size),(.09*size,.025,.38*size),ivory)


def habitat(radius, roof, number):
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
    for i in range(24):
        if i%5 == 1: continue
        t = (i+.5)*tau/24
        box((1.024*radius*cos(t),1.024*radius*sin(t),2.41),(.051,.071,.49),steel,t)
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
    # Telemetry loft, external service catwalks and cable trays.
    for side in (-1,1):
        for j in range(4):
            theta = -.83 + j*.43
            def rail(t, z):
                return (side*radius*1.13*cos(t),radius*1.13*sin(t),z)
            pipe(rail(theta,4.27),rail(theta,4.89),.032,steel,5)
            for z in (4.52,4.88):
                pipe(rail(theta,z),rail(theta+.43,z),.026,amber,5)
            box((side*radius*1.07*cos(theta+.215),radius*1.07*sin(theta+.215),4.21),
                (.74,radius*.49,.118),steel,(theta+.215)*side)
        for j in range(4):
            x=side*(1.51+j*.11)
            pipe((x,-radius+.22,.63),(x,-radius+.22,3.54),.044,amber if j==1 else steel,6)
        for z in (.78,1.39,3.42):
            box((side*1.67,-radius+.205,z),(.58,.21,.086),black)
        for j in range(2):
            pipe((side*1.33,-radius-.82,.5+j*1.7),(side*1.33,-radius-.82,1.54+j*1.7),.053,gold)
    box((0,-radius-.68,3.69),(2.45,.27,.78),steel)
    box((0,-radius-.835,3.69),(2.28,.06,.69),black)
    designation((0,-radius-.88,3.69),number,.59)
    for side in (-1,1):
        for j in range(3):
            box((side*(.66+j*.13),-radius-.89,3.69),(.067,.047,.39),amber)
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


for number,x,y,r,angle,roof in [('01',15,4,4.2,-.77,'dome'),('02',14,15,3.45,-.44,'relay'),
                         ('03',-16,11,4.4,.86,'bridge'),('04',-9,27,3,.56,'dome')]:
    place(x,y,1.16,angle)
    habitat(r,roof,number)
place(0,0,0)
pipe((15,4,3.1),(14,15,3.1),1.47,ivory,20)
for j in range(9):
    pipe((14.5,7+j*.64,3.1),(14.5,7.12+j*.64,3.1),1.67,steel,20)
for x,y in [(-18,1),(11,-4),(12,25)]:
    for i in range(3):
        place(x+i*3.66,y,1.84,.18)
        pipe((0,0,-2),(0,0,0),.1,steel)
        box((0,0,0),(3.5,2.3,.1),steel)
        for j in range(8):
            for k in range(5):
                u,v = (j-3.5)*.43,(k-2)*.45
                # The housing already encloses the photovoltaic wafers.
                geom([(u+du,v+dv,.062) for du,dv in [(-.2,-.21),(.2,-.21),(.2,.21),(-.2,.21)]],
                     [(0,1,2,3)],glass)
for side in [-1,1]:
    for y in [-19,-15,-4,4,12,19]:
        place(side*4.4,y,0)
        pipe((0,0,-.45),(0,0,.33),.16,steel,8,.122)
        pipe((0,0,.33),(0,0,.69),.09,black,8)
        for z in (.37,.53,.67):
            pipe((0,0,z),(0,0,z+.038),.12,amber if z<.54 else steel,8)
        for z in (.74,.82,.9):
            lamp((0,0,z),(.154,.154,.052))
        pipe((0,0,.936),(0,0,.981),.154,black,8,.112)
        for k in (-1,1):
            box((side*.086,k*.076,.815),(.028,.028,.25),steel)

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
# Service ring and rotation collar join the three tower legs to the dish.
pipe((0,0,8.91),(0,0,9.1),.52,steel)
pipe((0,0,9.1),(0,0,9.32),.37,amber)
pipe((0,0,9.32),(0,0,10),.17,steel)
pipe((0,0,10),(.44,-.58,10.56),.34,ivory,32,1.48)
pipe((.44,-.58,10.56),(.48,-.63,10.61),1.42,steel,32)
pipe((.44,-.58,10.56),(1.02,-1.34,11.31),.06,ivory)
lamp((1.02,-1.34,11.31),(.17,.17,.17))
# A parked ascent craft on the eastern ridge. Bands share the hull material,
# with a separate spine for lights and an open truss silhouetted against the sky.
place(11.6,34.5,1.75,-.18)
pose = pose @ Matrix.Scale(.79,4)
pipe((0,0,-4),(0,0,.16),4.35,steel,20)
for z,h,r,end,c in [
    (.15,1.55,1.35,.83,black),(1.7,.56,1.62,1.79,steel),(2.26,2.7,1.79,1.79,amber),
    (4.96,.36,1.8,1.8,black),(5.32,5.8,1.79,1.79,ivory),(11.12,.46,1.8,1.8,amber),
    (11.58,1.3,1.79,1.79,steel),(12.88,2.5,1.79,1.54,ivory),
    (15.38,.64,1.54,1.36,glass),(16.02,1.54,1.36,.62,ivory),(17.56,.44,.62,.14,black)]:
    pipe((0,0,z),(0,0,z+h),r,c,24,end)
for i in range(4):
    t = i*tau/4
    for j in range(2):
        u=t+(j-.5)*.08
        pipe((1.78*cos(u),1.78*sin(u),2.39),(1.78*cos(u),1.78*sin(u),12.87),.052,steel,5)
    pipe((1.73*cos(t),1.73*sin(t),4.28),(3.59*cos(t),3.59*sin(t),.35),.18,steel,7)
    pipe((1.61*cos(t),1.61*sin(t),2.04),(3.55*cos(t),3.55*sin(t),.41),.096,amber,7)
    box((3.56*cos(t),3.56*sin(t),.25),(.7,.61,.18),black,t)
    lamp((1.81*cos(t),1.81*sin(t),11.34),(.21,.21,.27))
# The hull numbers and aft stabilizers stand clear of the plumbing.
for j in range(4):
    t = (j+.5)*tau/4
    def fin(u,w,h,t=t):
        return (u*cos(t)-w*sin(t), u*sin(t)+w*cos(t), h)
    geom([fin(u,w,h) for w in (-.084,.084) for u,h in
          [(1.71,2.58),(3.21,1.78),(2.78,4.11),(1.72,6.35)]],
         [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3)],ivory)
    for i in range(3):
        a=t+(i-1)*.115
        box((1.58*cos(a),1.58*sin(a),15.51),(.11,.085,.46),steel,a)
    lamp((3.14*cos(t),3.14*sin(t),1.94),(.17,.17,.14))
for j in range(3):
    z=7.06+j*.27
    pipe((0,0,z),(0,0,z+.14),1.808,amber if j==1 else black,24)
designation((0,-1.802,9.18),'01',1.59)
for j in range(8):
    z=j*1.93
    for side in (-1,1):
        x = 4.06+.74*side
        pipe((x,0,z),(x,0,z+1.93),.104,ivory,6)
        pipe((x,0,z),(4.06-.74*side,0,z+1.93),.065,amber,5)
    box((4.06,0,z),(1.73,.81,.11),steel)
    if j in (3,6):
        box((2.66,0,z),(2.33,.81,.33),steel)
box((4.06,0,15.52),(2.2,1.35,.48),amber)
lamp((4.06,0,15.96),(.31,.28,.35))

# Parked, dust-coated battery pods and their pressure hoses.
for x,y,angle in [(-9.3,-6.9,.32),(7.9,-2,-.34),(-7.7,6,.71),(7.7,13,-.7)]:
    place(x,y,.13,angle)
    for i in range(3):
        a = (i-1)*.81
        box((a,0,.28),(.74,1.03,1.13),steel)
        box((a,0,.82),(.81,1.09,.16),ivory)
        box((a,-.55,.45),(.62,.09,.41),black)
        for u in (-.24,.24):
            box((a+u,-.57,.49),(.039,.08,.72),amber)
        lamp((a,-.61,.54),(.19,.025,.039))
    # Flexible power lines leave the side of the pods and terminate at
    # the closest illuminated marker, following the surface of the dune.
    side = 1 if x > 0 else -1
    stop = min((-19,-15,-4,4,12,19),key=lambda t: abs(y-t))
    start = pose @ Vector((-1.16*side,-.18,.28))
    place(0,0,0)
    for line in range(2):
        for k in range(17):
            t = k/16
            a = start.x*(1-t)+4.4*side*t + .31*sin(t*tau)
            b = start.y*(1-t)+stop*t + (.49+.19*line)*sin(t*pi)
            level = ground_height(a,b)+.042
            pt = (a,b,max(level,start.z*(1-4*t)))
            if k:
                pipe(previous,pt,.034,amber if line==0 else black,5)
            previous = pt
batch('Ares Station',.52,.19)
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
        if obj.name in ('Cryo beacons', 'Cabin lights'):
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
            # Warm bounce off the canyon floor around the shadow terminator.
            base = pigments[vertex.index,:3]
            base *= sky * max(.18, (1 - blocked / samples)**1.55)
            if obj.name in ('Ares Station', 'Expedition vehicles'):
                elevation = vertex.co.z
                dust = .19 * max(0,1-elevation/2.4) * max(0,.6+normal.z)
                base[:] = base * (1-dust) + dust*np.array([.44,.14,.048])
        data.foreach_set('color', pigments.ravel())


bake_occlusion()
bpy.ops.export_scene.gltf(filepath=str(root/'ares-basin.glb'),export_format='GLB',
                          export_animations=False,export_tangents=True,export_vertex_color='ACTIVE')

# Blender does not put the --python script directory on sys.path.
runpy.run_path(str(Path(__file__).with_name('terrain_sections.py')))['partition'](root/'ares-basin.glb')
