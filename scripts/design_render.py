# Public edition: standalone receipts, portable fonts and read-only Blender imports.
"""Run inside Blender in background mode, in a new file."""
import bpy
import json
import math
import random
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from mathutils import Vector, geometry
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scene_forms import components

src,dest,texdir=map(Path,sys.argv[sys.argv.index('--')+1:][:3])
s=json.loads(src.read_text(encoding='utf-8-sig'))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
sc.render.engine='CYCLES'
sc.cycles.samples=12
sc.cycles.use_denoising=True
sc.render.resolution_x=1152;sc.render.resolution_y=800
sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGB'
sc.world=bpy.data.worlds.new('Daylight');sc.world.use_nodes=True
sky=sc.world.node_tree.nodes.get('Background');sky.inputs[0].default_value=(.75,.81,.87,1);sky.inputs[1].default_value=.65
sc.view_settings.view_transform='AgX'
sc.unit_settings.system='NONE'


def rgb(code):
    v=[int(code[i:i+2],16)/255 for i in (1,3,5)]
    return [x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in v]+[1]


def material(name,color,rough=.79):
    m=bpy.data.materials.new(name);m.diffuse_color=rgb(color);m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=rgb(color)
    p.inputs['Roughness'].default_value=rough
    return m


def mesh(name,verts,faces,mat,owner):
    data=bpy.data.meshes.new(name);data.from_pydata(verts,[],faces);data.update()
    obj=bpy.data.objects.new(name,data);sc.collection.objects.link(obj)
    obj.data.materials.append(mat);obj['layout_id']=owner
    return obj


def contains(p,ring):
    x,y=p
    return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0] for a,b in zip(ring,ring[1:]+ring[:1]))%2==1


def ground(z,index):
    ring=z['polygon'];holes=z.get('holes',[]);points=[];edges=[]
    for loop in [ring,*holes]:
        start=len(points);points.extend(Vector(p) for p in loop)
        edges.extend((start+i,start+(i+1)%len(loop)) for i in range(len(loop)))
    vv,_,ff,*_=geometry.delaunay_2d_cdt(points,edges,[],0,1e-7)
    faces=[]
    for f in ff:
        p=sum((vv[i] for i in f),Vector((0.,0.)))/len(f)
        if contains(p,ring) and not any(contains(p,h) for h in holes):faces.append(f)
    if not faces:raise ValueError('No supported surface '+z['id'])
    k=z['finish'];v=s['finishes'][k];name=z['id'];mat=surface_mats[k]
    obj=mesh(name,[(p.x,p.y,z['z']+index*epsilon) for p in vv],faces,mat,name)
    uv=obj.data.uv_layers.new(name='Design units');a=math.radians(v.get('angle',0));l,w=v['module']
    for loop in obj.data.loops:
        x,y=vv[loop.vertex_index]
        ox,oy=v.get('origin',(0.,0.));x-=ox;y-=oy
        uv.data[loop.index].uv=((x*math.cos(a)+y*math.sin(a))/(4*l),(-x*math.sin(a)+y*math.cos(a))/(4*w))

    if z.get('base_z') is not None and z['base_z']<z['z']:
        material_id=z.get('side_finish',k)
        ml,mw=s['finishes'][material_id]['module']
        for nr,loop in enumerate([ring,*holes]):
            verts=[];wall_faces=[];uvs=[]
            for a,b in zip(loop,loop[1:]+loop[:1]):
                start=len(verts);height=z['z']-z['base_z']
                verts.extend([(a[0],a[1],z['base_z']),(b[0],b[1],z['base_z']),(b[0],b[1],z['z']),(a[0],a[1],z['z'])])
                wall_faces.append(tuple(range(start,start+4)))
                length=math.dist(a,b)
                uvs.extend([(0,0),(length/(4*ml),0),(length/(4*ml),height/(4*mw)),(0,height/(4*mw))])
            wall=mesh(name+'.edge.'+str(nr),verts,wall_faces,surface_mats[material_id],name)
            luv=wall.data.uv_layers.new(name='Section units')
            for lp in wall.data.loops:luv.data[lp.index].uv=uvs[lp.vertex_index]



surface_mats={}
for k,v in s['finishes'].items():
    mat=material(k+' '+v['name'],v['color'],v.get('roughness',.29 if v['pattern']=='water' else .78))
    nodes=mat.node_tree.nodes;links=mat.node_tree.links;im=nodes.new('ShaderNodeTexImage')
    im.image=bpy.data.images.load(str(texdir/(k+'.png')));im.image.pack()
    bs=nodes.get('Principled BSDF');links.new(im.outputs['Color'],bs.inputs['Base Color'])
    surface_mats[k]=mat
span=max(max(max(p[0] for p in z['polygon'])-min(p[0] for p in z['polygon']),max(p[1] for p in z['polygon'])-min(p[1] for p in z['polygon'])) for z in s['zones'])
epsilon=max(1e-7,span*1e-6)
for i,z in enumerate(sorted(s['zones'],key=lambda z:z['z'])):ground(z,i)
fixed={m:material(m,c) for m,c in {'trunk':'#795842','metal':'#404b4c','light':'#f1e7bc'}.items()}
for o in s['objects']:
    a=s['selections'][o['selection']];key=o['id']
    if a.get('asset'):
        # Keep materials from the selected glTF and fit its evaluated world bounds.
        asset=(src.parent/a['asset']).resolve()
        before=set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(asset))
        added=set(bpy.data.objects)-before
        meshes=[ob for ob in added if ob.type=='MESH']
        if not meshes:raise ValueError(f'{key}: asset has no mesh')
        for ob in added:
            if ob.type in ('LIGHT','CAMERA'):ob.hide_render=True
        corners=[ob.matrix_world@Vector(p) for ob in meshes for p in ob.bound_box]
        lo=[min(p[i] for p in corners) for i in range(3)];hi=[max(p[i] for p in corners) for i in range(3)]
        pivot=Vector(((lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]))
        from mathutils import Matrix
        dst=Vector((*o['xy'],o.get('z',0)))
        transform=Matrix.Translation(dst)@Matrix.Rotation(math.radians(o.get('rotation',0)),4,'Z')@Matrix.Diagonal(Vector(tuple(o['size'][i]/max(hi[i]-lo[i],1e-7) for i in range(3))+(1,)))@Matrix.Translation(-pivot)
        for ob in added:
            if ob.parent not in added:ob.matrix_world=transform@ob.matrix_world
        for ob in meshes:ob['layout_id']=key;ob.name=key+' '+ob.name
    else:
        mat=material(o['selection']+' '+key,a['color'])
        tint=material(key+' leaf',a['color'])
        bs=tint.node_tree.nodes.get('Principled BSDF');c=rgb(a['color'])
        bs.inputs['Base Color'].default_value=tuple(min(1,x*1.18) for x in c[:3])+(1,)
        extra={}
        if o['kind']=='perennial':
            extra['stem']=material(key+' stems',a.get('stem_color','#67825a'))
            extra['bloom']=material(key+' florets',a.get('bloom_color','#e6d7ae'))
        for i,(m,vs,fs) in enumerate(components(dict(o,variant=a.get('variant',o.get('variant','slatted'))))):
            mesh(key+'.'+str(i),vs,fs,{'main':mat,'foliage':tint,**fixed,**extra}[m],key)

sun=bpy.data.lights.new('Afternoon','SUN');sun.energy=3.;sun.angle=math.radians(12)
ob=bpy.data.objects.new('Afternoon',sun);sc.collection.objects.link(ob);ob.rotation_euler=(.51,-.61,-.36)
cams={}
for k in s['cameras']:
    c=s['cameras'][k];data=bpy.data.cameras.new(k);cam=bpy.data.objects.new(k,data);sc.collection.objects.link(cam)
    cam.location=c['eye'];cam.rotation_euler=(Vector(c['target'])-cam.location).to_track_quat('-Z','Y').to_euler()
    data.lens=c.get('lens',38 if k=='overview' else 27);data.clip_start=max(span*.0002,.0001);data.clip_end=span*1000
    if c.get('ortho_scale'):
        data.type='ORTHO';data.ortho_scale=c['ortho_scale']
    cams[k]=cam
sc.camera=cams['overview']
sc.render.filepath='//03-overview.png'
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(dest/'03-scene.blend'))
for key,cam in cams.items():
    sc.camera=cam;sc.render.filepath=str(dest/('03-'+key+'.png'));bpy.ops.render.render(write_still=True)
# A separate, flat emission pass records which components actually reach each camera.
ids=[v['id'] for v in s['zones']+s['objects']]
rng=random.Random(821);palette={}
for code in ids:
    while True:
        col=tuple(rng.randint(24,237) for _ in range(3))
        if all(sum((a-b)**2 for a,b in zip(col,prev))>24**2 for prev in palette.values()):break
    palette[code]=col
mats={}
for code,col in palette.items():
    m=bpy.data.materials.new('mask '+code);m.use_nodes=True;m.node_tree.nodes.clear()
    e=m.node_tree.nodes.new('ShaderNodeEmission');e.inputs[0].default_value=rgb('#%02x%02x%02x'%col)
    destnode=m.node_tree.nodes.new('ShaderNodeOutputMaterial');m.node_tree.links.new(e.outputs[0],destnode.inputs[0]);mats[code]=m
for obj in sc.objects:
    if obj.type=='MESH' and obj.get('layout_id'):
        if obj.data.users>1:obj.data=obj.data.copy()
        obj.data.materials.clear();obj.data.materials.append(mats[obj['layout_id']])
        for f in obj.data.polygons:f.material_index=0
sc.view_settings.view_transform='Standard';sc.view_settings.look='None';sc.view_settings.exposure=0
sc.render.dither_intensity=0;sc.cycles.samples=1;sc.cycles.use_denoising=False;sky.inputs[1].default_value=0
for key,cam in cams.items():
    sc.camera=cam;sc.render.filepath=str(dest/('03-'+key+'-ids.png'));bpy.ops.render.render(write_still=True)
(dest/'id-colors.json').write_text(json.dumps(palette),encoding='utf8')
