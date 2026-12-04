"""Six common wall-to-core blocks; the layer front never defines a block face."""
import math
import numpy as np
from scipy.optimize import brentq,least_squares
from scipy.special import logsumexp


def _core_widths(remaining,last_width,core):
    if remaining<=0 or last_width<=0:raise ValueError('Нет места для ядра.')
    powers=np.arange(1,core+1,dtype=float);target=math.log(remaining/last_width)
    z=brentq(lambda z:float(logsumexp(powers*z))-target,-40.,40.)
    return last_width*np.exp(powers*z),float(math.exp(z))


def _geometry(P,H,r1,r2,C,rod_t=0.,shell_t=0.):
    x,y=C;G=np.array([(r1+P-r2)/2,0.]);L=np.array([0.,(H+r1+rod_t-shell_t)/2]);R=np.array([P,(H+r2+rod_t-shell_t)/2]);W=np.array([x,H])
    left=math.atan2(y,x);right=math.atan2(y,x-P)
    return [(np.array([0.,0.]),r1,0.,left,G,C),(np.array([0.,0.]),r1,left,math.pi/2,C,L),
            (None,0.,np.array([0.,H]),W,L,C),(None,0.,W,np.array([P,H]),C,R),
            (np.array([P,0.]),r2,math.pi/2,right,R,C),(np.array([P,0.]),r2,right,math.pi,C,G)]


def _rays(spec,u):
    origin,r,lo,hi,start,end=spec
    if origin is None:
        wall=lo+(hi-lo)*u[:,None];normal=np.broadcast_to([0.,-1.],wall.shape)
    else:
        angles=lo+(hi-lo)*u;normal=np.column_stack((np.cos(angles),np.sin(angles)));wall=origin+r*normal
    opposite=start+(end-start)*u[:,None];delta=opposite-wall
    def curve(t):
        t=t[:,:,None]
        return (2*t**3-3*t*t+1)*wall[:,None]+(t**3-2*t*t+t)*(.7*np.linalg.norm(delta,axis=1)[:,None]*normal)[:,None]+(-2*t**3+3*t*t)*opposite[:,None]+(t**3-t*t)*delta[:,None]
    parameter=np.linspace(0,1,513);samples=curve(np.broadcast_to(parameter,(len(u),len(parameter))))
    distances=np.c_[np.zeros(len(u)),np.cumsum(np.linalg.norm(np.diff(samples,axis=1),axis=-1),axis=1)]
    return curve,parameter,distances


def _build(P,H,r1,r2,C,ni,core_nodes,rod,shell,alignment):
    if min(np.hypot(*C)-r1,np.hypot(C[0]-P,C[1])-r2)<=rod[0] or H-C[1]<=shell[0]:raise ValueError('Внутренний узел попадает в пристеночный слой.')
    specs=_geometry(P,H,r1,r2,np.asarray(C),rod[0],shell[0]);u=[np.linspace(0,1,ni) for _ in specs]
    if alignment:
        dense=np.linspace(0,1,41);lengths=[]
        for i,spec in enumerate(specs):
            _,_,d=_rays(spec,dense);thickness=(shell if i in (2,3) else rod)[0]
            if np.any(d[:,-1]<=thickness):raise ValueError('Слой пересекает внутреннюю границу.')
            lengths.append(d[:,-1]-thickness)
        for a,b in ((0,5),(1,2),(3,4)):
            target=np.sqrt(lengths[a]*lengths[b][::-1])/(core_nodes-1)
            density=1/target;integral=np.r_[0.,np.cumsum((density[:-1]+density[1:])*.5*np.diff(dense))];integral/=integral[-1]
            mapped=np.interp(np.linspace(0,1,ni),integral,dense)
            strength=alignment/(1+alignment)
            u[a]=(1-strength)*u[a]+strength*mapped;u[a][0],u[a][-1]=0.,1.
            u[b]=1-u[a][::-1]
    blocks=[];growths=[];wall_counts=[]
    for i,spec in enumerate(specs):
        curve,parameter,distance=_rays(spec,u[i]);thickness,layers,growth=shell if i in (2,3) else rod
        # Place layer nodes by physical wall distance, not by curved-ray arclength.
        weights=growth**np.arange(layers,dtype=float);weights*=thickness/weights.sum()
        targets=np.broadcast_to(np.r_[0.,np.cumsum(weights)],(ni,layers+1)).copy();targets[:,-1]=thickness
        lo=np.zeros_like(targets);hi=np.ones_like(targets)
        origin,r,*_=spec
        wall=curve(np.zeros((ni,1)))[:,0]
        def wall_distance(points):
            return wall[:,None,1]-points[:,:,1] if origin is None else np.linalg.norm(points-origin,axis=-1)-r
        if np.any(wall_distance(curve(np.ones((ni,1))))[:,0]<=thickness):
            raise ValueError('Нормальная толщина слоя пересекает внутреннюю границу.')
        for _ in range(40):
            middle=(lo+hi)/2;below=wall_distance(curve(middle))<targets
            lo=np.where(below,middle,lo);hi=np.where(below,hi,middle)
        layer_t=(lo+hi)/2;layer_t[:,0]=0.
        layer_s=np.stack([np.interp(t,parameter,d) for t,d in zip(layer_t,distance)])
        core_t=[]
        for layer,d in zip(layer_s,distance):
            widths,q=_core_widths(d[-1]-layer[-1],layer[-1]-layer[-2],core_nodes-1);growths.append(q)
            offsets=layer[-1]+np.cumsum(widths);offsets[-1]=d[-1]
            core_t.append(np.interp(offsets,d,parameter))
        points=curve(np.c_[layer_t,np.asarray(core_t)])
        a=points[1:,0]-points[:-1,0];b=points[:-1,1]-points[:-1,0]
        if np.all(a[:,0]*b[:,1]-a[:,1]*b[:,0]<0):points=points[::-1]
        blocks.append((points[:,:,0],points[:,:,1]));wall_counts.append(layers)
    from meshbuilder.meshing.mesh_subchannel import _check_quad_jacobians
    _check_quad_jacobians(blocks)
    return blocks,wall_counts,(min(growths),max(growths))


def _score(blocks,layers):
    aspects=[];areas=[]
    for (x,y),count in zip(blocks,layers):
        p=np.stack((x,y),-1);v=np.stack((p[:-1,:-1],p[1:,:-1],p[1:,1:],p[:-1,1:]),-2)
        e=np.roll(v,-1,axis=-2)-v;d=np.linalg.norm(e,axis=-1)
        aspects.extend((d.max(-1)/d.min(-1))[:,count:].ravel())
        areas.append(.5*np.sum(v[...,0]*np.roll(v[...,1],-1,axis=-1)-v[...,1]*np.roll(v[...,0],-1,axis=-1),axis=-1))
    ratios=[]
    for a,b in ((0,5),(1,2),(3,4)):
        aa=areas[a][:,-1];bb=areas[b][::-1,-1];ratios.extend(np.maximum(aa/bb,bb/aa))
    return float(np.percentile(aspects,95)+4*np.log(max(ratios)))


def build_six_peripheral(model,sid,ni=33,core_nodes=25,*,rod_thickness=.0002,rod_cells=6,rod_growth=1.2,
                         shell_thickness=.0003,shell_cells=6,shell_growth=1.2,alignment=1.,progress=None):
    sub=model.subchannels[sid]
    if sub.sub_type!='peripheral' or len(sub.rod_ids)!=2:raise ValueError('Нужен периферийный подканал у одной прямой стенки.')
    for n,lo,hi in ((ni,3,513),(core_nodes,3,513),(rod_cells,1,128),(shell_cells,1,128)):
        if type(n) is not int or not lo<=n<=hi:raise ValueError('Неверное число узлов или слоёв.')
    for value,lo,hi in ((rod_thickness,0,1),(shell_thickness,0,1),(rod_growth,1,3),(shell_growth,1,3),(alignment,0,6)):
        if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('Неверные параметры слоя или выравнивания.')
    if min(rod_thickness,shell_thickness)<=0:raise ValueError('Толщины слоёв должны быть положительными.')
    rods=[model.rods[r] for r in sub.rod_ids];a,b=[np.array([r.x,r.y])*1e-3 for r in rods]
    delta=b-a;P=float(np.linalg.norm(delta))
    if not math.isfinite(P) or P<=0:raise ValueError('Центры стержней должны различаться.')
    tangent=delta/P;normal=np.array([-tangent[1],tangent[0]])
    w=np.asarray(model.hex_vertices[sub.wall_side])*1e-3;wend=np.asarray(model.hex_vertices[(sub.wall_side+1)%6])*1e-3
    if np.dot(w-a,normal)<0:normal=-normal
    H=float(np.dot(w-a,normal));r1,r2=[r.diameter*.5e-3 for r in rods]
    if abs(np.dot(wend-w,normal))>1e-10:raise ValueError('Ряд стержней должен быть параллелен оболочке.')
    if P-r1-r2<=2*rod_thickness or min(H-r1,H-r2)<=rod_thickness+shell_thickness:
        raise ValueError('Пристеночные слои перекрывают физический зазор.')
    rod=(rod_thickness,rod_cells,rod_growth);shell=(shell_thickness,shell_cells,shell_growth)
    blocks,counts,growths,score,centre,strength=_select_center(P,H,r1,r2,ni,core_nodes,rod,shell,alignment,progress)
    transformed=[]
    for x,y in blocks:
        p=a+x[:,:,None]*tangent+y[:,:,None]*normal
        # Local frame may be reflected with respect to laboratory axes.
        if np.linalg.det(np.stack((tangent,normal),axis=1))<0:p=p[::-1]
        transformed.append((p[:,:,0],p[:,:,1]))
    from meshbuilder.meshing.mesh_subchannel import _check_quad_jacobians
    _check_quad_jacobians(transformed)
    return transformed,dict(center_m=(a+centre[0]*tangent+centre[1]*normal).tolist(),wall_cells=counts,
                            core_growth_range=growths,topology='six_common_blocks',alignment_used=strength,quality_sample_ni=min(ni,33),quality_score=score)


def _select_center(P,H,r1,r2,ni,core_nodes,rod,shell,alignment,progress=None):
    scale=1e3
    def residual(c):
        x,y=c/scale
        return [(math.hypot(x,y)-r1-(H-y))*scale,(math.hypot(x-P,y)-r2-(H-y))*scale]
    clear=least_squares(residual,[P*scale/2,H*scale/2],bounds=([.05*P*scale,.05*H*scale],[.95*P*scale,.95*H*scale])).x/scale
    equal=abs(r1-r2)<1e-12
    xs=[P/2] if equal else [clear[0]-.06*P,clear[0],clear[0]+.06*P]
    candidates=[np.array([x,y]) for x in xs for y in np.r_[np.linspace(.3*H,.8*H,9),clear[1]]]
    ranked=[]
    for index,C in enumerate(candidates):
        if progress:progress(5+int(20*index/len(candidates)),'Подбор внутреннего узла')
        try:
            blocks,counts,_=_build(P,H,r1,r2,C,min(ni,11),min(core_nodes,17),rod,shell,alignment)
            ranked.append((_score(blocks,counts),C))
        except ValueError:continue
    if not ranked:raise ValueError('Не найден внутренний узел с положительными ячейками. Уменьшите толщину слоёв.')
    ranked.sort(key=lambda item:item[0]);centres=[c for _,c in ranked[:3]]
    centres.extend(ranked[0][1]+[0.,delta*H] for delta in (-.03125,.03125))
    choices=[]
    for index,C in enumerate(centres):
        if progress:progress(25+int(20*index/len(centres)),'Согласование размеров ядра')
        for strength in sorted(set((0.,float(alignment)))):
            try:
                b,counts,_=_build(P,H,r1,r2,C,min(ni,33),core_nodes,rod,shell,strength)
                choices.append((_score(b,counts),C,strength))
            except ValueError:continue
    choices.sort(key=lambda item:item[0])
    for score,centre,strength in choices:
        try:
            blocks,counts,growths=_build(P,H,r1,r2,centre,ni,core_nodes,rod,shell,strength)
            break
        except ValueError:continue
    else:raise ValueError('Не удалось согласовать слои и ядро без перевёрнутых ячеек.')
    return blocks,counts,growths,score,centre,strength
