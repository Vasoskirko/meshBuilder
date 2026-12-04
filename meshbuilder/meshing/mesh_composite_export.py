"""Split structured blocks into pairwise-conformal export blocks.

This explicit export plan is not a SubchannelMeshResult. Its physical-face
catalog is not yet consumed by the STAR macro; the topology guard stays active.
"""
from dataclasses import dataclass
import numpy as np
from meshbuilder.meshing.mesh_topology import BlockInterface
from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes,partition_interfaces
from meshbuilder.meshing.mesh_composite_interfaces import partition_composite_interfaces,_tolerance

FACES=('i_min','i_max','j_min','j_max')


@dataclass(frozen=True)
class ConformalExportPlan:
    blocks: tuple
    interfaces: tuple
    sources: tuple  # parent block, inclusive i0/i1/j0/j1
    external_faces: tuple  # child block, face, boundary tag
    node_ids: tuple
    points: np.ndarray
    physical_faces: tuple = ()
    source_contacts: tuple = ()
    block_source_ids: tuple = ()


def _axis(face):return 1 if face.startswith('i_') else 0


def _edge(values,face):
    return {'i_min':lambda:values[0], 'i_max':lambda:values[-1],
            'j_min':lambda:values[:,0], 'j_max':lambda:values[:,-1]}[face]()


def prepare_composite_export(blocks,pairwise,composites,*,tol=1e-12,boundary_tags=None,max_blocks=10000,max_nodes=2000000):
    """Propagate cuts across all declared contacts, preserve every source cell.

    Node welding follows verified interfaces only. Coincident unrelated points
    are never merged. Physical boundary tags are inherited from original faces.
    """
    _tolerance(tol)
    if any(isinstance(v,bool) or not isinstance(v,int) or v<1 for v in (max_blocks,max_nodes)):
        raise ValueError('Лимиты экспорта должны быть положительными целыми.')
    blocks=tuple(blocks);pairwise=tuple(pairwise);composites=tuple(composites)
    if not blocks:raise ValueError('Нет блоков для экспорта.')
    if len(blocks)>max_blocks or sum(x.size for x,y in blocks)>max_nodes:
        raise ValueError('Превышен лимит исходных блоков при экспорте.')
    from meshbuilder.meshing.mesh_subchannel import _check_quad_jacobians
    _check_quad_jacobians(blocks)
    _,issues=partition_interfaces(blocks,pairwise,tol)
    if issues:raise ValueError('Несовместимые обычные стыки: '+str(issues))
    _,issues=partition_composite_interfaces(blocks,composites,tol,pairwise=pairwise)
    if issues:raise ValueError('Несовместимые составные стыки: '+str(issues))
    links=[];reserved=set()
    for it in pairwise:
        refs=((it.block_a,it.face_a),(it.block_b,it.face_b))
        if refs[0]==refs[1] or any(ref in reserved for ref in refs):raise ValueError('Повторное владение обычной гранью.')
        reserved.update(refs)
        links.append((it.block_a,it.face_a,it.block_b,it.face_b,0,len(face_nodes(blocks[it.block_a],it.face_a))-1,bool(it.reversed)))
    for it in composites:
        links.extend((it.block_a,it.face_a,p.block_b,p.face_b,p.start_a,p.stop_a,p.reversed) for p in it.pieces)
    cuts=[[{0,x.shape[0]-1},{0,x.shape[1]-1}] for x,y in blocks]
    def check_budget():
        count=sum((len(i)-1)*(len(j)-1) for i,j in cuts)
        nodes=sum((b-a+1)*(d-c+1) for i,j in cuts for a,b in zip(sorted(i),sorted(i)[1:]) for c,d in zip(sorted(j),sorted(j)[1:]))
        if count>max_blocks or nodes>max_nodes:raise ValueError('Превышен лимит разбиения блоков при экспорте.')
    for a,fa,b,fb,start,stop,rev in links:cuts[a][_axis(fa)].update((start,stop))
    changed=True
    while changed:
        changed=False
        for a,fa,b,fb,start,stop,rev in links:
            aa=cuts[a][_axis(fa)];bb=cuts[b][_axis(fb)]
            mapped_b={stop-k if rev else k-start for k in aa if start<=k<=stop}
            mapped_a={stop-k if rev else start+k for k in bb}
            if not mapped_b<=bb:bb.update(mapped_b);changed=True
            if not mapped_a<=aa:aa.update(mapped_a);changed=True
        check_budget()
    child=[];sources=[];sides={};interfaces=[]
    for parent,((x,y),(ic,jc)) in enumerate(zip(blocks,cuts)):
        ic,jc=sorted(ic),sorted(jc);grid={}
        for i,(i0,i1) in enumerate(zip(ic,ic[1:])):
            for j,(j0,j1) in enumerate(zip(jc,jc[1:])):
                bid=len(child);grid[i,j]=bid
                child.append((x[i0:i1+1,j0:j1+1].copy(),y[i0:i1+1,j0:j1+1].copy()))
                sources.append((parent,i0,i1,j0,j1))
                for face,condition,lo,hi in (('i_min',i0==0,j0,j1),('i_max',i1==x.shape[0]-1,j0,j1),
                                              ('j_min',j0==0,i0,i1),('j_max',j1==x.shape[1]-1,i0,i1)):
                    if condition:sides.setdefault((parent,face),[]).append((bid,lo,hi))
                if i:interfaces.append(BlockInterface(grid[i-1,j],'i_max',bid,'i_min'))
                if j:interfaces.append(BlockInterface(grid[i,j-1],'j_max',bid,'j_min'))
    for a,fa,b,fb,start,stop,rev in links:
        for aid,lo,hi in sides[a,fa]:
            if not start<=lo<hi<=stop:continue
            blo,bhi=(stop-hi,stop-lo) if rev else (lo-start,hi-start)
            matches=[bid for bid,l,h in sides[b,fb] if (l,h)==(blo,bhi)]
            if len(matches)!=1:raise ValueError('Не удалось разделить ответную грань.')
            interfaces.append(BlockInterface(aid,fa,matches[0],fb,rev))
    _,issues=partition_interfaces(child,interfaces,tol)
    if issues:raise ValueError('Ошибка стыков после разбиения: '+str(issues))
    used=set()
    for it in interfaces:
        for ref in ((it.block_a,it.face_a),(it.block_b,it.face_b)):
            if ref in used:raise ValueError('Повторное владение дочерней гранью.')
            used.add(ref)
    external=[];tags=boundary_tags or {}
    for (parent,face),rows in sides.items():
        for bid,lo,hi in rows:
            if (bid,face) not in used:external.append((bid,face,tags.get((parent,face),f'block_{parent}_{face}')))
    # Allocate node IDs only after the split budget and all interfaces pass.
    ids=[];size=0
    for x,y in child:
        ids.append(np.arange(size,size+x.size).reshape(x.shape));size+=x.size
    parents=np.arange(size)
    def root(k):
        while parents[k]!=k:parents[k]=parents[parents[k]];k=parents[k]
        return k
    for it in interfaces:
        aa=_edge(ids[it.block_a],it.face_a);bb=_edge(ids[it.block_b],it.face_b)
        if it.reversed:bb=bb[::-1]
        for a,b in zip(aa,bb):
            ra,rb=root(a),root(b)
            parents[max(ra,rb)]=min(ra,rb)
    roots=np.array([root(k) for k in range(size)])
    unique,inverse=np.unique(roots,return_inverse=True)
    flat=np.concatenate([np.column_stack((x.ravel(),y.ravel())) for x,y in child])
    points=flat[unique]
    if np.max(np.abs(flat-points[inverse]))>tol:raise ValueError('Накопленная ошибка сшивки узлов превышает допуск.')
    cursor=0;final_ids=[];final_blocks=[]
    for x,y in child:
        node_ids=inverse[cursor:cursor+x.size].reshape(x.shape);cursor+=x.size
        final_ids.append(node_ids);coordinates=points[node_ids]
        final_blocks.append((coordinates[:,:,0],coordinates[:,:,1]))
    _check_quad_jacobians(final_blocks)
    return ConformalExportPlan(tuple(final_blocks),tuple(interfaces),tuple(sources),tuple(external),tuple(final_ids),points)


def export_composite_plot3d(plan,params,filename):
    """Publish split Plot3D and a topology manifest, with rollback on failure.

    The JSON records welded 2-D IDs and extrusion; it is not a STAR macro.
    """
    import json,math,tempfile
    from pathlib import Path
    from types import SimpleNamespace
    from dataclasses import asdict
    from meshbuilder.meshing.mesh_subchannel import export_subchannel_plot3d
    from meshbuilder.starccm.starccm_tmc_export import _publish
    if isinstance(params.nz,bool) or not isinstance(params.nz,int) or params.nz<1 or not math.isfinite(params.z_len) or params.z_len<=0:
        raise ValueError('Неверная высота или число ячеек экструзии.')
    if not len(plan.blocks)==len(plan.sources)==len(plan.node_ids):raise ValueError('Повреждены данные плана экспорта.')
    for (x,y),ids in zip(plan.blocks,plan.node_ids):
        if ids.shape!=x.shape or y.shape!=x.shape or ids.dtype.kind not in 'iu' or ids.min()<0 or ids.max()>=len(plan.points):
            raise ValueError('Неверные глобальные номера узлов.')
        if not np.array_equal(np.stack((x,y),axis=-1),plan.points[ids]):
            raise ValueError('Координаты плана изменились после сшивки узлов.')
    target=Path(filename);metadata=Path(str(target)+'.topology.json')
    if not target.parent.is_dir():raise ValueError('Папка экспорта не существует.')
    if any(p.is_symlink() or (p.exists() and not p.is_file()) for p in (target,metadata)):
        raise ValueError('Целевой путь не является обычным файлом.')
    manifest=dict(schema=1,kind='conformal_split_plot3d',star_setup_ready=False,
        extrusion=dict(cells=params.nz,height_m=params.z_len,node_id_rule='section_id + k * section_node_count'),
        section_node_count=len(plan.points),points_m=plan.points.tolist(),
        physical_faces=[asdict(face) for face in plan.physical_faces],
        source_contacts=[asdict(contact) for contact in plan.source_contacts],
        block_source_ids=list(plan.block_source_ids),
        blocks=[dict(source=list(source),node_ids=ids.tolist()) for source,ids in zip(plan.sources,plan.node_ids)],
        interfaces=[asdict(it) for it in plan.interfaces],
        external_faces=[dict(block=bid,face=face,tag=tag) for bid,face,tag in plan.external_faces])
    with tempfile.TemporaryDirectory(prefix='.composite_export_',dir=target.parent) as tmp:
        xyz=Path(tmp)/'mesh.xyz';meta=Path(tmp)/'topology.json'
        export_subchannel_plot3d(SimpleNamespace(blocks=plan.blocks,params=params,complete=True,diagnostics={}),xyz)
        meta.write_text(json.dumps(manifest,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        _publish({target:xyz,metadata:meta})
