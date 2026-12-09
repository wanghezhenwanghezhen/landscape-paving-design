"""Design-space meshes shared by the drawing and Blender backends."""
import math
import random


def footprint(o):
    if o.get("footprint"):
        return [tuple(p) for p in o["footprint"]]
    l, w, _ = o["size"]
    return [place(o, (x*l/2, y*w/2, 0))[:2] for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]]


def place(o, p):
    a = math.radians(o.get("rotation", 0))
    x,y,z = p
    return (o["xy"][0]+x*math.cos(a)-y*math.sin(a),
            o["xy"][1]+x*math.sin(a)+y*math.cos(a), o.get("z",0)+z)


def prism(ring, z, h):
    n=len(ring)
    vertices=[(x,y,level) for level in (z,z+h) for x,y in ring]
    faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]
    faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return vertices,faces


def round_body(x,y,z,rx,ry,h,n=10):
    ring=[(x+rx*math.cos(i*2*math.pi/n),y+ry*math.sin(i*2*math.pi/n)) for i in range(n)]
    return prism(ring,z,h)


def crown(x,y,z,rx,ry,rz,seed):
    rng=random.Random(seed)
    n=11
    verts=[(x,y,z-rz)]
    for level in range(1,6):
        lat=-math.pi/2+math.pi*level/6
        for i in range(n):
            a=(i+(level%2)*0.37)*math.tau/n
            r=math.cos(lat)*rng.uniform(.90,1.00)
            verts.append((x+rx*r*math.cos(a),y+ry*r*math.sin(a),z+rz*math.sin(lat)))
    top=len(verts);verts.append((x,y,z+rz))
    faces=[]
    for i in range(n):
        j=(i+1)%n
        faces.extend([(0,1+j,1+i),(top,1+4*n+i,1+4*n+j)])
        for k in range(4):
            p=1+k*n
            faces.extend([(p+i,p+j,p+j+n),(p+i,p+j+n,p+i+n)])
    return verts,faces


def components(o):
    l,w,h=o["size"]
    kind=o["kind"]
    pieces=[]
    def box(x,y,z,dx,dy,dz,mat):
        r=[(x+ix*dx/2,y+iy*dy/2) for ix,iy in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        pieces.append((mat,*prism(r,z,dz)))
    if o.get("footprint") and kind in ("building","screen","step","door"):
        return [("main",*prism(footprint(o),o.get("z",0),h))]
    if kind=="perennial":
        # A single plant group has leaf fans and a sparser stand of flowering
        # stems. Batch each material as one mesh for legible, compact instances.
        rng=random.Random(o["id"]);groups={}
        def add(m,points,polygons):
            vv,ff=groups.setdefault(m,([],[]));off=len(vv);vv.extend(points)
            ff.extend(tuple(off+i for i in f) for f in polygons)
        clumps=max(8,min(48,int(o.get("clumps",20))))
        for j in range(clumps):
            a=rng.uniform(0,math.tau);radius=.35*math.sqrt(rng.random())
            cx,cy=l*radius*math.cos(a),w*radius*math.sin(a)
            for blade in range(13):
                t=rng.uniform(0,math.tau);dx=.12*l*math.cos(t);dy=.12*w*math.sin(t)
                tip=h*rng.uniform(.30,.73);half=.034*min(l,w)
                nx,ny=-math.sin(t)*half,math.cos(t)*half
                v=[(cx,cy,0),(cx+.42*dx+nx,cy+.42*dy+ny,.57*tip),(cx+.45*dx,cy+.45*dy,.68*tip),(cx+.42*dx-nx,cy+.42*dy-ny,.57*tip),(cx+dx,cy+dy,tip)]
                add('main' if blade%3 else 'foliage',v,[(0,1,2),(0,2,3),(1,4,2),(2,4,3)])
            if j%2==0:
                z=h*rng.uniform(.72,.94);ww=min(l,w)*.009
                stalk=round_body(cx,cy,0,ww,ww,z,4)
                add('stem',*stalk)
                head=round_body(cx,cy,z,min(l,w)*.023,min(l,w)*.018,h*.045,5)
                add('bloom',*head)
        pieces.extend((m,v,f) for m,(v,f) in groups.items())
    elif kind in ("tree","shrub"):
        trunk=kind=="tree"
        if trunk:
            pieces.append(("trunk",*round_body(0,0,0,.037*l,.037*w,.65*h)))
        low=.30 if trunk else 0
        mid=(1+low)/2
        pieces.append(("main",*crown(0,0,mid*h,.50*l,.50*w,(1-low)*h/2,o["id"])))
        for i in range(3):
            a=math.tau*i/3
            pieces.append(("foliage",*crown(.21*l*math.cos(a),.21*w*math.sin(a),mid*h,.27*l,.27*w,(1-low)*.31*h,o["id"]+str(i))))
    elif kind=="bench":
        variant=o.get("variant","slatted")
        seating=h*(.48 if variant=="backed" else 1)
        for side in (-1,1):
            box(side*.32*l,0,0,l*(.16 if variant=="slab" else .075),w*.75,seating*.79,"main" if variant=="slab" else "metal")
        if variant=="slab":
            box(0,0,.78*seating,l,w,.22*seating,"main")
        else:
            for i in range(5):
                box(0,(i-2)*w*.20,.78*seating,l,w*.184,seating*.22,"main")
        if variant=="backed":
            for side in (-1,1):
                box(side*.32*l,.44*w,.45*h,l*.045,w*.08,.50*h,"metal")
            for level in (.74,.90):
                box(0,.44*w,level*h,l,w*.10,.10*h,"main")
    elif kind=="lamp":
        pieces.append(("metal",*round_body(0,0,0,l*.15,w*.15,.09*h)))
        pieces.append(("main",*round_body(0,0,.09*h,l*.085,w*.085,.79*h)))
        box(0,0,.88*h,l*.82,w*.82,.07*h,"light")
        box(0,0,.95*h,l,w,.05*h,"main")
    elif kind=="bollard":
        pieces.append(("main",*round_body(0,0,0,l/2,w/2,h)))
    else:
        box(0,0,0,l,w,h,"main")
    return [(m,[place(o,p) for p in v],f) for m,v,f in pieces]


def intervals(values):
    values=sorted(set(round(x,8) for x in values))
    return list(zip(values[::2],values[1::2]))


def axis(line):
    (x,y),(xx,yy)=line
    length=math.hypot(xx-x,yy-y)
    u,v=(xx-x)/length,(yy-y)/length
    def project(p):
        dx,dy=p[0]-x,p[1]-y
        return (dx*u+dy*v,-dx*v+dy*u,p[2] if len(p)>2 else 0)
    return project,length


def crossings(ring,project):
    local=[project(p) for p in ring]
    cut=[]
    for a,b in zip(local,local[1:]+local[:1]):
        if (a[1]<=0<b[1]) or (b[1]<=0<a[1]):
            t=-a[1]/(b[1]-a[1])
            cut.append((a[0]+t*(b[0]-a[0]),a[2]+t*(b[2]-a[2])))
    return cut
