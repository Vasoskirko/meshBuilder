import tempfile,unittest
from pathlib import Path
import numpy as np
from meshbuilder.meshing.mesh_topology import BlockInterface
from meshbuilder.meshing.mesh_composite_interfaces import CompositeInterface,InterfacePiece
from meshbuilder.meshing.mesh_composite_export import prepare_composite_export,export_composite_plot3d
from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
from meshbuilder.meshing.mesh_core import MeshParams


def rectangle(xs,ys):return np.meshgrid(np.asarray(xs,dtype=float),np.asarray(ys,dtype=float),indexing='ij')


class CompositeExportTests(unittest.TestCase):
    def example(self):
        blocks=[rectangle(range(7),[-1,0]),rectangle(range(3),[0,1]),rectangle(range(6,1,-1),[1,0]),rectangle(range(7),[-2,-1])]
        ordinary=(BlockInterface(0,'j_min',3,'j_max'),BlockInterface(1,'i_max',2,'i_max',True))
        composite=(CompositeInterface(0,'j_max',(InterfacePiece(1,'j_min',0,2),InterfacePiece(2,'j_max',2,6,True))),)
        return blocks,ordinary,composite

    def test_split_propagates_to_opposite_neighbour_welds_and_removes_internal_boundaries(self):
        blocks,ordinary,composite=self.example()
        tags={(bid,face):'outer' for bid in range(4) for face in ('i_min','i_max','j_min','j_max')}
        tags[0,'j_max']='MUST_NOT_BE_EXTERNAL'
        plan=prepare_composite_export(blocks,ordinary,composite,boundary_tags=tags)
        self.assertEqual(len(plan.blocks),6)
        self.assertEqual(len(plan.points),28)
        self.assertEqual(sum((x.shape[0]-1)*(x.shape[1]-1) for x,y in plan.blocks),18)
        self.assertEqual(sum(len(face_nodes(plan.blocks[bid],face))-1 for bid,face,tag in plan.external_faces),18)
        self.assertTrue(all(tag=='outer' for bid,face,tag in plan.external_faces))
        self.assertEqual(sum(parent==3 for parent,*_ in plan.sources),2)
        for it in plan.interfaces:
            a=face_nodes(plan.blocks[it.block_a],it.face_a)
            b=face_nodes(plan.blocks[it.block_b],it.face_b)
            np.testing.assert_array_equal(a,b[::-1] if it.reversed else b)
        # Source coordinates are preserved; split blocks don't alias the input.
        plan.blocks[0][0][0,0]=123
        self.assertNotEqual(blocks[0][0][0,0],123)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):export_composite_plot3d(plan,MeshParams(),Path(tmp)/'bad.xyz')
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_budgets_and_mismatch_fail_before_export(self):
        blocks,ordinary,composite=self.example()
        for kwargs in ({'max_blocks':5},{'max_nodes':1},{'max_blocks':True}):
            with self.assertRaises(ValueError):prepare_composite_export(blocks,ordinary,composite,**kwargs)
        blocks[1][1][1,0]=.01
        with self.assertRaises(ValueError):prepare_composite_export(blocks,ordinary,composite)

    def test_plot3d_contains_all_split_cells_and_coordinates(self):
        plan=prepare_composite_export(*self.example())
        params=MeshParams(nz=2,z_len=.1)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'split.xyz';export_composite_plot3d(plan,params,path)
            values=np.fromstring(path.read_text(),sep=' ')
        count=int(values[0]);self.assertEqual(count,len(plan.blocks))
        dims=values[1:1+3*count].astype(int).reshape(-1,3)
        position=1+3*count
        for (x,y),(ni,nj,nk) in zip(plan.blocks,dims):
            self.assertEqual((ni,nj,nk),(x.shape[0],x.shape[1],3))
            size=ni*nj*nk
            np.testing.assert_allclose(values[position:position+size],np.tile(x.ravel(order='F'),nk))
            np.testing.assert_allclose(values[position+size:position+2*size],np.tile(y.ravel(order='F'),nk))
            position+=3*size
        self.assertEqual(position,len(values))

    def test_manifest_labels_welded_ids_and_failed_publish_preserves_files(self):
        import json,os
        from unittest.mock import patch
        plan=prepare_composite_export(*self.example())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'split.xyz';metadata=Path(str(path)+'.topology.json')
            export_composite_plot3d(plan,MeshParams(nz=2,z_len=.1),path)
            data=json.loads(metadata.read_text())
            self.assertEqual(data['section_node_count'],28)
            self.assertFalse(data['star_setup_ready'])
            self.assertEqual(len(data['external_faces']),len(plan.external_faces))
            old=path.read_bytes(),metadata.read_bytes()
            real_replace=os.replace
            def fail_metadata(source,target):
                if Path(target)==metadata:raise OSError('simulated metadata publish failure')
                return real_replace(source,target)
            with patch('meshbuilder.starccm.starccm_tmc_export.os.replace',side_effect=fail_metadata):
                with self.assertRaises(OSError):export_composite_plot3d(plan,MeshParams(nz=3,z_len=.2),path)
            self.assertEqual((path.read_bytes(),metadata.read_bytes()),old)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()),sorted([path.name,metadata.name]))

    def test_actual_layered_channels_split_without_internal_boundary_leaks(self):
        from collections import Counter
        from meshbuilder.meshing.mesh_composite_interfaces import match_composite_interface
        from meshbuilder.geometry.peripheral_mesh import build_peripheral_layered_preview
        from meshbuilder.bundle.bundle_geometry import BundleModel
        from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model
        m=BundleModel(s_flat=80);faces=('i_min','i_max','j_min','j_max')
        def edges(blocks):return [(bid,face,face_nodes(block,face)) for bid,block in enumerate(blocks) for face in faces]
        for sub in m.subchannels.values():
            if sub.sub_type!='peripheral':continue
            r1,r2=[m.rods[r] for r in sub.rod_ids];a,b=[np.array([r.x,r.y])*1e-3 for r in (r1,r2)]
            distance=np.linalg.norm(b-a);direction=(b-a)/distance
            half=(distance-(r1.diameter+r2.diameter)*.5e-3)/2
            neighbour=next(k for k,s in m.subchannels.items() if s.sub_type=='interior' and set(sub.rod_ids)<=set(s.rod_ids))
            internal=build_mesh_from_bundle_model(m,MeshParams(ni=17,nj=21,nz=1,law='uniform',mode='shape_count'),selected_sub_ids=[neighbour])
            preview=build_peripheral_layered_preview(m,sub.sub_id,17,17,rod_thickness=half*4/20,
                rod_cells=4,shell_thickness=.0003,hermite=True)
            offset=len(internal.blocks);blocks=internal.blocks+preview
            pairwise=list(internal.interfaces);pe=edges(preview)
            for i,(bid,face,u) in enumerate(pe):
                for cid,cf,v in pe[i+1:]:
                    if bid!=cid and u.shape==v.shape:
                        if np.allclose(u,v,rtol=0,atol=1e-13):pairwise.append(BlockInterface(offset+bid,face,offset+cid,cf))
                        elif np.allclose(u,v[::-1],rtol=0,atol=1e-13):pairwise.append(BlockInterface(offset+bid,face,offset+cid,cf,True))
            composites=[]
            for centre,rod,axis in ((a,r1,direction),(b,r2,-direction)):
                start=centre+rod.diameter*.5e-3*axis;expected=start+np.linspace(0,half,21)[:,None]*axis
                master=next((bid,face) for bid,face,u in edges(internal.blocks) if u.shape==expected.shape and (np.allclose(u,expected,rtol=0,atol=1e-13) or np.allclose(u[::-1],expected,rtol=0,atol=1e-13)))
                candidates=[]
                for bid,face,u in pe:
                    along=(u-start)@axis;perp=u-start-along[:,None]*axis
                    if np.max(np.linalg.norm(perp,axis=1))<1e-12 and along.min()>-1e-12 and along.max()<half+1e-12:candidates.append((offset+bid,face))
                composites.append(match_composite_interface(blocks,*master,candidates,1e-12))
            tags={(bid,face):'outer' for bid in range(len(blocks)) for face in faces}
            for it in pairwise:
                tags[it.block_a,it.face_a]=tags[it.block_b,it.face_b]='INTERNAL'
            for it in composites:
                tags[it.block_a,it.face_a]='INTERNAL'
                for p in it.pieces:tags[p.block_b,p.face_b]='INTERNAL'
            plan=prepare_composite_export(blocks,pairwise,composites,boundary_tags=tags)
            self.assertEqual(sum((x.shape[0]-1)*(x.shape[1]-1) for x,y in plan.blocks),sum((x.shape[0]-1)*(x.shape[1]-1) for x,y in blocks))
            self.assertTrue(all(tag=='outer' for bid,face,tag in plan.external_faces))
            incidence=Counter()
            for ids in plan.node_ids:
                for i in range(ids.shape[0]-1):
                    for j in range(ids.shape[1]-1):
                        ring=[ids[i,j],ids[i+1,j],ids[i+1,j+1],ids[i,j+1]]
                        incidence.update(tuple(sorted((int(a),int(b)))) for a,b in zip(ring,ring[1:]+ring[:1]))
            self.assertTrue(all(count in (1,2) for count in incidence.values()))
            exterior=set()
            for bid,face,tag in plan.external_faces:
                ids=plan.node_ids[bid]
                line={'i_min':ids[0],'i_max':ids[-1],'j_min':ids[:,0],'j_max':ids[:,-1]}[face]
                exterior.update(tuple(sorted((int(a),int(b)))) for a,b in zip(line,line[1:]))
            self.assertEqual(exterior,{edge for edge,count in incidence.items() if count==1})
