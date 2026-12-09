"""Measured paving set-out drawing built from the texture and origin used in Blender."""
import math
from PIL import Image, ImageDraw
from design_sheets import sheet, txt, PAPER, INK, MUTED
from scene_forms import footprint


def panel(site, textures, bounds, size):
    x0,y0,x1,y1=bounds;w,h=size
    scale=min(w/(x1-x0),h/(y1-y0))
    left=(w-scale*(x1-x0))/2;top=(h-scale*(y1-y0))/2
    def project(p):return left+(p[0]-x0)*scale,top+(y1-p[1])*scale
    picture=Image.new('RGB',size,PAPER);d=ImageDraw.Draw(picture)
    unique_materials={}
    for z in sorted(site['zones'],key=lambda z:z.get('z',0)):
        outline=[project(p) for p in z['polygon']]
        mask=Image.new('L',size);md=ImageDraw.Draw(mask);md.polygon(outline,fill=255)
        for ring in z.get('holes',[]):md.polygon([project(p) for p in ring],fill=0)
        if not mask.getbbox():continue
        key=z['finish'];f=site['finishes'][key]
        if key not in unique_materials:
            l,b=f['module'];tw=max(2,round(4*l*scale));th=max(2,round(4*b*scale))
            a=math.radians(f.get('angle',0));co,si=math.cos(a),math.sin(a)
            ox,oy=f.get('origin',(0,0));wx0=x0-left/scale-ox;wy0=y1+top/scale-oy
            ax=co*tw/(4*l*scale);bx=-si*tw/(4*l*scale);cx=(wx0*co+wy0*si)*tw/(4*l)
            ay=si*th/(4*b*scale);by=co*th/(4*b*scale);cy=(wx0*si-wy0*co)*th/(4*b)
            xx=[ax*i+bx*j+cx for i,j in ((0,0),(w,0),(0,h),(w,h))]
            yy=[ay*i+by*j+cy for i,j in ((0,0),(w,0),(0,h),(w,h))]
            startx=math.floor(min(xx)/tw)*tw;starty=math.floor(min(yy)/th)*th
            atlas=Image.new('RGB',(math.ceil(max(xx)-startx)+2,math.ceil(max(yy)-starty)+2))
            with Image.open(textures/(key+'.png')) as src:
                tile=src.convert('RGB').resize((tw,th),Image.Resampling.LANCZOS)
            for y in range(0,atlas.height,th):
                for x in range(0,atlas.width,tw):atlas.paste(tile,(x,y))
            unique_materials[key]=atlas.transform(size,Image.Transform.AFFINE,(ax,bx,cx-startx,ay,by,cy-starty),Image.Resampling.BILINEAR)
        picture.paste(unique_materials[key],mask=mask)
    for o in site['objects']:
        if o['kind'] in ('building','screen','door','bench','bollard','lamp'):
            points=[project(v) for v in footprint(o)]
            d.line(points+[points[0]],fill='#4a5050',width=1)
        if o['kind']=='tree':
            cx,cy=project(o['xy']);rad=o['size'][0]*scale*.032
            d.ellipse((cx-rad,cy-rad,cx+rad,cy+rad),fill='#66543f')
    length=10**math.floor(math.log10(110/scale));length*=max(1,int(110/(scale*length)))
    d.rectangle((6,h-38,23+length*scale,h-1),fill=PAPER)
    d.line((12,h-30,12+length*scale,h-30),fill=INK,width=3);txt(d,(13,h-29),f'{length:g}',15)
    return picture


def paving_sheet(s,out):
    cfg=s['paving_plan'];sz=(1540,430)
    im,d=sheet(s,cfg.get('title','铺地排版与节点'),'色样、铺向与起铺坐标同场景。细轮廓表示设施占位；比例尺单位沿用场地。',height=1170)
    im.paste(panel(s,out/'textures',cfg['bounds'],sz),(58,204))
    for i,detail in enumerate(cfg.get('details',[])[:2]):
        x=58+792*i
        d.line((x,683,x+746,683),fill='#989e92',width=1)
        txt(d,(x,695),detail['title'],26)
        im.paste(panel(s,out/'textures',detail['bounds'],(742,320)),(x,748))
    txt(d,(58,1102),'按图放样前，复核场地实测尺寸、端部裁砖、接缝与收边构造。',18,MUTED)
    im.save(out/'02-paving-setout.png')
