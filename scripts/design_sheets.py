# Public edition: standalone receipts, portable fonts and read-only Blender imports.
"""Printable concept drawings from the same coordinates used for the scene."""
import csv
import math
import os
import random
import textwrap
from pathlib import Path
from PIL import Image, ImageColor, ImageDraw, ImageFont
from scene_forms import axis, components, crossings, footprint, intervals

INK='#202522'
MUTED='#515952'
PAPER='#fbfaf7'
W,H=1660,1060
ROLE={'main':('主铺地',203,11),'secondary':('次铺地',229,17),'activity':('活动面',242,22),'planting':('种植',195,9),'context':('背景',246,26),'water':('水面',210,13)}
NAMES={'perennial':'宿根草丛','tree':'乔木','shrub':'灌木','bench':'座凳','lamp':'灯具','building':'建筑','step':'台阶','screen':'屏障','door':'门位','bollard':'路桩'}


def font(size):
    candidates=[os.environ.get('LANDSCAPE_FONT'), 'msyh.ttc', 'NotoSansCJK-Regular.ttc', 'PingFang.ttc', 'DejaVuSans.ttf']
    for p in filter(None,candidates):
        try:return ImageFont.truetype(p,size)
        except OSError:continue
    return ImageFont.load_default(size=size)


def txt(d,xy,s,n=22,color=INK):
    d.text(xy,str(s),font=font(n),fill=color,stroke_width=0)


def wrap(d,s,maxw,size=19):
    lines=[];line=''
    for ch in str(s):
        if line and d.textlength(line+ch,font=font(size))>maxw:
            lines.append(line);line=''
        line+=ch
    return lines+[line]


def sheet(site,title,sub,height=H):
    im=Image.new('RGB',(W,height),PAPER);d=ImageDraw.Draw(im)
    txt(d,(55,30),site['title'],22);txt(d,(53,68),title,44)
    txt(d,(55,135),sub,19,MUTED);d.line((55,180,W-55,180),fill=INK,width=2)
    return im,d


def fit(points,rect):
    xs,ys=zip(*points);dx=max(max(xs)-min(xs),.001);dy=max(max(ys)-min(ys),.001)
    x0,y0,x1,y1=rect;s=min((x1-x0)/dx,(y1-y0)/dy)
    return lambda p:((x0+x1)/2+(p[0]-(min(xs)+max(xs))/2)*s,(y0+y1)/2-(p[1]-(min(ys)+max(ys))/2)*s),s


def plan_center(poly,holes):
    # Choose an interior grid point with the greatest distance to the polygon boundary.
    def inside(x,y,r):
        return sum((a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0] for a,b in zip(r,r[1:]+r[:1]))%2
    def dist(x,y,a,b):
        vx,vy=b[0]-a[0],b[1]-a[1]
        t=max(0,min(1,((x-a[0])*vx+(y-a[1])*vy)/(vx*vx+vy*vy or 1)))
        return math.hypot(x-a[0]-t*vx,y-a[1]-t*vy)
    xs,ys=zip(*poly);edges=[(a,b) for r in [poly,*holes] for a,b in zip(r,r[1:]+r[:1])]
    best=(-1,poly[0])
    for i in range(21):
        for j in range(21):
            x=min(xs)+(max(xs)-min(xs))*(i+.5)/21;y=min(ys)+(max(ys)-min(ys))*(j+.5)/21
            if inside(x,y,poly) and not any(inside(x,y,r) for r in holes):
                best=max(best,(min(dist(x,y,a,b) for a,b in edges),(x,y)))
    return best[1]


def label(d,pos,s,occupied):
    w=int(d.textlength(s,font=font(17)))+14;h=27
    x,y=pos
    offsets=[(7,-15),(-w-7,-15),(9,13),(-w-8,14),(15,-44),(-w-15,46)]
    offsets += [(r*math.cos(i*math.pi/6),r*math.sin(i*math.pi/6)) for r in (62,92,124,160,201,250,300) for i in range(12)]
    for dx,dy in offsets:
        a=max(56,min(1165-w,x+dx));b=max(203,min(950,y+dy))
        box=(a,b,a+w,b+h)
        if not any(a<r[2]+3 and a+w>r[0]-3 and b<r[3]+2 and b+h>r[1]-2 for r in occupied):
            break
    occupied.append(box);d.line((x,y,a+w/2,b+h/2),fill=MUTED,width=1)
    d.rounded_rectangle(box,4,fill=PAPER,outline='#92988f');txt(d,(a+6,b+1),s,17)


def legend(d,entries):
    y=216;txt(d,(1215,y),'图面索引',27);y+=50
    cols=2 if len(entries)>25 else 1
    count=math.ceil(len(entries)/cols) or 1
    step=min(36,685/count)
    for idx,(code,name) in enumerate(entries):
        col,row=divmod(idx,count)
        x=1217+190*col;yy=y+step*row
        size=15 if cols==2 else 17
        txt(d,(x,yy),code,size)
        txt(d,(x+(72 if cols==2 else 112),yy),str(name)[:(8 if cols==2 else 19)],size,MUTED)



def plan(s,out,detail=False):
    if detail:
        ids=set(s['detail_ids'])
        s=dict(s,zones=[z for z in s['zones'] if z['id'] in ids],objects=[o for o in s['objects'] if o['id'] in ids])
    im,d=sheet(s,'节点放大平面' if detail else '铺地分区与景观占位','局部构件按原坐标放大，与总平使用同一编号。' if detail else '平面线稿   /   黑白填充表示功能分区，轮廓按占地绘制')
    pts=[p for z in s['zones'] for p in z['polygon']]+[p for o in s['objects'] for p in footprint(o)]
    tr,scale=fit(pts,(85,226,1140,927));labels=[];entries=[]
    for z in sorted(s['zones'],key=lambda z:z['z']):
        role,v,space=ROLE[z['role']];r=z['polygon'];holes=z.get('holes',[])
        mask=Image.new('1',im.size);md=ImageDraw.Draw(mask)
        md.polygon([tr(p) for p in r],fill=1)
        for hole in holes:md.polygon([tr(p) for p in hole],fill=0)
        tile=Image.new('RGB',im.size,(v,v,v));td=ImageDraw.Draw(tile)
        for k in range(-H,W+H,space*2):
            if z['role']=='water':td.line((55,k,1170,k),fill='#aab0b0',width=1)
            else:td.line((k,0,k-H,H),fill=(v-18,)*3,width=1)
        im.paste(tile,mask=mask)
        for ring in [r,*holes]: d.line([tr(p) for p in ring+[ring[0]]],fill=INK,width=2)
        labels.append((tr(z.get('label_xy') or plan_center(r,holes)),z['id']));entries.append((z['id'],role))
    for o in sorted(s['objects'],key=lambda o:o.get('z',0)+o['size'][2]):
        pts=[tr(p) for p in footprint(o)]
        if o['kind'] in ('tree','shrub','lamp','bollard'):
            horiz=[q[0] for q in pts];vert=[q[1] for q in pts]
            if o['kind'] in ('tree','shrub'):
                ang=math.radians(o.get('rotation',0));cx,cy=o['xy'];l,w,_=o['size']
                ring=[]
                for i in range(40):
                    a=i*math.tau/40;k=.96+.04*math.cos(7*a)
                    x,y=l*.5*k*math.cos(a),w*.5*k*math.sin(a)
                    ring.append(tr((cx+x*math.cos(ang)-y*math.sin(ang),cy+x*math.sin(ang)+y*math.cos(ang))))
                d.polygon(ring,fill='#dddeda',outline=INK,width=2)
            else:d.ellipse((min(horiz),min(vert),max(horiz),max(vert)),fill='#ededeb',outline=INK,width=2)
            x,y=tr(o['xy']);d.ellipse((x-3,y-3,x+3,y+3),fill=INK)
        else:d.polygon(pts,fill='#efefec',outline=INK,width=2)
        labels.append((tr(o['xy']),o['id']));entries.append((o['id'],NAMES[o['kind']]))
    if not detail:
        for trace in s.get('paths',[]):
            pts=[tr(p) for p in trace['points']]
            for a,b in zip(pts,pts[1:]):
                dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
                if not length:continue
                n=max(1,math.ceil(length/11))
                for j in range(0,n,2):
                    d.line((a[0]+dx*j/n,a[1]+dy*j/n,a[0]+dx*min(1,(j+1)/n),a[1]+dy*min(1,(j+1)/n)),fill='#333937',width=3)
                if length>=15:
                    ux,uy=dx/length,dy/length
                    d.polygon([b,(b[0]-10*ux+4*uy,b[1]-10*uy-4*ux),(b[0]-10*ux-4*uy,b[1]-10*uy+4*ux)],fill='#333937')
            labels.append((pts[0],trace['id']));entries.append((trace['id'],trace['name']))
    for key,letter in [('elevation','E'),('section','A')]:
        if detail or not s.get(key):continue
        a,b=map(tr,s[key]);n=max(1,int(math.dist(a,b)/18))
        for i in range(0,n,2):
            d.line([(a[0]+(b[0]-a[0])*j/n,a[1]+(b[1]-a[1])*j/n) for j in (i,min(i+1,n))],fill='#434945',width=2)
        for j,p in enumerate((a,b)):txt(d,(p[0]-12,p[1]-26),letter+('′' if j else ''),19)
    used=[]
    for pos,code in labels:label(d,pos,code,used)
    legend(d,entries)
    length=10**math.floor(math.log10(160/scale));length*=max(1,int(160/(length*scale)))
    d.line((80,985,80+length*scale,985),fill=INK,width=4);txt(d,(80,992),f'{length:g} {s["unit"]}',16)
    txt(d,(1020,972),'↑  +Y',20)
    im.save(out/('01-plan-detail.png' if detail else '01-plan.png'))


def hull(points):
    pts=sorted(set(points))
    if len(pts)<3:return pts
    def half(seq):
        result=[]
        for p in seq:
            while len(result)>=2:
                a,b=result[-2:]
                if (b[0]-a[0])*(p[1]-a[1])>(b[1]-a[1])*(p[0]-a[0]):break
                result.pop()
            result.append(p)
        return result
    return half(pts)[:-1]+half(reversed(pts))[:-1]


def vertical(s,out,is_cut=False,mesh_data=None):
    key='section' if is_cut else 'elevation'
    proj,length=axis(s[key]);primitives=[];labels={};entries=[]
    for z in s['zones']:
        r=z['polygon'];zv=z['z']
        if is_cut:
            cuts=[p[0] for ring in [r,*z.get('holes',[])] for p in crossings(ring,proj)]
            spans=intervals(cuts)
        else:
            along=[proj(p)[0] for p in r];spans=[(min(along),max(along))]
        for lo,hi in spans:
            lo,hi=max(lo,0),min(hi,length)
            if hi<=lo:continue
            base=z.get('base_z')
            if base is not None and base<zv:
                primitives.append((1e9,[(lo,base),(hi,base),(hi,zv),(lo,zv)],'#c9ccc5'))
            else:primitives.append((1e9,[(lo,zv),(hi,zv)],'#636960'))
            if z['id'] not in labels:labels[z['id']]=((lo+hi)/2,zv)
    for o in s['objects']:
        if not is_cut and s.get('elevation_ids') and o['id'] not in s['elevation_ids']:continue
        allpoints=[]
        if mesh_data and is_cut:
            segs=mesh_data['sections'][o['id']]
            points=[p for pair in segs for p in pair]
            if points:labels[o['id']]=((min(p[0] for p in points)+max(p[0] for p in points))/2,max(p[1] for p in points))
            continue
        for mat,verts,faces in components(o):
            local=[proj(v) for v in verts]
            if is_cut:
                points=[p for f in faces for p in crossings([verts[i] for i in f],proj)]
            else:points=[(q[0],q[2]) for q in local]
            if not points or max(p[0] for p in points)<0 or min(p[0] for p in points)>length:continue
            poly=hull(points)
            # Clip the projection to the declared station interval.
            for boundary,sign in [(0,1),(length,-1)]:
                clipped=[]
                for a,b in zip(poly,poly[1:]+poly[:1]):
                    if (a[0]-boundary)*sign>=0:clipped.append(a)
                    if (a[0]-boundary)*(b[0]-boundary)<0:
                        t=(boundary-a[0])/(b[0]-a[0]);clipped.append((boundary,a[1]+t*(b[1]-a[1])))
                poly=clipped
            if len(poly)<2:continue
            allpoints.extend(poly)
            if not mesh_data:primitives.append((sum(v[1] for v in local)/len(local),poly,'#c2c5bd' if is_cut else '#eeeeea'))
        if allpoints:
            top=max(p[1] for p in allpoints)
            labels[o['id']]=((max(x for x,_ in allpoints)+min(x for x,_ in allpoints))/2,top)
    title='场地剖面  A—A′' if is_cut else '关键立面  E—E′'
    sub='沿总平切线取相交体，地面按实际分区截段。树冠与设施为设计包络。' if is_cut else '沿 E—E′ 向左侧正投影。设施按线稿占位体绘制，确切款式见选型板与最终场景。'
    if mesh_data:
        sub=('A—A′ 仅绘切线与三维几何的真实交线。' if is_cut else 'E—E′ 正投影，按深度消隐，门洞与檐口按模型描绘。')+'已知原型使用三维模型，其余设施按占位表达。'
    im,d=sheet(s,title,sub)
    pset=[p for _,poly,_ in primitives for p in poly]+[(0,0),(length,0)]
    if mesh_data:
        if is_cut:pset.extend(p for segs in mesh_data['sections'].values() for pair in segs for p in pair)
        else:pset.extend([(0,mesh_data['lo']),(length,mesh_data['hi'])])
    tr,scale=fit(pset,(85,276,1140,855))
    for _,poly,fill in sorted(primitives,key=lambda q:-q[0]):
        pts=[tr(p) for p in poly]
        if len(pts)>2:d.polygon(pts,fill=fill,outline=INK,width=2)
        else:d.line(pts,fill=INK,width=3)
    if mesh_data and is_cut:
        for segs in mesh_data['sections'].values():
            for a,b in segs:d.line((tr(a),tr(b)),fill=INK,width=2)
    if mesh_data and not is_cut:
        x,y=tr((0,mesh_data['hi']));xx,yy=tr((length,mesh_data['lo']))
        raster=mesh_data['raster'].resize((max(1,round(xx-x)),max(1,round(yy-y))),Image.Resampling.LANCZOS)
        mask=raster.point(lambda v:255 if v<253 else 0)
        im.paste(raster.convert('RGB'),(round(x),round(y)),mask)
    used=[]
    for code,p in labels.items():label(d,tr(p),code,used)
    for o in s['objects']:
        if o['id'] in labels:entries.append((o['id'],f'{NAMES[o["kind"]]}  H {o["size"][2]:g}'))
    legend(d,entries)
    origin_y=tr((0,0))[1]
    d.line((65,origin_y,80,origin_y),fill=INK,width=2);txt(d,(58,origin_y+5),'±0',15)
    txt(d,(65,962),f'基线长 {length:.3g} {s["unit"]}   ·   水平与竖向同比例   ·   高度基于场地输入',18)
    im.save(out/('01-section.png' if is_cut else '01-elevation.png'))


def texture(f,path):
    n=512;c=ImageColor.getrgb(f['color']);pat=f['pattern']
    key=f['name']+f['pattern'];rng=random.Random(key)
    im=Image.new('RGB',(n,n));pixels=im.load()
    for y in range(n):
        row=y//128
        for x in range(n):
            xx=(x+(64 if row%2 and pat=='running' else 0))%n
            v=rng.gauss(0,5 if pat in ('grass','gravel') else 2.4)
            if pat in ('running','grid'):
                v+=((row*7+xx//128*3)%9)-4
                if xx%128<3 or y%128<3:v-=41
            elif pat=='water':v+=3*math.sin(y*.055+x*.008)
            pixels[x,y]=tuple(max(0,min(255,round(b+v))) for b in c)
    if pat=='herringbone':
        # One repeat spans eight brick-width cells by four. Adjacent cells
        # belonging to one stretcher share both colour and an open joint.
        px=im.load()
        for y in range(n):
            j=(n-1-y)//128;fy=(n-1-y)%128
            for x in range(n):
                i=x//64;fx=x%64;phase=(i+j)%4
                ai=(i-(phase==1))%8;aj=(j-(phase==3))%4
                shade=((ai*13+aj*19)%29)-14
                gap=(fx<3 and phase!=1) or (fy<6 and phase!=3)
                grain=rng.gauss(0,2.9)
                px[x,y]=tuple(max(0,min(255,round((b*.52+69 if gap else b+shade)+grain))) for b in c)
    if pat in ('grass','gravel'):
        d=ImageDraw.Draw(im)
        for _ in range(12000):
            x,y=rng.randrange(n),rng.randrange(n);off=rng.randint(-24,18)
            col=tuple(max(0,min(255,a+off)) for a in c)
            if pat=='grass':d.line((x,y,x+rng.randint(-2,2),y-4),fill=col)
            else:d.ellipse((x,y,x+3,y+2),fill=col)
    im.save(path)


def selection(s,out,base):
    tex=out/'textures';tex.mkdir(exist_ok=True)
    for key,f in s['finishes'].items():
        target=tex/(key+'.png')
        if f.get('texture'):
            with Image.open(base/f['texture']) as image:image.convert('RGB').save(target)
        else:texture(f,target)
    rows=[]
    for z in s['zones']:
        f=s['finishes'][z['finish']]
        rows.append((z['id'],z['finish'],f['name'],f['source'],f['reason'],f['finish'],str(f.get('module',[])),str(f.get('angle',0)),f['edge']+((' · 侧面 '+z['side_finish']) if z.get('side_finish') else '')))
    for o in s['objects']:
        a=s['selections'][o['selection']]
        rows.append((o['id'],o['selection'],a['name'],a['source'],a['reason'],a['material'],str(o['size']),str(o.get('rotation',0)),str(o.get('z',0))))
    with (out/'02-schedule.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(('图面编号','选型编号','名称','来源与状态','选择依据','表面或材质','模数或包络','旋转角','收边或基底标高'));w.writerows(rows)
    cards=[]
    for k,f in s['finishes'].items():
        zoneids=' / '.join(z['id'] for z in s['zones'] if z['finish']==k or z.get('side_finish')==k)
        img=Image.open(tex/(k+'.png')).convert('RGB').resize((512,512));ml,mw=f['module']
        # A square sampling window shows the physical aspect ratio of the units.
        side=min(max(ml,mw)*3.7,min(ml,mw)*20)
        span=(side/(4*ml)*512,side/(4*mw)*512)
        sw=Image.new('RGB',(int(span[0])+2,int(span[1])+2))
        for y in range(0,sw.height,512):
            for x in range(0,sw.width,512):sw.paste(img,(x,y))
        sw=sw.resize((256,256)).rotate(f.get('angle',0),resample=Image.Resampling.BICUBIC).crop((38,38,218,218))
        cards.append((k,zoneids,f['name'],[f['finish'],f'{ml:g} × {mw:g} {s["unit"]} · {f.get("angle",0):g}°',f['edge'],f['reason']],sw))
    for k,a in s['selections'].items():
        group=[o for o in s['objects'] if o['selection']==k]
        if not group:continue
        sizes={}
        for obj in group:sizes.setdefault(tuple(obj['size']),[]).append(obj)
        for members in sizes.values():
            o=members[0];sw=Image.new('RGB',(180,180),'#f1f0ea');sd=ImageDraw.Draw(sw)
            polys=[]
            for m,v,fs in components(dict(o,variant=a.get('variant',o.get('variant','slatted')))):
                ps=[((x-y)*.72,z+(x+y)*.31) for x,y,z in v]
                polys.append((sum(x+y for x,y,z in v)/len(v),hull(ps),a['color'] if m in ('main','foliage') else '#716b59'))
            tr,_=fit([p for _,ps,_ in polys for p in ps],(12,12,168,168))
            for _,poly,col in sorted(polys,reverse=True):
                if len(poly)>2:sd.polygon([tr(p) for p in poly],fill=col,outline=INK)
            if a.get('preview'):
                from PIL import ImageOps
                with Image.open(base/a['preview']) as preview:
                    pic=preview.convert('RGBA')
                    bg=Image.new('RGBA',pic.size,'#f1f0ea');bg.alpha_composite(pic)
                    sw=ImageOps.pad(bg.convert('RGB'),(180,180),color='#f1f0ea')
            cards.append((k,' / '.join(o['id'] for o in members),a['name'],[a['material'],' × '.join(f'{v:g}' for v in o['size'])+' '+s['unit'],a['reason']],sw))
    for start in range(0,len(cards),6):
        im,d=sheet(s,'材质与景观元素选型',f'编号对应平面与场景   /   色样与场景使用同一纹理来源   /   第 {start//6+1} 页')
        for j,(k,ids,name,details,sw) in enumerate(cards[start:start+6]):
            x=54+(j%2)*790;y=218+(j//2)*272
            im.paste(sw,(x,y));txt(d,(x+205,y),k+'  ·  '+name[:21],24)
            yy=y+45
            for line in [ids,*details]:
                for ln in wrap(d,line,526,17)[:2]:
                    txt(d,(x+206,yy),ln,17,MUTED);yy+=23
            d.line((x,y+242,x+745,y+242),fill='#c8cbc2')
        im.save(out/f'02-board-{start//6+1:02}.png')
    if s.get('paving_plan'):
        from paving_sheet import paving_sheet
        paving_sheet(s,out)
