# Public edition: standalone receipts, portable fonts and read-only Blender imports.
"""Orthographic hidden-line pass and triangle/plane intersections for known site geometry."""
import bpy
import json
import math
import numpy as np
import sys
sys.dont_write_bytecode = True
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scene_forms import axis,components,crossings

src,out=map(Path,sys.argv[sys.argv.index('--')+1:]);s=json.loads(src.read_text(encoding='utf-8-sig'))
bpy.ops.wm.read_factory_settings(use_empty=True)
elev,L=axis(s['elevation']);cut,CL=axis(s['section']) if s.get('section') else (None,0)
vertices=[];faces=[];owners=[];sections={};cache={}
for index,o in enumerate(s['objects']):
    key=o['id']
    if o.get('line_asset'):
        path=(src.parent/o['line_asset']).resolve()
        if path not in cache:
            before=set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=str(path))
            added=set(bpy.data.objects)-before
            world=[];tris=[]
            for ob in added:
                if ob.type!='MESH':continue
                mat=ob.matrix_world
                offset=len(world);world.extend(tuple(mat@v.co) for v in ob.data.vertices)
                ob.data.calc_loop_triangles()
                tris.extend([offset+i for i in t.vertices] for t in ob.data.loop_triangles)
            if not world:raise ValueError('Empty line asset '+str(path))
            # Match design_render's union of per-object world bound boxes.
            corners=[ob.matrix_world@Vector(p) for ob in added if ob.type=='MESH' for p in ob.bound_box]
            lo=np.min(corners,axis=0);hi=np.max(corners,axis=0)
            center=(lo+hi)/2;center[2]=lo[2]
            cache[path]=((np.asarray(world)-center)/np.maximum(hi-lo,1e-7),tris)
        local,tris=cache[path];a=math.radians(o.get('rotation',0));co,si=math.cos(a),math.sin(a)
        rot=np.array([[co,-si,0],[si,co,0],[0,0,1]])
        vs=(local*np.array(o['size']))@rot.T+np.array([*o['xy'],o.get('z',0)])
        parts=[('',vs.tolist(),tris)]
    else:parts=components(o)
    sections[key]=[]
    for _,vs,fs in parts:
        if cut:
            for f in fs:
                hits=crossings([vs[j] for j in f],cut)
                for a,b in zip(hits[::2],hits[1::2]):
                    if max(a[0],b[0])<0 or min(a[0],b[0])>CL:continue
                    sections[key].append([a,b])
        if s.get('elevation_ids') and key not in s['elevation_ids']:continue
        off=len(vertices);vertices.extend(elev(v) for v in vs)
        faces.extend([off+j for j in f] for f in fs);owners.extend([index]*len(fs))
if not vertices:raise ValueError('No elevation geometry in the selected scope')
tree=BVHTree.FromPolygons(vertices,faces,all_triangles=False)
lo=min(min(p[2] for p in vertices),min(z.get('base_z',z['z']) for z in s['zones']),0)
hi=max(max(p[2] for p in vertices),max(z['z'] for z in s['zones']),lo+1e-4)
start=min(p[1] for p in vertices)-1
width=1150;height=max(2,min(1150,round(width*(hi-lo)/L)))
depth=np.full((height,width),np.inf,np.float32);ids=np.full((height,width),-1,np.int32);norm=np.zeros((height,width,3),np.float32)
for j in range(height):
    z=hi-(j+.5)*(hi-lo)/height
    for i in range(width):
        loc,no,face,d=tree.ray_cast(((i+.5)*L/width,start,z),(0,1,0))
        if face is not None:
            depth[j,i]=d;ids[j,i]=owners[face];norm[j,i]=no
valid=ids>=0;pix=np.where(valid,242,255).astype('uint8')
for off in ((0,1),(1,0)):
    ax=0 if off[0] else 1
    nb=np.roll(ids,1,axis=ax);nd=np.roll(depth,1,axis=ax);nn=np.roll(norm,1,axis=ax)
    with np.errstate(invalid='ignore'):
        crease=(np.abs(np.sum(norm*nn,axis=2))<.77)|(np.abs(depth-nd)>L*.007)
    line=(ids!=nb)|((nb>=0)&crease)
    pix[valid&line]=42
for j in (0,-1):pix[j,:][valid[j,:]]=42
for i in (0,-1):pix[:,i][valid[:,i]]=42
with (out/'elevation.pgm').open('wb') as f:
    f.write(f'P5\n{width} {height}\n255\n'.encode());f.write(pix.tobytes())
(out/'cuts.json').write_text(json.dumps({'lo':float(lo),'hi':float(hi),'length':L,'sections':sections,'line_assets':[o['id'] for o in s['objects'] if o.get('line_asset')]},separators=(',',':')),encoding='utf8')
