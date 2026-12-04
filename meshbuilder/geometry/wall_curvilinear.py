"""Geometry-only medial curves for the common shell-subchannel mesh engine."""
from functools import lru_cache
import numpy as np
from meshbuilder.meshing.mesh_azimuth import parameter
from scipy.optimize import root, brentq

DEFAULTS = dict(partition='current', corner_divisions=1)


def validate_topology(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULTS):
        raise ValueError('Неверные настройки разбиения у оболочки.')
    if value['partition'] not in ('current', 'curved'):
        raise ValueError('Неизвестное разбиение у оболочки.')
    n = value['corner_divisions']
    if type(n) is not int or not 1 <= n <= 4:
        raise ValueError('Дробление угловых блоков: требуется целое 1–4.')
    return dict(value)


def active_topology(model):
    kinds={model.subchannels[sid].sub_type for sid in model.selected_subchannels}
    if not kinds.intersection(('peripheral','corner')):return None
    cfg=topology(model)
    if cfg['partition']=='current' or 'corner' not in kinds:cfg['corner_divisions']=1
    return cfg


def topology(model):
    return validate_topology(getattr(model, 'wall_topology', DEFAULTS))


@lru_cache(maxsize=256)
def _curves(P, H, r1, r2, end_a, end_b, divisions):
    if not np.isfinite([P,H,r1,r2,end_a,end_b]).all() or min(r1,r2,P-r1-r2,H-r1,H-r2) <= 0:
        raise ValueError('Стержни пересекают друг друга или оболочку.')
    def residual(p):
        return [np.hypot(*p)-r1-H+p[1], np.hypot(p[0]-P,p[1])-r2-H+p[1]]
    sol = root(residual, [P/2, H*.65])
    C = sol.x
    if not sol.success or max(abs(np.asarray(residual(C)))) > 1e-10 or not (0<C[0]<P and 0<C[1]<H):
        raise ValueError('Криволинейное разбиение: внутренний узел вне подканала.')
    G=np.array([(r1+P-r2)/2,0.]);L=np.array([0.,(H+r1)/2]);R=np.array([P,(H+r2)/2])
    curves=[]
    def pair(start, end, origin, radius, roles, parts=1, wall_ends=None):
        u=np.linspace(0,1,1025)
        if origin is None:
            yy=start[1]+u*(end[1]-start[1])
            xx=np.array([brentq(lambda x:np.hypot(x,y)-r1-np.hypot(x-P,y)+r2,0,P,xtol=1e-15) for y in yy])
        else:
            xx=start[0]+u*(end[0]-start[0])
            yy=H-((xx-origin)**2+H*H-radius*radius)/(2*(H+radius))
        pts=np.c_[xx,yy];pts[0]=start;pts[-1]=end
        distance=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))];distance/=distance[-1]
        for k in range(parts):
            # Both walls use this exact same arclength interval and middle nodes.
            curves.append((pts,distance,k/parts,(k+1)/parts,roles,wall_ends,start[0],end[0],k))
    pair(G,C,None,None,((0,0,r1),(5,P,r2)))
    pair(C,L,0,r1,((1,0,r1),(2,None,None)),divisions)
    pair(R,C,P,r2,((4,P,r2),(3,None,None)),divisions)
    for role,origin,endpoint,radius in ((6,0,end_a,r1),(8,P,end_b,r2)):
        if abs(endpoint-origin)<1e-12:continue
        direction=np.array([endpoint-origin,H]);direction/=np.linalg.norm(direction)
        E=np.array([origin,0.])+(H+radius)/(1+direction[1])*direction
        M=np.array([origin,(H+radius)/2])
        pair(E,M,origin,radius,((role,origin,radius),(role+1,None,None)),divisions,(endpoint,origin))
    return tuple(curves),C


def curved_layout(model,sid):
    # Retain validation of rod ordering, shell side and corner remainders.
    sub=model.subchannels[sid]
    if sub.sub_type not in ('peripheral','corner'):raise ValueError('Нужен стеночный подканал.')
    if len(sub.rod_ids)!=2 or type(sub.wall_side) is not int or not 0<=sub.wall_side<6:
        raise ValueError('Неверная геометрия стеночного подканала.')
    rods=[model.rods[k] for k in sub.rod_ids]
    if any(not np.isfinite([r.x,r.y,r.diameter]).all() or r.diameter<=0 for r in rods):
        raise ValueError('Неверная геометрия стержней.')
    a,b=[np.array([r.x,r.y])*1e-3 for r in rods];P=float(np.linalg.norm(b-a))
    if P<=0:raise ValueError('Неверные центры стержней.')
    t=(b-a)/P;n=np.array([-t[1],t[0]])
    wall=np.array(model.hex_vertices[sub.wall_side])*1e-3
    if (wall-a)@n<0:n=-n
    wall_end=np.array(model.hex_vertices[(sub.wall_side+1)%6])*1e-3
    if abs((wall_end-wall)@n)>1e-10:raise ValueError('Ряд стержней должен быть параллелен оболочке.')
    H=float((wall-a)@n);r1,r2=[r.diameter*.0005 for r in rods]
    end_a,end_b=0.,P
    if sub.sub_type=='corner':
        poly=np.asarray(sub.polygon_points)*1e-3
        if poly.shape!=(4,2) or not np.isfinite(poly).all() or not np.allclose(poly[:2],(a,b),atol=1e-10,rtol=0):
            raise ValueError('Неверная исходная область углового подканала.')
        end_a=float((poly[3]-a)@t);end_b=float((poly[2]-a)@t)
        if end_a>1e-10 or end_b<P-1e-10 or not np.allclose((poly[2:]-a)@n,H,atol=1e-10,rtol=0):
            raise ValueError('Угловой остаток перекрывает периферийную часть.')
        for point in (a,b,poly[2],poly[3]):
            projected=point+(H-(point-a)@n)*n
            along=float((projected-wall)@(wall_end-wall)/np.linalg.norm(wall_end-wall))
            if along< -1e-10 or along>np.linalg.norm(wall_end-wall)+1e-10:
                raise ValueError('Проекция углового стержня находится вне стенки оболочки.')
        if abs(end_a)<1e-12 and abs(end_b-P)<1e-12:raise ValueError('Угловая область не содержит углового остатка.')
    factor=topology(model)['corner_divisions'] if sub.sub_type=='corner' else 1
    curves,C=_curves(P,H,r1,r2,end_a,end_b,factor)
    def world(p):return a+p[...,0,None]*t+p[...,1,None]*n
    rows=[]
    for pts,dist,lo,hi,roles,wall_ends,x0,x1,segment in curves:
        for role,origin,radius in roles:
            def sample_pair(count,pts=pts,dist=dist,lo=lo,hi=hi,origin=origin,radius=radius,wall_ends=wall_ends,x0=x0,x1=x1):
                u=np.linspace(lo,hi,count) if np.ndim(count)==0 else lo+(hi-lo)*parameter(count)
                mid=np.c_[np.interp(u,dist,pts[:,0]),np.interp(u,dist,pts[:,1])]
                if origin is None:
                    xx=mid[:,0]
                    if wall_ends is not None:xx=wall_ends[0]+(wall_ends[1]-wall_ends[0])*(xx-x0)/(x1-x0)
                    arc=np.c_[xx,np.full(len(u),H)]
                else:
                    v=mid-np.array([origin,0.]);arc=np.array([origin,0.])+radius*v/np.linalg.norm(v,axis=1)[:,None]
                arc,mid=world(arc),world(mid)
                delta=mid[0]-arc[0];edge=arc[-1]-arc[0]
                if edge[0]*delta[1]-edge[1]*delta[0]<0:arc=arc[::-1];mid=mid[::-1]
                return arc,mid
            def sample(count,fn=sample_pair):return fn(count)[0]
            def opposite_sample(count,fn=sample_pair):return fn(count)[1]
            rid=-1 if origin is None else rods[0 if origin==0 else 1].rod_id
            rows.append(dict(sample=sample,opposite_sample=opposite_sample,opposite=opposite_sample(2),reverse=False,
                             rod_id=rid,wall_side=sub.wall_side,role=role,segment=segment,
                             azimuth_reversed=role in (0,3,4,5)))
    rows.sort(key=lambda row:(row['role'],row['segment']))
    return rows,world(C)
