"""Adapter from labelled conformal plans to the existing STAR macro generator."""
from collections import defaultdict
from dataclasses import replace
import numpy as np
from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
from meshbuilder.starccm.starccm_export_geometry import surface_signature
from meshbuilder.starccm.starccm_physical_boundaries import with_physical_boundaries


def as_star_mesh(plan,params,model):
    from meshbuilder.meshing.mesh_subchannel import SubchannelMeshResult
    if not plan.physical_faces or len(plan.block_source_ids)!=len(plan.blocks):
        raise ValueError('Для макроса нужен полный каталог физических поверхностей.')
    parents={}
    for (parent,*_),owner in zip(plan.sources,plan.block_source_ids):
        if parent in parents and parents[parent]!=owner:raise ValueError('Источник родительского блока неоднозначен.')
        parents[parent]=owner
    labelled=with_physical_boundaries(plan,model,[parents[i] for i in range(len(parents))])
    ids=list(dict.fromkeys(labelled.block_source_ids))
    for sid in ids:
        sub=model.subchannels[sid]
        if sub.sub_type not in ('interior','guide_sub','instrument_sub','peripheral','corner'):
            raise ValueError('Этот тип исходной области ещё не поддерживается макросом.')
        polygon=np.asarray(sub.polygon_points)
        vectors=np.roll(polygon,-1,axis=0)-polygon
        turns=vectors[:,0]*np.roll(vectors,-1,axis=0)[:,1]-vectors[:,1]*np.roll(vectors,-1,axis=0)[:,0]
        if not (np.all(turns>=0) or np.all(turns<=0)):raise ValueError('Маска исходной области должна быть выпуклой.')
    result=SubchannelMeshResult(params,list(labelled.blocks),len(ids),labelled.interfaces,{},
        instances_map=[(sid,i,0,i+1) for i,sid in enumerate(labelled.block_source_ids)],physical_plan=labelled)
    prepared_geometry(result,model)
    return result


def _checked_plan(result,model):
    plan=result.physical_plan
    if len(result.blocks)!=len(plan.blocks):raise ValueError('Список блоков изменился после подготовки.')
    for (x,y),ids in zip(result.blocks,plan.node_ids):
        if not np.array_equal(np.stack((x,y),-1),plan.points[ids]):raise ValueError('Координаты изменились после подготовки физических меток.')
    parents={parent:owner for (parent,*_),owner in zip(plan.sources,plan.block_source_ids)}
    return with_physical_boundaries(plan,model,[parents[i] for i in range(len(parents))])


def prepared_groups(result,model):
    plan=_checked_plan(result,model);groups=defaultdict(list)
    for face in [*plan.physical_faces,*[f for c in plan.source_contacts for f in (c.first,c.second)]]:
        groups[face.source_id,face.kind,face.entity_id].append(face_nodes(plan.blocks[face.block],face.face))
    return plan,groups


def prepared_geometry(result,model):
    plan,groups=prepared_groups(result,model);signatures=[];domains=[]
    for number,sid in enumerate(dict.fromkeys(plan.block_source_ids),1):
        polygon=np.asarray(model.subchannels[sid].polygon_points,dtype=float)*1e-3
        area=np.sum(polygon[:,0]*np.roll(polygon[:,1],-1)-polygon[:,1]*np.roll(polygon[:,0],-1))
        if area<0:polygon=polygon[::-1]
        domains.append(dict(number=number,source_id=sid,triangle=polygon,center=np.asarray(model.subchannels[sid].fluid_center)*1e-3))
    physical=defaultdict(list)
    for (sid,kind,entity),lines in groups.items():
        code={'gap':0,'rod':1,'shell':2}[kind]
        for line in lines:signatures.append((code,entity,*surface_signature([line],result.params.z_len)))
        signatures.append((code,entity,*surface_signature(lines,result.params.z_len)))
        if kind!='gap':physical[code,entity].extend(lines)
    # Contiguous walls may merge across source subchannels after Fuse.
    for (code,entity),lines in physical.items():
        remaining=list(lines)
        while remaining:
            connected=[remaining.pop()];changed=True
            while changed:
                changed=False
                for line in remaining[:]:
                    if any(np.min(np.linalg.norm(line[[0,-1],None]-other[None,[0,-1]],axis=2))<1e-10 for other in connected):
                        connected.append(line);remaining=[candidate for candidate in remaining if candidate is not line];changed=True
            signatures.append((code,entity,*surface_signature(connected,result.params.z_len)))
    return signatures,domains


def prepared_surface_catalog(result,model,rod_mode,fuse):
    plan,groups=prepared_groups(result,model);_,domains=prepared_geometry(result,model)
    numbers={d['source_id']:d['number'] for d in domains};neighbors=defaultdict(set);opposite_edges=defaultdict(set)
    for contact in plan.source_contacts:
        for a,b in ((contact.first,contact.second),(contact.second,contact.first)):
            neighbors[a.source_id,a.entity_id].add(b.source_id)
            opposite_edges[a.source_id,a.entity_id,b.source_id].add(b.entity_id)
    rods={};sides=[];shells=[]
    for (sid,kind,entity),lines in groups.items():
        number=numbers[sid]
        if kind=='rod':
            rod_type=model.rods[entity].rod_type;stem={'fuel':'rod','guide':'guide','instrument':'instrument'}[rod_type]
            suffix=f's{number}_R{entity}' if rod_mode=='sectors_60' else (f'R{entity}' if rod_mode=='by_rod' else f's{number}')
            key=stem+'_'+suffix
            row=rods.setdefault(key,dict(id=key,kind=rod_type,sources=[],rod_ids=[],lines=[]))
            if number not in row['sources']:row['sources'].append(number)
            if entity not in row['rod_ids']:row['rod_ids'].append(entity)
            row['lines'].extend(line.tolist() for line in lines)
            continue
        area,cx,cy=surface_signature(lines,result.params.z_len)
        polygon=np.asarray(model.subchannels[sid].polygon_points)*1e-3
        edge=(polygon[(entity+1)%len(polygon)]-polygon[entity]) if kind=='gap' else (np.asarray(model.hex_vertices[(entity+1)%6])-np.asarray(model.hex_vertices[entity]))
        normal=np.array([-edge[1],edge[0]])/np.linalg.norm(edge)
        centre=next(d['center'] for d in domains if d['source_id']==sid)
        if np.dot(normal,np.array([cx,cy])-centre)<0:normal=-normal
        adjacent=neighbors[sid,entity] if kind=='gap' else set()
        if len(adjacent)>1:raise ValueError('Одна сторона имеет несколько соседей; нужна отдельная разбивка каталога.')
        neighbor=next(iter(adjacent),None)
        key=f'Side_s{number}_E{entity}' if kind=='gap' else f'shell_s{number}_W{entity}'
        pair_id=None
        if neighbor is not None:
            opposite=opposite_edges[sid,entity,neighbor]
            if len(opposite)!=1:raise ValueError('Неоднозначное соответствие сторон соседних подканалов.')
            other=next(iter(opposite))
            low,high=(entity,other) if sid<neighbor else (other,entity)
            pair_id=f'S{min(sid,neighbor)}_S{max(sid,neighbor)}_E{low}_E{high}'
        row=dict(id=key,source=number,neighbor=numbers[neighbor] if neighbor is not None else None,pair_id=pair_id,
            area=area*1e-6,center=[cx,cy],normal=normal.tolist(),shared=neighbor is not None,lines=[line.tolist() for line in lines])
        (sides if kind=='gap' else shells).append(row)
    caps=[]
    for source_group in ([list(numbers.values())] if fuse else [[n] for n in numbers.values()]):
        area=0.;moment=np.zeros(2)
        for (x,y),sid in zip(plan.blocks,plan.block_source_ids):
            if numbers[sid] not in source_group:continue
            xx=[x[:-1,:-1],x[1:,:-1],x[1:,1:],x[:-1,1:]];yy=[y[:-1,:-1],y[1:,:-1],y[1:,1:],y[:-1,1:]]
            cells=np.abs(sum(xx[j]*yy[(j+1)%4]-xx[(j+1)%4]*yy[j] for j in range(4)))*.5
            area+=cells.sum();moment+=np.array([(cells*sum(xx)/4).sum(),(cells*sum(yy)/4).sum()])
        if not np.isfinite(area) or area<=0:
            raise ValueError(f'Некорректная площадь построенной сетки для подканалов {source_group}.')
        for role in ('Inlet','Outlet'):
            caps.append(dict(id=role if fuse else f'{role}_s{source_group[0]}',role=role,sources=source_group,
                area=float(area),center=(moment/area).tolist(),normal=[0,0,-1 if role=='Inlet' else 1],shared=False))
    from meshbuilder.starccm.starccm_export_geometry import nominal_sections
    return dict(nominal_sections=nominal_sections(result,model,domains),
                domains=[dict(number=d['number'],triangle=d['triangle'].tolist(),rods=[dict(center=[model.rods[r].x*1e-3,model.rods[r].y*1e-3],radius=model.rods[r].diameter*.5e-3) for r in model.subchannels[d['source_id']].rod_ids]) for d in domains],
                rods=list(rods.values()),sides=sides,shells=shells,endcaps=caps,fused=fuse)


def write_prepared_star_bundle(directory,xyz_name,plan,params,model,fluid_props=None,yplus_data=None,options=None):
    """Publish matching coordinates, physical topology and the canonical macro.

    Generation is validated locally; real STAR runtime verification is separate.
    This API does not enable unsupported geometry selection in the GUI.
    """
    import json,tempfile
    from pathlib import Path
    from meshbuilder.meshing.mesh_composite_export import export_composite_plot3d
    from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
    from meshbuilder.starccm.starccm_tmc_export import _publish
    directory=Path(directory)
    if not isinstance(xyz_name,str) or Path(xyz_name).name!=xyz_name or '/' in xyz_name or '\\' in xyz_name or not xyz_name.lower().endswith('.xyz'):
        raise ValueError('Укажите только имя файла с расширением .xyz.')
    if not directory.is_dir():raise ValueError('Папка экспорта не существует.')
    names=(xyz_name,xyz_name+'.topology.json','setup_starccm_subchannels.java')
    targets=[directory/name for name in names]
    if any(path.is_symlink() or (path.exists() and not path.is_file()) for path in targets):raise ValueError('Целевой путь не является обычным файлом.')
    result=as_star_mesh(plan,params,model)
    code=generate_starccm_java_macro(xyz_name,result,model,fluid_props or {},yplus_data or {},options or {})
    with tempfile.TemporaryDirectory(prefix='.prepared_star_',dir=directory) as tmp:
        staged=[Path(tmp)/name for name in names]
        export_composite_plot3d(result.physical_plan,params,staged[0])
        metadata=json.loads(staged[1].read_text(encoding='utf-8'))
        metadata.update(star_setup_ready=True,star_runtime_verified=False,macro=names[2])
        staged[1].write_text(json.dumps(metadata,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        staged[2].write_text(code,encoding='utf-8')
        _publish(dict(zip(targets,staged)))
    return tuple(targets)
