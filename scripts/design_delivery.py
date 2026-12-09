# Public edition: standalone receipts, portable fonts and read-only Blender imports.
"""Produce drawings, schedules and two realized views in successively richer stages."""
import argparse
import io
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from PIL import Image, ImageChops
from design_sheets import NAMES, ROLE, plan, selection, vertical
from scene_forms import footprint,axis


def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()


def write_json(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')


def vector(v,n):
    return isinstance(v,(tuple,list)) and len(v)==n and all(isinstance(x,(float,int)) and math.isfinite(x) for x in v)


def require(test,msg):
    if not test:raise ValueError(msg)


def validate(s,level,base):
    for k in ('site','title','unit','zones','objects','elevation'):
        require(k in s and (s[k] or k=='objects'),f'Missing {k}')
    ids=set()
    for item in s['zones']+s['objects']:
        k=item.get('id','');require(re.fullmatch(r'[a-zA-Z0-9_-]+',k) and k not in ids,'Invalid or duplicate ID '+k);ids.add(k)
        require(vector([item.get('z',0)],1),f'{k}: invalid z')
    for z in s['zones']:
        require(z['role'] in ROLE,f'{z["id"]}: unknown zone role')
        z.setdefault('z',0)
        if z.get('base_z') is not None:require(vector([z['base_z']],1) and z['base_z']<=z['z'],'Invalid base_z '+z['id'])
        for poly in [z['polygon'],*z.get('holes',[])]:
            require(len(poly)>=3 and all(vector(v,2) for v in poly),f'{z["id"]}: invalid polygon')
            area=sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1]))
            require(abs(area)>1e-11,f'{z["id"]}: degenerate ring')
    for o in s['objects']:
        require(o['kind'] in NAMES and vector(o['xy'],2) and vector(o['size'],3) and min(o['size'])>0,f'{o["id"]}: invalid kind or envelope')
    path_ids=set()
    for trace in s.get('paths',[]):
        k=trace.get('id','')
        require(k and k not in ids|path_ids and trace.get('name') and len(trace.get('points',[]))>=2 and all(vector(p,2) for p in trace['points']), 'Invalid trace '+k)
        path_ids.add(k)
    for k in ('elevation','section'):
        if k=='section' and not s.get(k):
            require(not any(o['kind']=='step' for o in s['objects']) and len({z['z'] for z in s['zones']})<=1 and not any(z['role']=='water' for z in s['zones']), 'A stepped, multi-level or waterfront site needs a section line')
            continue
        v=s[k];require(len(v)==2 and all(vector(p,2) for p in v) and math.dist(*v)>1e-7,'Invalid '+k)
    for key in ('elevation_ids','detail_ids'):
        require(set(s.get(key,[]))<=ids,'Unknown geometry ID in '+key)
    if level<2:return
    sources={}
    for group,ref,rows,keys in [('finishes','finish',s['zones'],('name','color','pattern','module','edge','finish','reason','source')),('selections','selection',s['objects'],('name','color','material','reason','source'))]:
        table=s.get(group,{})
        for entry in rows:
            k=entry.get(ref)
            require(k in table,f'{entry["id"]}: unresolved {ref}: {k}')
        for k,a in table.items():
            require(re.fullmatch(r'[A-Za-z0-9_-]+',k) and all(a.get(f) for f in keys),'Missing fields or invalid ID: '+k)
            require(re.fullmatch(r'#[a-fA-F0-9]{6}',a['color']),'Invalid swatch: '+k)
            if group=='finishes':
                require(a['pattern'] in ('running','grid','grass','gravel','water','plain','herringbone') and vector(a['module'],2) and min(a['module'])>0,'Invalid material module '+k)
            if group=='finishes' and 'origin' in a:require(vector(a['origin'],2),'Invalid paving origin '+k)
            if group=='finishes' and a['pattern']=='herringbone':
                require(math.isclose(a['module'][0],2*a['module'][1],rel_tol=1e-5),'Herringbone generator needs a 2:1 unit: '+k)
            for field in ('texture','preview'):
                if a.get(field):
                    img=(base/a[field]).resolve()
                    require(img.is_file(),'Missing '+field+' for '+k)
                    with Image.open(img) as check:check.verify()
                    sources[k+'/'+field]=digest(img)
            if 'roughness' in a:require(0<=a['roughness']<=1,'Invalid roughness '+k)
            if 'variant' in a:require(a['variant'] in ('slab','slatted','backed'),'Unknown bench variant '+k)
            if a.get('asset'):
                require(a.get('preview'),'Provide the selected GLB preview for the element board: '+k)
                f=(base/a['asset']).resolve()
                require(f.is_file() and f.suffix.lower()=='.glb','Selected asset must be an available self-contained GLB: '+k);sources[k]=digest(f)
    for z in s['zones']:
        if z.get('side_finish'):require(z['side_finish'] in s['finishes'],'Unknown side finish '+z['id'])
    if s.get('paving_plan'):
        cfg=s['paving_plan'];views=[cfg]+cfg.get('details',[])
        require(len(views)<=3,'Specify at most two node details per drawing')
        for v in views:
            bound=v.get('bounds')
            require(vector(bound,4) and bound[2]>bound[0] and bound[3]>bound[1],'Invalid paving view bounds')
        require(all(v.get('title') for v in views[1:]),'Name each paving detail')
    if level==3:
        for name,targets in s.get('camera_targets',{}).items():
            require(name in s.get('cameras',{}) and set(targets)<=ids,'Invalid visibility target '+name)
        require({'overview','eye'}<=s.get('cameras',{}).keys(),'Provide overview and eye cameras')
        for name in s['cameras']:
            require(re.fullmatch(r'[a-zA-Z0-9_-]+',name),'Invalid camera name')
            c=s.get('cameras',{}).get(name,{})
            require(vector(c.get('eye'),3) and vector(c.get('target'),3) and math.dist(c['eye'],c['target'])>1e-6,'Invalid camera '+name)
    return sources


def visibility(s,path):
    palette=json.loads((path/'id-colors.json').read_text())
    result={}
    for name in s['cameras']:
        with Image.open(path/f'03-{name}-ids.png') as im:
            colors=im.convert('RGB').getcolors(im.width*im.height)
        stats={}
        for key,col in palette.items():
            stats[key]=sum(count for count,p in colors if max(abs(x-y) for x,y in zip(p,col))<=2)
        require(sum(stats.values())>=100,'Empty scene or no ID field in '+name)
        result[name]=stats
    write_json(path/'03-visibility.json',result)
    return result


def publish(out,stage,key,build):
    dest=out/(stage+'-'+key[:12]);receipt='files.json'
    if dest.exists():
        known=json.loads((dest/receipt).read_text(encoding='utf8'))
        require(known and all((dest/n).is_file() and digest(dest/n)==h for n,h in known.items()),'Published files changed in '+str(dest))
        return dest
    tmp=Path(tempfile.mkdtemp(dir=out,prefix='.stage-'))
    try:
        build(tmp)
        write_json(tmp/receipt,{p.relative_to(tmp).as_posix():digest(p) for p in tmp.rglob('*') if p.is_file()})
        try:tmp.rename(dest)
        except FileExistsError:
            if not dest.is_dir():raise
            return publish(out,stage,key,build)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return dest


def deliver_profile(spec, src, out, scene):
    """Optional design-route contract. Historical unprofiled scenes stay valid."""
    from route_profile import bind_scene, evaluate, save_report, scene_schedule
    if isinstance(spec, (str, Path)):
        input_path = (src.parent / spec).resolve()
        data = json.loads(input_path.read_text(encoding="utf-8-sig"))
    else:
        data = spec
    if not isinstance(data, dict):
        raise ValueError("route_profile must be an object or a JSON path")
    if data.get("site") and data["site"] != scene["site"]:
        raise ValueError("Route profile belongs to a different site")
    data = bind_scene(data, scene)
    report = evaluate(data)
    report["scene_schedule"] = scene_schedule(scene, data)
    implementation = digest(Path(__file__).with_name("route_profile.py"))
    folder = publish(out, "01-route", fingerprint([report, implementation]),
                     lambda tmp: save_report(tmp, report))
    findings = [f'{r["id"]} / {issue["kind"]}: {json.dumps(issue, ensure_ascii=False)}'
                for r in report["routes"] for issue in r["issues"]]
    findings += [f'{v["path_id"]} / {v["id"]}: {v["status"]}'
                 for v in report["views"] if v["status"] != "clear_in_supplied_envelopes"]
    composition = {k: report[k] for k in ("required_loops", "tree_courts") if k in report}
    findings += [f'{group} / {row["id"]}: {", ".join(row["issues"])}'
                 for group, rows in composition.items() for row in rows if row["status"] != "supported"]
    if "space_plan" in report:
        reserve = report["space_plan"]
        composition["space_plan"] = {k:v for k,v in reserve.items() if k != "layers"}
        if reserve["status"] != "reserved":
            findings.append("space_plan / protected routes intersect exclusions or leave the site; see space-plan.geojson")
    return {**composition, "folder": folder.name, "profile_sha256": digest(folder/"profile.json"),
            "input_sha256": report["input_sha256"], "script_sha256": implementation,
            "route_status": {r["id"]: r["status"] for r in report["routes"]}, "findings": findings}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('site',type=Path);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--through',choices=('lines','selection','scene'),default='scene')
    ap.add_argument('--blender',default=os.environ.get('BLENDER_BIN') or shutil.which('blender'))
    ap.add_argument('--route-profile',type=Path,help='Route geometry JSON, relative to the scene or absolute')
    a=ap.parse_args();src=a.site.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    deliver(a, src, out)


def deliver(a,src,out):
    here=Path(__file__).resolve().parent;s=json.loads(src.read_text(encoding='utf-8-sig'))
    level=('lines','selection','scene').index(a.through)+1;asset_sums=validate(s,level,src.parent)
    code={n:digest(here/n) for n in ('scene_forms.py','design_sheets.py','design_render.py','design_delivery.py','design_line_mesh.py','paving_sheet.py')}
    base={k:s.get(k) for k in ('site','title','unit','elevation','elevation_ids','detail_ids','paths','section')}
    base['zones']=[{k:v for k,v in z.items() if k not in ('finish','side_finish','source','reason')} for z in s['zones']]
    base['objects']=[{k:v for k,v in o.items() if k not in ('selection','source','reason')} for o in s['objects']]
    known={}
    for o in s['objects']:
        if o.get('line_asset'):
            path=(src.parent/o['line_asset']).resolve()
            require(path.is_file() and path.suffix.lower()=='.glb','Unknown line GLB '+o['id'])
            known[o['id']]=digest(path)
    geom=fingerprint([base,known]);key=fingerprint([geom,code])
    def draw_lines(tmp):
        mesh_data=None
        if known:
            require(a.blender,'Known line assets need --blender for accurate elevation and section')
            with tempfile.TemporaryDirectory(dir=tmp) as folder:
                mesh_dir=Path(folder)
                res=subprocess.run([a.blender,'--background','--factory-startup','--python-exit-code','1','--python',str(here/'design_line_mesh.py'),'--',str(src),str(mesh_dir)],capture_output=True,encoding='utf8',errors='replace')
                require(res.returncode==0,'Line mesh extraction failed: '+(res.stdout+res.stderr)[-2400:])
                mesh_data=json.loads((mesh_dir/'cuts.json').read_text(encoding='utf8'))
                with Image.open(io.BytesIO((mesh_dir/'elevation.pgm').read_bytes())) as raster:mesh_data['raster']=raster.copy()
        plan(s,tmp);vertical(s,tmp,mesh_data=mesh_data)
        if s.get('detail_ids'):plan(s,tmp,True)
        if s.get('section'):vertical(s,tmp,True,mesh_data)
    lines=publish(out,'01-lines',key,draw_lines)
    summary={'site':s['site'],'geometric_sha256':geom,'input_sha256':digest(src),'through':a.through,'lines':lines.name,'code_sha256':code,'line_asset_sha256':known}
    profile_spec=getattr(a,'route_profile',None) or s.get('route_profile')
    if profile_spec is not None:
        summary['route_profile']=deliver_profile(profile_spec,src,out,s)
    if 'paving_context' in s:
        from paving_context import review
        summary['paving_context'] = review(s['paving_context'])
        summary['paving_context']['script_sha256'] = digest(here/'paving_context.py')
    if level>=2:
        key=fingerprint([geom,s['finishes'],s['selections'],asset_sums,s.get('paving_plan'),[(i['id'],i['finish'],i.get('side_finish')) for i in s['zones']],[(i['id'],i['selection']) for i in s['objects']],code])
        sel=publish(out,'02-selection',key,lambda tmp:selection(s,tmp,src.parent))
        summary.update(selection=sel.name,asset_digests=asset_sums)
    if level==3:
        require(a.blender,'Pass --blender with the Blender executable')
        engine=subprocess.run([a.blender,'--version'],check=True,capture_output=True,text=True).stdout.splitlines()[0]
        def render(tmp):
            cmd=[a.blender,'--background','--factory-startup','--python-exit-code','1','--python',str(here/'design_render.py'),'--',str(src),str(tmp),str(sel/'textures')]
            with (tmp/'blender.log').open('wb') as f:
                p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
            if p.returncode:
                msg=(tmp/'blender.log').read_text(encoding='utf8',errors='replace')
                raise RuntimeError('Blender failed: '+msg[-3500:])
            visibility(s,tmp)
        stage=publish(out,'03-scene',fingerprint([key,s['cameras'],engine]),render)
        summary.update(scene=stage.name,engine=engine,visibility=json.loads((stage/'03-visibility.json').read_text()))
        findings=[]
        checks=s.get('camera_targets',{})
        for camera,targets in checks.items():
            for id_ in targets:
                count=summary['visibility'][camera][id_]
                if count<16:findings.append(f'{camera} / {id_}: {count} visible ID pixels; inspect the camera or occlusion.')
        summary['review']={'status':('needs_revision' if findings else 'target_pixels_present' if any(checks.values()) else 'no_targets_declared'),'findings':findings,'threshold_pixels':16}
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',suffix='.json',dir=out,delete=False) as f:
        json.dump(summary,f,ensure_ascii=False,indent=2);last=Path(f.name)
    os.replace(last,out/'delivery.json')
    print(json.dumps({k:v for k,v in summary.items() if k in ('site','through','lines','selection','scene')},ensure_ascii=False))

    return summary


if __name__ == '__main__':
    if sys.argv[1:2] == ['paving-material']:
        from paving_material import main as material_main
        sys.exit(material_main(sys.argv[2:]))
    if sys.argv[1:2] == ['paving-clearance']:
        from paving_clearance import main as clearance_main
        sys.exit(clearance_main(sys.argv[2:]))
    main()
