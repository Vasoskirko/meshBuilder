"""Physical face identities from source geometry, independent of block numbering."""
from dataclasses import dataclass,replace
from numbers import Integral
import numpy as np
from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
from meshbuilder.meshing.mesh_composite_interfaces import _tolerance

FACES=('i_min','i_max','j_min','j_max')


@dataclass(frozen=True)
class PhysicalFace:
    block: int
    face: str
    source_id: int
    kind: str
    entity_id: int
    name: str
    rod_type: str | None = None


@dataclass(frozen=True)
class SourceContact:
    first: PhysicalFace
    second: PhysicalFace
    reversed: bool


def _on_segment(nodes,a,b,tol):
    delta=b-a;length=float(np.linalg.norm(delta))
    if length<=tol:return False
    tangent=delta/length;along=(nodes-a)@tangent
    perpendicular=nodes-a-along[:,None]*tangent
    return bool(along.min()>=-tol and along.max()<=length+tol and np.max(np.linalg.norm(perpendicular,axis=1))<=tol)


def _classify(plan,model,source,bid,face,tol):
    sub=model.subchannels[source];nodes=face_nodes(plan.blocks[bid],face)
    if not np.all(np.isfinite(nodes)) or np.linalg.norm(nodes[-1]-nodes[0])<=tol:
        raise ValueError('Некорректная физическая грань.')
    rods=[]
    for rid in sub.rod_ids:
        rod=model.rods[rid];centre=np.array([rod.x,rod.y])*1e-3
        if np.max(np.abs(np.linalg.norm(nodes-centre,axis=1)-rod.diameter*.5e-3))<=tol:rods.append(rid)
    if len(rods)>1:raise ValueError('Неоднозначная стенка стержня.')
    if rods:return PhysicalFace(bid,face,source,'rod',rods[0],f'rod_S{source}_R{rods[0]}',model.rods[rods[0]].rod_type)
    polygon=np.asarray(sub.polygon_points,dtype=float)*1e-3
    sides=[i for i,(a,b) in enumerate(zip(polygon,np.roll(polygon,-1,axis=0))) if _on_segment(nodes,a,b,tol)]
    if len(sides)!=1:
        raise ValueError(f'Грань блока {bid} ({face}) не принадлежит единственной физической границе S{source}; возможен незашитый внутренний стык.')
    shell=np.asarray(model.hex_vertices,dtype=float)*1e-3
    walls=[i for i,(a,b) in enumerate(zip(shell,np.roll(shell,-1,axis=0))) if _on_segment(nodes,a,b,tol)]
    if len(walls)>1:raise ValueError('Неоднозначная стенка оболочки.')
    if walls:return PhysicalFace(bid,face,source,'shell',walls[0],f'shell_S{source}_W{walls[0]}')
    return PhysicalFace(bid,face,source,'gap',sides[0],f'Side_S{source}_E{sides[0]}')


def with_physical_boundaries(plan,model,source_ids,*,tol=1e-10):
    """Label external faces and retain cross-source contacts separately.

    `source_ids[parent_block]` identifies the original geometry subchannel.
    Core faces cannot be labelled by their position in the block list.
    """
    _tolerance(tol)
    parent_count=max(row[0] for row in plan.sources)+1
    if len(source_ids)!=parent_count or any(isinstance(sid,bool) or not isinstance(sid,Integral) or sid not in model.subchannels for sid in source_ids):
        raise ValueError('Для каждого исходного блока нужен существующий подканал.')
    owners=tuple(int(source_ids[parent]) for parent,*_ in plan.sources)
    used=set();contacts=[]
    for it in plan.interfaces:
        refs=((it.block_a,it.face_a),(it.block_b,it.face_b))
        for ref in refs:
            if ref in used:raise ValueError('Грань повторно использована в стыке.')
            used.add(ref)
        if owners[it.block_a]!=owners[it.block_b]:
            first=_classify(plan,model,owners[it.block_a],it.block_a,it.face_a,tol)
            second=_classify(plan,model,owners[it.block_b],it.block_b,it.face_b,tol)
            if first.kind!='gap' or second.kind!='gap':raise ValueError('Нельзя сшивать физическую стенку как контакт подканалов.')
            contacts.append(SourceContact(first,second,bool(it.reversed)))
    declared=[(bid,face) for bid,face,tag in plan.external_faces]
    expected={(bid,face) for bid in range(len(plan.blocks)) for face in FACES}-used
    if len(set(declared))!=len(declared) or set(declared)!=expected:
        raise ValueError('Список внешних граней не соответствует связности сетки.')
    physical=tuple(_classify(plan,model,owners[bid],bid,face,tol) for bid,face in declared)
    return replace(plan,external_faces=tuple((f.block,f.face,f.name) for f in physical),
                   physical_faces=physical,source_contacts=tuple(contacts),block_source_ids=owners)
