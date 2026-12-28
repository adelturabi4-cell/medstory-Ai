"""Blender 4.5.7, CPU Cycles. Anatomy from BodyParts3D, not proxy solids."""
from pathlib import Path
import sys,json,math,time
import bpy
from mathutils import Vector
from math import sin,cos,pi

ROOT=Path(__file__).resolve().parents[1]
args=sys.argv[sys.argv.index('--')+1:]
shot=args[0]
movie='motion' in args
preview='preview' in args
still_output=Path(args[args.index('--still')+1]) if '--still' in args else None
context=args[args.index('--context')+1].split(',') if '--context' in args else []
library='--library' in args
alternate='--alternate' in args
start=time.monotonic()
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.render.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=3 if movie else 9
s.cycles.use_denoising=True
s.cycles.max_bounces=3
s.cycles.transparent_max_bounces=12
s.render.use_persistent_data=True
s.render.threads_mode='FIXED'
s.render.threads=10
s.render.resolution_x=1280
s.render.resolution_y=720
s.render.resolution_percentage=50 if movie else 100
if library:
    s.render.resolution_percentage=125
    s.cycles.samples=12
s.render.fps=24
s.render.image_settings.file_format='PNG'
s.render.image_settings.color_mode='RGB'
s.render.image_settings.compression=12
s.view_settings.view_transform='AgX'
s.view_settings.look='AgX - Medium High Contrast'
s.world=bpy.data.worlds.new('Studio')
s.world.use_nodes=True
s.world.node_tree.nodes['Background'].inputs[0].default_value=(.015,.046,.067,1)
s.world.node_tree.nodes['Background'].inputs[1].default_value=.42
sys.path.insert(0,str(ROOT/'src'))
db=json.loads((ROOT/'assets/meshes.json').read_text()) if (ROOT/'assets/meshes.json').exists() else {}
db.update(json.loads((ROOT/'assets/extra.json').read_text()))
def mat(name,color,alpha=1,rough=.44,texture=False):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    tree=m.node_tree
    p=tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=rough
    p.inputs['Specular IOR Level'].default_value=.38
    if texture:
        p.inputs['Subsurface Weight'].default_value=.08
        p.inputs['Subsurface Scale'].default_value=.012
        p.inputs['Subsurface Radius'].default_value=(1,.42,.2)
        noise=tree.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value=16
        noise.inputs['Detail'].default_value=5
        noise.inputs['Roughness'].default_value=.65
        bump=tree.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.18
        bump.inputs['Distance'].default_value=.014
        tree.links.new(noise.outputs['Fac'],bump.inputs['Height'])
        tree.links.new(bump.outputs['Normal'],p.inputs['Normal'])
        ramp=tree.nodes.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color=(*(x*.54 for x in color),1)
        ramp.color_ramp.elements[1].color=(*(x*1.28 for x in color),1)
        tree.links.new(noise.outputs['Fac'],ramp.inputs[0])
        tree.links.new(ramp.outputs[0],p.inputs['Base Color'])
    if alpha<1:
        transparent=tree.nodes.new('ShaderNodeBsdfTransparent')
        mix=tree.nodes.new('ShaderNodeMixShader')
        mix.inputs[0].default_value=alpha
        tree.links.new(transparent.outputs[0],mix.inputs[1])
        tree.links.new(p.outputs[0],mix.inputs[2])
        tree.links.new(mix.outputs[0],tree.nodes['Material Output'].inputs[0])
    return m

def mesh(name,verts,faces,material):
    me=bpy.data.meshes.new(name)
    me.from_pydata(verts,[],faces)
    me.validate()
    me.update()
    ob=bpy.data.objects.new(name,me)
    s.collection.objects.link(ob)
    me.materials.append(material)
    for poly in me.polygons:poly.use_smooth=True
    return ob

def load(group,material,sub=0):
    result=[]
    for part in db[group]:
        v=[];f=[]
        for ln in (ROOT/'assets/mesh'/(part['id']+'.obj')).read_text('utf8').splitlines():
            if ln.startswith('v '):v.append(tuple(float(x)*.01 for x in ln.split()[1:4]))
            elif ln.startswith('f '):f.append(tuple(int(x.split('/')[0])-1 for x in ln.split()[1:]))
        ob=mesh(group+' '+part['id'],v,f,material)
        if sub:
            mod=ob.modifiers.new('Surface refinement','SUBSURF')
            mod.levels=mod.render_levels=sub
        result.append(ob)
    return result

def center(group):
    lo=Vector([min(x['lo'][i] for x in db[group]) for i in range(3)])
    hi=Vector([max(x['hi'][i] for x in db[group]) for i in range(3)])
    return (lo+hi)*.005


def animate_scale(objects,target,keyframes):
    pivot=bpy.data.objects.new('Physiology motion pivot',None)
    s.collection.objects.link(pivot)
    pivot.location=target
    for obj in objects:
        world=obj.matrix_world.copy()
        obj.parent=pivot
        obj.matrix_world=world
    for frame,value in keyframes:
        pivot.scale=(value,value,value)
        pivot.keyframe_insert(data_path='scale',frame=frame)
    if pivot.animation_data and pivot.animation_data.action:
        for curve in pivot.animation_data.action.fcurves:
            for key in curve.keyframe_points:key.interpolation='BEZIER'

def animate_cardiac_contraction(objects):
    pattern=((1,0),(3,.12),(6,1),(10,.25),(14,0))
    for obj in objects:
        if obj.type!='MESH' or len(obj.data.vertices)==0:
            continue
        obj.shape_key_add(name='Relaxed')
        contraction=obj.shape_key_add(name='Systolic contraction')
        lo=Vector([min(vertex.co[i] for vertex in obj.data.vertices) for i in range(3)])
        hi=Vector([max(vertex.co[i] for vertex in obj.data.vertices) for i in range(3)])
        center=(lo+hi)*.5
        ratio=Vector((.96,.98,.95))
        for index,vertex in enumerate(obj.data.vertices):
            offset=vertex.co-center
            contraction.data[index].co=center+Vector(
                (offset.x*ratio.x,offset.y*ratio.y,offset.z*ratio.z)
            )
        for cycle in range(4):
            for offset,value in pattern:
                frame=1+cycle*18+offset-1
                if frame<=72:
                    contraction.value=value
                    contraction.keyframe_insert(data_path='value',frame=frame)
        contraction.value=0
        contraction.keyframe_insert(data_path='value',frame=72)
    for obj in objects:
        action=(obj.data.shape_keys.animation_data.action
                if obj.type=='MESH' and obj.data.shape_keys else None)
        if action:
            for curve in action.fcurves:
                for key in curve.keyframe_points:key.interpolation='BEZIER'


def append_approved_collection(name):
    library=ROOT/'assets/z_anatomy/approved_organs.blend'
    if not library.is_file():
        raise FileNotFoundError(f"Approved Z-Anatomy library is missing: {library}")
    with bpy.data.libraries.load(str(library),link=False) as (source,destination):
        if name not in source.collections:
            raise ValueError(f"Unapproved Z-Anatomy collection: {name}")
        destination.collections=[name]
    collection=destination.collections[0]
    s.collection.children.link(collection)
    bpy.context.view_layer.update()
    objects=list(collection.all_objects)
    if not objects:
        raise ValueError(f"Z-Anatomy collection has no renderable objects: {name}")
    return objects


def object_bounds(objects):
    corners=[
        obj.matrix_world @ Vector(corner)
        for obj in objects if obj.type=='MESH'
        for corner in obj.bound_box
    ]
    if not corners:
        raise ValueError('Selected anatomical collection contains no mesh geometry')
    lo=Vector([min(point[i] for point in corners) for i in range(3)])
    hi=Vector([max(point[i] for point in corners) for i in range(3)])
    return (lo+hi)*.5,hi-lo


def load_bodyparts_group(group_id,material):
    groups=json.loads((ROOT/'assets/medical_asset_groups.json').read_text('utf8'))['groups']
    group=groups.get(group_id)
    if not group or group.get('source_id')!='bodyparts3d':
        raise ValueError(f"Dynamic Blender render is limited to approved BodyParts3D groups: {group_id}")
    db['_dynamic_asset']=group['meshes']
    lo=Vector([min(part['lo'][i] for part in group['meshes']) for i in range(3)])
    hi=Vector([max(part['hi'][i] for part in group['meshes']) for i in range(3)])
    target=(lo+hi)*.005
    extent=max((hi-lo)*.01)
    objects=load('_dynamic_asset',material)
    return objects,target,extent

def dynamic_asset(group_id,output_path):
    material=mat('Selected anatomical structure',(.7,.24,.19),1,.4,True)
    objects,target,extent=load_bodyparts_group(group_id,material)
    cam=camera(target,(extent*.65,-extent*3.2,extent*.3),extent*2.25)
    studio(target,max(extent*.12,.45))
    s.render.filepath=str(output_path)
    bpy.ops.render.render(write_still=True)
    print('RENDER_ASSET',group_id,len(objects),round(time.monotonic()-start,2),'s',flush=True)

def look(o,target):
    o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()

def camera(target,offset,width):
    cam=bpy.data.cameras.new('Clinical camera')
    cam.type='ORTHO'
    cam.ortho_scale=width
    cam.clip_end=200
    obj=bpy.data.objects.new('Clinical camera',cam)
    s.collection.objects.link(obj)
    s.camera=obj
    obj.location=Vector(target)+Vector(offset)
    look(obj,target)
    return obj

def light(name,target,offset,color,power,size):
    l=bpy.data.lights.new(name,'AREA')
    l.energy=power
    l.color=color
    l.shape='DISK'
    l.size=size
    o=bpy.data.objects.new(name,l)
    s.collection.objects.link(o)
    o.location=Vector(target)+Vector(offset)
    look(o,target)

def studio(target,scale=1):
    for name,off,col,power,size in [('Key',(-3,-4,5),(1,.83,.72),830,5),
         ('Fill',(4,-3,1),(.48,.82,1),490,4),('Rim',(1,3,4),(.5,.86,1),1100,3),
         ('Bounce',(-2,2,-3),(1,.52,.37),285,4)]:
        light(name,target,Vector(off)*scale,col,power*scale**2,size*scale)

def frame_organs(objects,offset,fill):
    """Fit visible vertices in camera space, including the portrait dimension."""
    target,dimensions=object_bounds(objects)
    cam=camera(target,offset,1)
    axes=cam.rotation_euler.to_matrix().transposed()
    points=[axes @ (obj.matrix_world @ vertex.co - target)
            for obj in objects for vertex in obj.data.vertices]
    bounds=[(min(p[i] for p in points),max(p[i] for p in points)) for i in (0,1)]
    shift=Vector(((bounds[0][0]+bounds[0][1])/2,(bounds[1][0]+bounds[1][1])/2,0))
    target+=axes.transposed() @ shift
    cam.location=target+Vector(offset)
    width,height=[high-low for low,high in bounds]
    cam.data.ortho_scale=max(width,height*16/9)/fill
    studio(target,max(dimensions)*.75)
    return cam,target

def focused_body():
    skin=load('skin',mat('Body outline',(.09,.34,.43),.21,.46))
    load('spine',mat('Spine',(.48,.61,.66),.32,.5))
    load('thorax',mat('Ribs',(.52,.68,.69),.18,.5))
    if 'pancreas' in context:
        load('pancreas',mat('Pancreas',(.96,.42,.09),1,.39,True),1)
    if 'kidneys' in context:
        for side in ('right','left'):
            load(side+'_kidney',mat('Kidney',(.85,.12,.08),1,.34,True),1)
    if 'heart' in context:
        load('heart',mat('Heart',(.9,.08,.04),1,.35,True))
    if 'brain' in context:
        load('brain',mat('Brain',(.89,.45,.12),1,.37,True))
    target=center('skin')
    cam=camera(target,(0,-32,0),31.9)
    studio(target,3)
    return cam,target

def tissue():
    pan=mat('Pancreas',(.94,.39,.15),1,.46,True)
    kidney=mat('Renal tissue',(.46,.088,.062),1,.34,True)
    artery=mat('Artery',(.6,.05,.025),1,.34,True)
    vein=mat('Vein',(.035,.13,.34),1,.34,True)
    bone=mat('Bone',(.64,.74,.72),.25,.5)
    skin=mat('Skin',(.14,.52,.62),.12,.42)
    load('pancreas',pan,1)
    if shot!='pancreas':
        for side in ('right','left'):load(side+'_kidney',kidney,1)
        for g in ('renal_l','renal_r','aorta'):load(g,artery,1)
        load('vena_cava',vein,1)
        for g in ('ureter_r','ureter_l'):load(g,mat('Ureter',(.74,.53,.32)),1)
    if shot in ('body','overview'):
        load('brain',mat('Brain',(.66,.29,.24),.96,.4,True))
        load('cerebral',mat('Cerebral vessels',(.76,.045,.027),1,.35,True))
        load('heart',mat('Heart',(.79,.11,.085),1,.38,True))
        load('coronary',mat('Coronary vessels',(.94,.055,.032),1,.33,True))
        load('lungs',mat('Lungs',(.74,.27,.31),.88,.43,True))
        load('liver',mat('Liver',(.52,.15,.08),.96,.43,True))
        load('stomach',mat('Stomach',(.75,.31,.22),.9,.44,True))
        load('small_intestine',mat('Small intestine',(.78,.43,.24),.9,.44,True))
        load('large_intestine',mat('Large intestine',(.49,.31,.19),.9,.46,True))
        load('bladder',mat('Urinary bladder',(.78,.5,.31),.86,.42,True))
        load('skin',skin)
        load('thorax',bone)
        load('spine',bone)
    if shot=='pancreas':
        load('duodenum',mat('Duodenum',(.44,.21,.14),.75,.42,True),1)
        load('duct',mat('Pancreatic duct',(.95,.84,.47)),1)
    target=(center('left_kidney')+center('right_kidney'))*.5
    if shot=='pancreas':target=center('pancreas')
    if shot=='body':target=center('skin')
    extent={'body':31,'overview':6.9,'kidneys':3.5,'pancreas':2.8}[shot]
    if shot=='kidneys':target.z-=.24
    if shot=='kidneys':
        for obj in list(s.objects):
            if obj.name.startswith('pancreas'):obj.hide_render=True
    cam=camera(target,(1,-12,1),extent)
    studio(target,3 if shot=='body' else 1)
    return cam,target

if shot=='asset':
    if len(args)<3:
        raise ValueError('Dynamic anatomy rendering requires a registry group and output path')
    dynamic_asset(args[1],Path(args[2]))
    sys.exit(0)
elif shot in ('heart','brain','pancreas','lungs'):
    if shot=='heart':
        cardiac=mat('Cardiac tissue',(.58,.12,.1),1,.38,True)
        heart_objects=load('heart',cardiac)
        load('coronary',mat('Coronary vasculature',(.88,.035,.025),1,.35,True))
        parts=db['heart']+db['coronary']
        lo=Vector([min(part['lo'][i] for part in parts) for i in range(3)])
        hi=Vector([max(part['hi'][i] for part in parts) for i in range(3)])
        target=(lo+hi)*.005
        extent=max((hi-lo)*.01)
        if movie:
            animate_cardiac_contraction(heart_objects)
        if library:
            cam,target=frame_organs(heart_objects,(4,-12,2) if alternate else (-1,-12,1),.9)
        else:
            cam=camera(target,(extent*.65,-extent*3.2,extent*.3),extent*2.25)
            studio(target,max(extent*.12,.45))
    elif shot=='pancreas' and still_output:
        parts=load('pancreas',mat('Pancreatic tissue',(.89,.32,.12),1,.42,True),1)
        cam,target=frame_organs(parts,(-2,-10,1) if alternate else (1.2,-10,2.6),.9 if library else .84)
    elif shot=='pancreas':
        organ_objects=append_approved_collection('Pancreas')
        target,dimensions=object_bounds(organ_objects)
        for obj in organ_objects:
            if obj.type=='MESH' and not obj.data.materials:
                obj.data.materials.append(mat('Pancreatic tissue',(.9,.37,.16),1,.44,True))
        cam=camera(target,(dimensions.x*.35,-max(dimensions.y,dimensions.z)*3.4,dimensions.z*.3),
                   max(dimensions.x,dimensions.z)*2.25)
        studio(target,max(dimensions.x,dimensions.z)*.8)
    elif shot=='lungs':
        objects=load('lungs',mat('Lungs',(.74,.27,.31),.88,.43,True))
        target=center('lungs')
        extent=max(
            max(x['hi'][i] for x in db['lungs'])-min(x['lo'][i] for x in db['lungs'])
            for i in range(3)
        )*.01
        cam=camera(target,(extent*.45,-extent*3,extent*.2),extent*2.1)
        studio(target,extent*.8)
        animate_scale(objects,target,[(1,1),(18,1.035),(36,1),(54,.975),(72,1)])
    else:
        arteries='coronary' if shot=='heart' else 'cerebral'
        ids={x['id'] for x in db[arteries]}
        db[shot]=[x for x in db[shot] if x['id'] not in ids]
        tissue_color=(.54,.13,.105) if shot=='heart' else (.72,.46,.37)
        organs=load(shot,mat(shot,tissue_color,1 if shot=='heart' else .53 if library else .72,.42,True))
        vessels=load(arteries,mat(arteries,(.92,.05,.015),1,.35,True))
        target=center(shot)
        if library:
            cam,target=frame_organs(organs+vessels,(8,-8,-4) if alternate else (1,-5,-12),.89)
        else:
            cam=camera(target,(4,-12,1) if shot=='heart' else (8,-8,-4),2.75 if shot=='heart' else 3.8)
            studio(target)
elif shot=='body' and context:
    cam,target=focused_body()
elif shot=='kidneys' and still_output:
    kidneys=[]
    for side in ('right','left'):
        kidneys.extend(load(side+'_kidney',mat('Renal tissue',(.56,.095,.07),1,.34,True),1))
    for g in ('renal_l','renal_r','aorta'):
        load(g,mat('Artery',(.58,.034,.022)),1)
    load('vena_cava',mat('Vein',(.025,.12,.32)),1)
    for g in ('ureter_r','ureter_l'):
        load(g,mat('Ureter',(.74,.53,.32)),1)
    cam,target=frame_organs(kidneys,(-3,-12,1) if alternate else (.8,-12,1),.89 if library else .82)
elif shot in ('body','overview','kidneys'):
    cam,target=tissue()
else:
    from micro import create
    cam,target=create(shot,mesh,mat,camera,studio)
if movie:
    s.frame_start=1;s.frame_end=72
    if "short" in args:s.frame_end=36
    if shot in ('kidneys','pancreas','overview'):
        for frame,angle in ((1,-.18),(72,.18)):
            cam.location=target+Vector((sin(angle)*12,-cos(angle)*12,1))
            look(cam,target)
            cam.keyframe_insert(data_path='location',frame=frame)
            cam.keyframe_insert(data_path='rotation_euler',frame=frame)
    elif shot in ('heart','brain'):
        offset=cam.location-target
        for frame,angle in ((1,-.1),(72,.1)):
            cam.location=target+Vector((cos(angle)*offset.x-sin(angle)*offset.y,
                                        sin(angle)*offset.x+cos(angle)*offset.y,offset.z))
            look(cam,target)
            cam.keyframe_insert(data_path='location',frame=frame)
            cam.keyframe_insert(data_path='rotation_euler',frame=frame)
    elif shot=='lungs':
        offset=cam.location-target
        for frame,angle in ((1,-.06),(72,.06)):
            cam.location=target+Vector((cos(angle)*offset.x-sin(angle)*offset.y,
                                        sin(angle)*offset.x+cos(angle)*offset.y,offset.z))
            look(cam,target)
            cam.keyframe_insert(data_path='location',frame=frame)
            cam.keyframe_insert(data_path='rotation_euler',frame=frame)
    s.render.filepath=str(ROOT/'frames'/shot/'f')
    bpy.ops.render.render(animation=True)
else:
    s.render.filepath=str(still_output or ROOT/'preview'/(shot+'.png'))
    bpy.ops.render.render(write_still=True)
    if not preview and not still_output:bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'preview'/(shot+'.blend')))
print('RENDER',shot,round(time.monotonic()-start,2),'s',flush=True)
