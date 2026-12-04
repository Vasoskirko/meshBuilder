import unittest
from dataclasses import replace
import numpy as np
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.geometry.peripheral_mesh import build_peripheral_layered_preview
from meshbuilder.meshing.mesh_composite_export import prepare_composite_export
from meshbuilder.meshing.mesh_topology import BlockInterface
from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
from meshbuilder.starccm.starccm_physical_boundaries import with_physical_boundaries

FACES=('i_min','i_max','j_min','j_max')


def preview_plan(model,sid):
    blocks=build_peripheral_layered_preview(model,sid,33,25,rod_thickness=.0002,rod_cells=4,
        shell_thickness=.0003,shell_cells=5,hermite=True)
    edges=[(bid,face,face_nodes(block,face)) for bid,block in enumerate(blocks) for face in FACES]
    interfaces=[]
    for i,(a,fa,u) in enumerate(edges):
        for b,fb,v in edges[i+1:]:
            if a!=b and u.shape==v.shape:
                if np.allclose(u,v,rtol=0,atol=1e-13):interfaces.append(BlockInterface(a,fa,b,fb))
                elif np.allclose(u,v[::-1],rtol=0,atol=1e-13):interfaces.append(BlockInterface(a,fa,b,fb,True))
    return prepare_composite_export(blocks,interfaces,()),[sid]*len(blocks)


class PhysicalBoundaryTests(unittest.TestCase):
    def test_layered_peripheral_faces_on_all_six_walls(self):
        model=BundleModel(s_flat=80)
        for sid,sub in model.subchannels.items():
            if sub.sub_type!='peripheral':continue
            plan,owners=preview_plan(model,sid)
            labelled=with_physical_boundaries(plan,model,owners)
            self.assertEqual({f.kind for f in labelled.physical_faces},{'rod','shell','gap'})
            self.assertEqual({f.entity_id for f in labelled.physical_faces if f.kind=='rod'},set(sub.rod_ids))
            self.assertEqual({f.entity_id for f in labelled.physical_faces if f.kind=='shell'},{sub.wall_side})
            self.assertFalse(labelled.source_contacts)
            wet=sum(np.linalg.norm(np.diff(face_nodes(plan.blocks[f.block],f.face),axis=0),axis=1).sum()*1e3 for f in labelled.physical_faces if f.kind!='gap')
            self.assertLess(abs(wet-sub.p_wet_mm)/sub.p_wet_mm,1e-4)
            # Core blocks have no physical rod faces, even though their j_min is curved.
            self.assertFalse(any(f.block<4 and f.kind=='rod' for f in labelled.physical_faces))
            self.assertTrue(all(tag.startswith(('rod_','shell_','Side_')) for bid,face,tag in labelled.external_faces))

    def test_wrong_ownership_and_unstitched_core_face_are_rejected(self):
        model=BundleModel(s_flat=80);sid=next(k for k,s in model.subchannels.items() if s.sub_type=='peripheral')
        plan,owners=preview_plan(model,sid)
        with self.assertRaises(ValueError):with_physical_boundaries(plan,model,owners[:-1])
        interior=next(k for k,s in model.subchannels.items() if s.sub_type=='interior')
        with self.assertRaises(ValueError):with_physical_boundaries(plan,model,[interior]*len(owners))
        it=next(it for it in plan.interfaces if it.face_a=='j_min' or it.face_b=='j_min')
        broken=replace(plan,interfaces=tuple(i for i in plan.interfaces if i!=it),
            external_faces=plan.external_faces+((it.block_a,it.face_a,'fake'),(it.block_b,it.face_b,'fake')))
        with self.assertRaises(ValueError):with_physical_boundaries(broken,model,owners)

    def test_cross_source_contacts_stay_separate_from_physical_external_walls(self):
        import json,tempfile
        from pathlib import Path
        from meshbuilder.meshing.mesh_core import MeshParams
        from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model
        from meshbuilder.meshing.mesh_composite_export import export_composite_plot3d
        model=BundleModel()
        interior=[k for k,s in model.subchannels.items() if s.sub_type=='interior']
        first=interior[0];second=next(k for k in interior[1:] if len(set(model.subchannels[first].rod_ids)&set(model.subchannels[k].rod_ids))==2)
        result=build_mesh_from_bundle_model(model,MeshParams(ni=8,nj=7,nz=1),selected_sub_ids=[first,second])
        plan=prepare_composite_export(result.blocks,result.interfaces,())
        labelled=with_physical_boundaries(plan,model,[row[0] for row in result.instances_map])
        self.assertEqual(len(labelled.source_contacts),2)
        external={(f.block,f.face) for f in labelled.physical_faces}
        for contact in labelled.source_contacts:
            self.assertEqual({contact.first.source_id,contact.second.source_id},{first,second})
            self.assertEqual((contact.first.kind,contact.second.kind),('gap','gap'))
            self.assertNotIn((contact.first.block,contact.first.face),external)
            self.assertNotIn((contact.second.block,contact.second.face),external)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'labelled.xyz';export_composite_plot3d(labelled,result.params,path)
            data=json.loads(Path(str(path)+'.topology.json').read_text())
        self.assertEqual(len(data['source_contacts']),2)
        self.assertEqual(len(data['physical_faces']),len(labelled.external_faces))
        self.assertEqual(set(data['block_source_ids']),{first,second})
        self.assertFalse(data['star_setup_ready'])

    def test_unequal_guide_diameter_uses_actual_circle_and_type(self):
        model=BundleModel(s_flat=80);sid=next(k for k,s in model.subchannels.items() if s.sub_type=='peripheral')
        sub=model.subchannels[sid];rid=sub.rod_ids[0]
        model.rods[rid].diameter=10.3;model.rods[rid].rod_type='guide';model.calc_hydraulics(sub)
        plan,owners=preview_plan(model,sid)
        labelled=with_physical_boundaries(plan,model,owners)
        self.assertEqual({f.rod_type for f in labelled.physical_faces if f.kind=='rod'},{'fuel','guide'})
        self.assertTrue(all(f.entity_id==rid for f in labelled.physical_faces if f.rod_type=='guide'))
