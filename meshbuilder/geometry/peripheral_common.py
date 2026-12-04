"""Peripheral bases and corner remainders; normal laws use the common mesh engine."""
from functools import lru_cache
from meshbuilder.meshing.mesh_azimuth import parameter
import numpy as np
from .peripheral_six import _geometry, _select_center


@lru_cache(maxsize=128)
def _local_layout(pitch,height,r1,r2):
    clearance=min(pitch-r1-r2,height-r1,height-r2)
    if clearance<=0:raise ValueError('Стержни пересекают друг друга или оболочку.')
    # Geometry-only reference: independent of user wall and core discretisation.
    layer=(.05*clearance,3,1.2)
    *_,centre,_=_select_center(pitch,height,r1,r2,13,13,layer,layer,0.)
    return _geometry(pitch,height,r1,r2,centre),centre


def peripheral_layout(model,sid):
    sub=model.subchannels[sid]
    if sub.sub_type!='peripheral' or len(sub.rod_ids)!=2:raise ValueError('Нужен периферийный подканал с двумя стержнями.')
    return _peripheral_rows(model,sid)


def _peripheral_rows(model,sid):
    sub=model.subchannels[sid]
    if isinstance(sub.wall_side,bool) or not isinstance(sub.wall_side,(int,np.integer)) or not 0<=sub.wall_side<6:
        raise ValueError('Неверная сторона оболочки.')
    rods=[model.rods[r] for r in sub.rod_ids]
    if any(not np.isfinite([r.x,r.y,r.diameter]).all() or r.diameter<=0 for r in rods):
        raise ValueError('Неверная геометрия стержней.')
    a,b=[np.array([r.x,r.y])*1e-3 for r in rods]
    pitch=float(np.linalg.norm(b-a))
    if not np.isfinite(pitch) or pitch<=0:raise ValueError('Неверные центры стержней.')
    tangent=(b-a)/pitch;normal=np.array([-tangent[1],tangent[0]])
    wall=np.asarray(model.hex_vertices[sub.wall_side])*1e-3
    end=np.asarray(model.hex_vertices[(sub.wall_side+1)%6])*1e-3
    if np.dot(wall-a,normal)<0:normal=-normal
    if abs(np.dot(end-wall,normal))>1e-10:raise ValueError('Ряд стержней должен быть параллелен оболочке.')
    height=float(np.dot(wall-a,normal));r1,r2=[r.diameter*.0005 for r in rods]
    specs,centre=_local_layout(pitch,height,r1,r2)
    def world(p):return a+np.asarray(p)[...,0,None]*tangent+np.asarray(p)[...,1,None]*normal
    rows=[]
    for i,(origin,r,lo,hi,start,stop) in enumerate(specs):
        if origin is None:
            def sample(n,lo=lo.copy(),hi=hi.copy()):return world(lo+parameter(n)[:,None]*(hi-lo))
            rod_id=-1
        else:
            def sample(n,origin=origin.copy(),r=r,lo=lo,hi=hi):
                theta=np.linspace(lo,hi,n) if np.ndim(n)==0 else lo+(hi-lo)*parameter(n)
                return world(origin+r*np.column_stack((np.cos(theta),np.sin(theta))))
            rod_id=rods[0 if i<2 else 1].rod_id
        arc=sample(3);opposite=world(np.asarray([start,stop]));v=arc[1]-arc[0];d=opposite[0]-arc[0]
        reverse=bool(v[0]*d[1]-v[1]*d[0]<0)
        rows.append(dict(sample=sample,opposite=opposite[::-1] if reverse else opposite,
                         reverse=reverse,rod_id=rod_id,wall_side=sub.wall_side,
                         azimuth_reversed=bool(np.linalg.norm(start-centre)>np.linalg.norm(stop-centre))))
    return rows,world(centre)


def generate_wall_subchannel(model,sid,params,auto_fill_core=False,hermite_tfi=False,allow_nonconformal=False):
    from meshbuilder.meshing.mesh_subchannel import _build_wall_block,SubchannelMeshResult,_check_quad_jacobians
    from meshbuilder.meshing.mesh_core import BlockInterface
    from meshbuilder.meshing.mesh_interface_diagnostics import partition_interfaces
    rows,centre=wall_layout(model,sid)
    if len(params)!=len(rows):raise ValueError('Число наборов параметров не соответствует стеночным блокам.')
    blocks=[];widths=[];actual=[];geometry=[];reference=[]
    for row,p in zip(rows,params):
        p.validate();arc,opposite=sample_row(row,p.ni,p)
        ref,opposite_ref=sample_row(row,3)
        if p.law=='wall_core':
            from meshbuilder.meshing.mesh_core import layer_distribution
            if layer_distribution(p)[0].sum()>=np.linalg.norm(opposite-arc,axis=1).min():
                raise ValueError('Толщина слоя превышает свободную ширину периферийного блока.')
        block,w,act,g=_build_wall_block(arc,opposite,p,False,auto_fill_core,hermite_tfi)
        blocks.append(block);widths.append(w);actual.append(act);geometry.append(g)
        reference.append((np.column_stack((ref[:,0],opposite_ref[:,0])),
                          np.column_stack((ref[:,1],opposite_ref[:,1]))))
    from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
    faces=[(i,f,face_nodes(b,f)) for i,b in enumerate(reference) for f in ('i_min','i_max','j_min','j_max')]
    intended=[]
    for k,(i,f,a) in enumerate(faces):
        for j,h,b in faces[k+1:]:
            if i==j or a.shape!=b.shape:continue
            if np.allclose(a,b,atol=1e-13,rtol=0):intended.append(BlockInterface(i,f,j,h))
            elif np.allclose(a,b[::-1],atol=1e-13,rtol=0):intended.append(BlockInterface(i,f,j,h,True))
    expected=6+3*((len(rows)-6)//2)
    if len(intended)!=expected:raise ValueError('Не определены все внутренние стыки стеночных блоков.')
    layer=any(p.law=='wall_core' and not auto_fill_core for p in params)
    interfaces,problems=partition_interfaces(blocks,intended,params[0].pitch*1e-11,layer)
    if problems and not allow_nonconformal:raise ValueError('Несовместимые узлы периферийных блоков; согласуйте настройки.')
    _check_quad_jacobians(blocks)
    return SubchannelMeshResult(actual[0],blocks,1,interfaces,dict(interface_problems=problems,center_m=centre.tolist()),
        complete=not layer,layer_widths=widths[0],wall_starts=[True]*len(rows),geom_data=geometry,
        all_block_widths=widths,block_params=params,intended_interfaces=tuple(intended))


def attach_physical_plan(result,model):
    """Keep common editor metadata; add the physical shell catalog only when complete."""
    from dataclasses import replace
    if not result.complete or not any(model.subchannels[row[0]].sub_type in ('peripheral','corner') for row in result.instances_map):return result
    if result.diagnostics.get('interface_problems'):return result
    from meshbuilder.meshing.mesh_composite_export import prepare_composite_export
    from meshbuilder.starccm.starccm_physical_boundaries import with_physical_boundaries
    plan=prepare_composite_export(result.blocks,result.interfaces,())
    plan=with_physical_boundaries(plan,model,[row[0] for row in result.instances_map])
    if len(plan.blocks)!=len(result.blocks):raise ValueError('Неожиданное разделение общих блоков.')
    return replace(result,blocks=list(plan.blocks),physical_plan=plan)


def sample_row(row,n,p=None):
    if p is not None and p.azimuth_law!='uniform':
        from meshbuilder.meshing.mesh_azimuth import nodes
        u=nodes(p,n)
        if row.get('azimuth_reversed',False):u=1-u[::-1]
        arc=row['sample'](u)
        if row['reverse']:arc=arc[::-1]
        if 'opposite_sample' in row:opposite=row['opposite_sample'](u)
        else:
            v=1-u[::-1] if row['reverse'] else u
            opposite=row['opposite'][0]+v[:,None]*(row['opposite'][1]-row['opposite'][0])
        return arc,opposite
    arc=row['sample'](n)
    if row['reverse']:arc=arc[::-1]
    opposite=row['opposite_sample'](n) if 'opposite_sample' in row else np.linspace(row['opposite'][0],row['opposite'][1],n)
    return arc,opposite


def _current_wall_layout(model,sid):
    """Six peripheral blocks plus two for each nonempty corner remainder."""
    sub=model.subchannels[sid]
    if sub.sub_type=='peripheral':return peripheral_layout(model,sid)
    if sub.sub_type!='corner' or len(sub.rod_ids)!=2:raise ValueError('Неподдерживаемая стеночная область.')
    polygon=np.asarray(sub.polygon_points,dtype=float)*1e-3
    if polygon.shape!=(4,2) or not np.all(np.isfinite(polygon)):raise ValueError('Угловой подканал должен иметь четырёхугольную исходную область.')
    rows,centre=_peripheral_rows(model,sid)
    a,b,end_b,end_a=polygon
    rods=[model.rods[r] for r in sub.rod_ids]
    if any(np.linalg.norm(pt-np.array([rod.x,rod.y])*1e-3)>1e-10 for pt,rod in zip((a,b),rods)):
        raise ValueError('Порядок стержней не соответствует угловой области.')
    wall_a=np.asarray(model.hex_vertices[sub.wall_side])*1e-3
    wall_b=np.asarray(model.hex_vertices[(sub.wall_side+1)%6])*1e-3
    wall=wall_b-wall_a;length=float(np.linalg.norm(wall));tangent=wall/length
    for side,(origin,endpoint,rod) in enumerate(((a,end_a,rods[0]),(b,end_b,rods[1]))):
        projected=wall_a+tangent*np.dot(origin-wall_a,tangent)
        along=float(np.dot(projected-wall_a,tangent))
        if along< -1e-10 or along>length+1e-10 or abs((endpoint-wall_a)[0]*tangent[1]-(endpoint-wall_a)[1]*tangent[0])>1e-10:
            raise ValueError('Проекция углового стержня находится вне стенки оболочки.')
        if np.linalg.norm(projected-endpoint)<1e-10:continue
        if np.dot(endpoint-projected,b-a)*(1 if side==0 else -1)>=0:
            raise ValueError('Угловой остаток перекрывает периферийную часть.')
        radius=rod.diameter*.0005
        theta0=np.arctan2(*(endpoint-origin)[::-1]);theta1=np.arctan2(*(projected-origin)[::-1])
        delta=float(np.arctan2(np.sin(theta1-theta0),np.cos(theta1-theta0)))
        if abs(delta)<1e-8 or abs(delta)>=np.pi/2:raise ValueError('Недопустимый угловой остаток.')
        def circle(n,origin=origin.copy(),radius=radius,theta0=theta0,delta=delta):
            theta=theta0+parameter(n)*delta
            return origin+radius*np.column_stack((np.cos(theta),np.sin(theta)))
        def shell(n,endpoint=endpoint.copy(),projected=projected.copy()):
            return np.linspace(endpoint,projected,n) if np.ndim(n)==0 else endpoint+parameter(n)[:,None]*(projected-endpoint)
        def middle(n,circle=circle,shell=shell):return (circle(n)+shell(n))/2
        for sample,rid in ((circle,rod.rod_id),(shell,-1)):
            arc=sample(3);opp=middle(3);v=arc[1]-arc[0];d=opp[0]-arc[0]
            reverse=bool(v[0]*d[1]-v[1]*d[0]<0)
            def opposite_sample(n,reverse=reverse,middle=middle):
                values=middle(n)
                return values[::-1] if reverse else values
            rows.append(dict(sample=sample,opposite=opposite_sample(2),opposite_sample=opposite_sample,
                             reverse=reverse,rod_id=rid,wall_side=sub.wall_side))
    if len(rows)==6:raise ValueError('Угловая область не содержит углового остатка.')
    return rows,centre


# Compatibility for callers of the original peripheral-only helper.
generate_peripheral = generate_wall_subchannel


def wall_layout(model,sid):
    """Select geometry without changing common wall/core distribution laws."""
    from .wall_curvilinear import topology,curved_layout
    if topology(model)['partition']=='current':return _current_wall_layout(model,sid)
    return curved_layout(model,sid)
