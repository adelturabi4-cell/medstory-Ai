"""Illustrative microscopic views. No patient-specific pathology or quantitative simulation."""
import bpy
from math import sin,cos,pi,sqrt
from mathutils import Vector
import random

def tube(name,points,radius,material):
    curve=bpy.data.curves.new(name,'CURVE')
    curve.dimensions='3D'
    curve.bevel_depth=radius
    curve.bevel_resolution=4
    curve.resolution_u=8
    curve.use_fill_caps=True
    spline=curve.splines.new('POLY')
    spline.points.add(len(points)-1)
    for p,xyz in zip(spline.points,points):p.co=(*xyz,1)
    obj=bpy.data.objects.new(name,curve)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj

def bead(name,pos,radius,material):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=radius,location=pos)
    obj=bpy.context.object
    obj.name=name
    obj.data.materials.append(material)
    for f in obj.data.polygons:f.use_smooth=True
    return obj

def travel(obj,start,end,turn=0):
    for frame,loc in ((1,start),(72,end)):
        obj.location=loc
        if turn:obj.rotation_euler.rotate_axis('X',turn)
        obj.keyframe_insert(data_path='location',frame=frame)
        obj.keyframe_insert(data_path='rotation_euler',frame=frame)
    for curve in obj.animation_data.action.fcurves:
        for key in curve.keyframe_points:key.interpolation='LINEAR'

def red_cell(mesh,material):
    # Evans–Fung biconcave profile, dimensionless radius, no organ proxies.
    vertices=[];faces=[]
    for ring in range(41):
        theta=pi*ring/40
        r=sin(theta)
        h=.5*cos(theta)*(.207+2.002*r*r-1.122*r**4)/3.91
        for j in range(48):
            a=2*pi*j/48
            vertices.append((r*cos(a),r*sin(a),h))
    for i in range(40):
        for j in range(48):
            a=i*48+j;b=i*48+(j+1)%48
            faces.append((a,b,b+48,a+48))
    return mesh('Erythrocyte',vertices,faces,material)

def vessel(mesh,mat,camera,studio,glucose):
    rng=random.Random(73)
    blood=mat('Erythrocyte',(.62,.014,.013),1,.32,True)
    lining=mat('Vessel wall',(.23,.04,.038),1,.44,True)
    wall=mat('Outer vessel',(.68,.19,.13),1,.45,True)
    sugar=mat('Glucose symbols',(.97,.58,.09),1,.28)
    insulin=mat('Insulin symbols',(.065,.81,.86),1,.24)
    v=[];f=[]
    for i in range(45):
        x=-8+i*16/44
        for j in range(78):
            a=-.33+j*(pi+.66)/77
            rad=1.82+.035*sin(i*.6+j*.24)
            v.append((x,rad*sin(a),rad*cos(a)))
    for i in range(44):
        for j in range(77):
            k=i*78+j
            f.append((k,k+1,k+79,k+78))
    ob=mesh('Vessel longitudinal cutaway',v,f,lining)
    ob.data.materials.append(wall)
    mod=ob.modifiers.new('Wall thickness','SOLIDIFY')
    mod.thickness=.15
    mod.material_offset=1
    for sign in (-1,1):
        tube('Cut edge',[(i*.25-8,-.59,sign*1.72) for i in range(65)],.055,wall)
    cell=red_cell(mesh,blood)
    for i in range(27):
        obj=cell if i==0 else cell.copy()
        if i:
            obj.animation_data_clear()
            bpy.context.scene.collection.objects.link(obj)
        x=-7+(i%9)*1.58+rng.uniform(-.22,.22)
        z=(i//9-1)*.85+rng.uniform(-.25,.25)
        y=rng.uniform(-.58,.75)
        obj.scale=(.52,.52,.52)
        obj.rotation_euler=(rng.uniform(.25,1.8),rng.uniform(-1,1),rng.uniform(-1,1))
        travel(obj,(x,y,z),(x+2.9,y+.08,z+.06),rng.uniform(-.52,.52))
    if glucose:
        for i in range(34):
            x=rng.uniform(-7,6);z=rng.uniform(-1.16,1.16);y=rng.uniform(-1.2,-.85)
            if i%5==0:
                ob=tube('Insulin symbol',[(.12*cos(t*.42),.12*sin(t*.42),t*.011-.08) for t in range(16)],.035,insulin)
            else:ob=bead('Glucose symbol',(0,0,0),.073,sugar)
            travel(ob,(x,y,z),(x+2.9,y,z))
    target=Vector((0,0,0))
    camera_obj=camera(target,(2,-12,1.2),8.7)
    studio(target,1.65)
    return camera_obj,target

def nephron(mat,camera,studio):
    # Explanatory glomerular capillary loop and tubule, never a patient lesion.
    cap=mat('Capillary',(.65,.045,.028),1,.35)
    wall=mat('Capsule',(.4,.72,.73),.21,.34)
    tub=mat('Tubule',(.82,.54,.21),1,.42)
    fluid=mat('Filtrate symbols',(.17,.77,1),1,.25)
    center=Vector((-1.48,0,.58))
    def loop(t):
        radius=.59+.15*sin(11*t)
        return center+Vector((radius*cos(4*t),.32*sin(7*t),radius*sin(4*t)))
    tube('Glomerular capillary tuft',[loop(i*pi/180) for i in range(361)],.065,cap)
    tube('Incoming vessel',[(-3.5,0,.74),(-2.5,0,.74),(-1.95,0,.6)],.1,cap)
    bead('Illustrative capsule',center,.91,wall)
    path=[(-.6,0,.5),(-.32,0,.46)]
    for i in range(90):
        t=i/89
        path.append((-.32+t*1.2,0,.46+.26*sin(4*pi*t)))
    path.extend([(1.03,0,.25),(1.03,0,-1.05)])
    for i in range(35):
        a=pi+i*pi/34
        path.append((1.36+.33*cos(a),0,-1.05+.33*sin(a)))
    path.extend([(1.69,0,.65),(1.95,0,.78),(2.27,0,.65),(2.6,0,.78)])
    tube('Nephron tubule schematic',path,.12,tub)
    for i in range(9):
        ob=bead('Filtrate symbol',(0,0,0),.049,fluid)
        for f in range(1,73,3):
            t=(f-1)/71
            j=min(len(path)-1,int(t*len(path)*.72+i*3))
            ob.location=Vector(path[j])+Vector((0,-.13,0))
            ob.keyframe_insert(data_path='location',frame=f)
    target=Vector((0,0,0))
    cam=camera(target,(0,-11,1.3),7.2)
    studio(target,1.2)
    return cam,target


def obstruction(mesh,mat,camera,studio):
    """A generic narrowing schematic; its geometry is not patient imaging."""
    wall=mat('Arterial wall',(.55,.075,.055),1,.38,True)
    plaque=mat('Illustrative narrowing',(.88,.52,.22),1,.46)
    lumen=mat('Lumen',(.065,.025,.034),1,.4)
    cellmat=mat('Erythrocyte',(.7,.025,.02),1,.3,True)
    vertices=[];faces=[]
    segments=64
    for i in range(65):
        x=-7+i*14/64
        narrowing=.42*max(0,1-abs(x)/1.25)**1.5
        radius=.92-narrowing
        for j in range(segments):
            a=2*pi*j/segments
            vertices.append((x,radius*cos(a),radius*sin(a)))
    for i in range(64):
        for j in range(segments):
            a=i*segments+j;b=i*segments+(j+1)%segments
            faces.append((a,b,b+segments,a+segments))
    vessel=mesh('Generic narrowing vessel',vertices,faces,wall)
    vessel.data.materials.append(lumen)
    vessel.modifiers.new('Vessel wall thickness','SOLIDIFY').thickness=.12
    for sign in (-1,1):
        plaque_obj=bead('Illustrative plaque', (0,sign*.48,0), .63, plaque)
        plaque_obj.scale=(1.25,.56,1.12)
    rng=random.Random(31)
    for i in range(14):
        obj=bead('Flow cell', (0,0,0), .18, cellmat)
        z=rng.uniform(-.32,.32)
        y=rng.uniform(-.32,.32)
        start=-6.4+(i%7)*.28
        travel(obj,(start,y,z),(6.4,y,z),rng.uniform(-.08,.08))
    target=Vector((0,0,0))
    cam=camera(target,(1,-13,1.6),8.4)
    studio(target,1.4)
    return cam,target


def cellular(mesh,mat,camera,studio):
    """Illustrative insulin-receptor and glucose transport, not patient pathology."""
    membrane=mat('Cell membrane',(.15,.65,.69),.36,.3,True)
    cytoplasm=mat('Cytoplasm',(.16,.36,.45),.23,.42,True)
    nucleus=mat('Cell nucleus',(.44,.19,.35),.72,.35)
    receptor=mat('Insulin receptor',(.16,.87,.81),1,.27)
    insulin=mat('Insulin ligand',(.04,.88,.94),1,.25)
    sugar=mat('Glucose',(.99,.63,.12),1,.25)
    bead('Illustrative cell', (0,0,0), 2.25, membrane).scale=(1.05,.82,.76)
    bead('Cell interior', (0,.03,0), 1.72, cytoplasm).scale=(1.08,.82,.76)
    bead('Nucleus', (.52,.25,.02), .57, nucleus)
    gate_y=-1.53
    for x in (-.85,0,.85):
        tube('Transporter channel',[(x,gate_y-.23,-.42),(x,gate_y+.23,-.42)],.105,receptor)
        tube('Receptor arm',[(x,gate_y-.18,-.42),(x,gate_y-.34,-.1),(x,gate_y-.18,.12)],.065,receptor)
        for i in range(3):
            obj=bead('Glucose entering cell',(0,0,0),.13,sugar)
            start=(-1.4+i*.7,-2.05,.18+i*.12)
            travel(obj,start,(x,-.55,.18+i*.12))
    for x in (-1.05,0,1.05):
        ligand=bead('Insulin ligand',(0,0,0),.11,insulin)
        travel(ligand,(x,-2.8,.68),(x,-1.92,.68))
    target=Vector((0,0,0))
    cam=camera(target,(1,-12,1.1),7.1)
    studio(target,1.2)
    return cam,target


def create(shot,mesh,mat,camera,studio):
    if shot=='filtration':return nephron(mat,camera,studio)
    if shot=='obstruction':return obstruction(mesh,mat,camera,studio)
    if shot=='cellular':return cellular(mesh,mat,camera,studio)
    return vessel(mesh,mat,camera,studio,shot=='glucose')
