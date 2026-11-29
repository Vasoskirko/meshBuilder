"""Peripheral geometry only; normal distributions belong to the common mesh engine."""
from functools import lru_cache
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
    rods=[model.rods[r] for r in sub.rod_ids]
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
            def sample(n,lo=lo.copy(),hi=hi.copy()):return world(lo+np.linspace(0,1,n)[:,None]*(hi-lo))
            rod_id=-1
        else:
            def sample(n,origin=origin.copy(),r=r,lo=lo,hi=hi):
                theta=np.linspace(lo,hi,n)
                return world(origin+r*np.column_stack((np.cos(theta),np.sin(theta))))
            rod_id=rods[0 if i<2 else 1].rod_id
        arc=sample(3);opposite=world(np.asarray([start,stop]));v=arc[1]-arc[0];d=opposite[0]-arc[0]
        reverse=bool(v[0]*d[1]-v[1]*d[0]<0)
        rows.append(dict(sample=sample,opposite=opposite[::-1] if reverse else opposite,
                         reverse=reverse,rod_id=rod_id,wall_side=sub.wall_side))
    return rows,world(centre)


def generate_peripheral(model,sid,params,auto_fill_core=False,hermite_tfi=False,allow_nonconformal=False):
    from mesh_subchannel import _build_wall_block,SubchannelMeshResult,_check_quad_jacobians
    from mesh_core import BlockInterface
    from mesh_interface_diagnostics import partition_interfaces
    rows,centre=peripheral_layout(model,sid)
    blocks=[];widths=[];actual=[];geometry=[];reference=[]
    for row,p in zip(rows,params):
        p.validate();arc=row['sample'](p.ni)
        ref=row['sample'](3)
        if row['reverse']:arc=arc[::-1];ref=ref[::-1]
        end=row['opposite'];opposite=end[0]+np.linspace(0,1,p.ni)[:,None]*(end[1]-end[0])
        if p.law=='wall_core':
            from mesh_core import layer_distribution
            if layer_distribution(p)[0].sum()>=np.linalg.norm(opposite-arc,axis=1).min():
                raise ValueError('Толщина слоя превышает свободную ширину периферийного блока.')
        block,w,act,g=_build_wall_block(arc,opposite,p,False,auto_fill_core,hermite_tfi)
        blocks.append(block);widths.append(w);actual.append(act);geometry.append(g)
        opposite_ref=np.linspace(end[0],end[1],3)
        reference.append((np.column_stack((ref[:,0],opposite_ref[:,0])),
                          np.column_stack((ref[:,1],opposite_ref[:,1]))))
    from mesh_interface_diagnostics import face_nodes
    faces=[(i,f,face_nodes(b,f)) for i,b in enumerate(reference) for f in ('i_min','i_max','j_min','j_max')]
    intended=[]
    for k,(i,f,a) in enumerate(faces):
        for j,h,b in faces[k+1:]:
            if i==j or a.shape!=b.shape:continue
            if np.allclose(a,b,atol=1e-13,rtol=0):intended.append(BlockInterface(i,f,j,h))
            elif np.allclose(a,b[::-1],atol=1e-13,rtol=0):intended.append(BlockInterface(i,f,j,h,True))
    if len(intended)!=6:raise ValueError('Не определены шесть стыков периферийных блоков.')
    layer=any(p.law=='wall_core' and not auto_fill_core for p in params)
    interfaces,problems=partition_interfaces(blocks,intended,params[0].pitch*1e-11,layer)
    if problems and not allow_nonconformal:raise ValueError('Несовместимые узлы периферийных блоков; согласуйте настройки.')
    _check_quad_jacobians(blocks)
    return SubchannelMeshResult(actual[0],blocks,1,interfaces,dict(interface_problems=problems,center_m=centre.tolist()),
        complete=not layer,layer_widths=widths[0],wall_starts=[True]*6,geom_data=geometry,
        all_block_widths=widths,block_params=params,intended_interfaces=tuple(intended))


def attach_physical_plan(result,model):
    """Keep common editor metadata; add the physical shell catalog only when complete."""
    from dataclasses import replace
    if not result.complete or not any(model.subchannels[row[0]].sub_type=='peripheral' for row in result.instances_map):return result
    if result.diagnostics.get('interface_problems'):return result
    from mesh_composite_export import prepare_composite_export
    from starccm_physical_boundaries import with_physical_boundaries
    plan=prepare_composite_export(result.blocks,result.interfaces,())
    plan=with_physical_boundaries(plan,model,[row[0] for row in result.instances_map])
    if len(plan.blocks)!=len(result.blocks):raise ValueError('Неожиданное разделение общих блоков.')
    return replace(result,physical_plan=plan)
