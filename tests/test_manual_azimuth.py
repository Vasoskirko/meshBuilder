"""Manual tangential laws: physical nodes, conformal interfaces and persistence."""
import unittest,tempfile
from dataclasses import replace,asdict
from pathlib import Path
import numpy as np
from meshbuilder.meshing.mesh_core import MeshParams,generate_mesh,GeometryParams,WallLayerParams
from meshbuilder.meshing.mesh_azimuth import nodes,LAWS,FOCI,FIELDS
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model,fill_subchannel_core
from meshbuilder.meshing.mesh_interface_diagnostics import require_star_conformity


class ManualAzimuthTests(unittest.TestCase):
    def params(self,**kwargs):
        return replace(MeshParams(ni=13,nz=1,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=2e-6,layer_growth=1.1),**kwargs)

    def test_distributions_have_endpoints_focus_and_geometric_cell_ratio(self):
        for law in LAWS:
            for focus in FOCI:
                p=self.params(azimuth_law=law,azimuth_focus=focus,azimuth_strength=1.08 if law=='geometric' else 2.)
                u=nodes(p);self.assertEqual((u[0],u[-1]),(0,1));self.assertTrue(np.all(np.diff(u)>0))
                if law=='uniform':np.testing.assert_array_equal(u,np.linspace(0,1,p.ni));continue
                w=np.diff(u)
                if focus=='gap':self.assertGreater(w[0],w[-1])
                if focus=='center':self.assertLess(w[0],w[-1])
                if focus in ('ends','middle'):np.testing.assert_allclose(w,w[::-1],atol=2e-16)
                if law=='geometric' and focus=='center':np.testing.assert_allclose(w[1:]/w[:-1],1.08,rtol=1e-13)
                if law=='geometric' and focus=='gap':np.testing.assert_allclose(w[:-1]/w[1:],1.08,rtol=1e-13)
        for changes in (dict(azimuth_law='bad'),dict(azimuth_focus='bad'),dict(azimuth_strength=float('nan')),dict(azimuth_strength=True),dict(azimuth_law='power',azimuth_strength=.5)):
            with self.assertRaises(ValueError):self.params(**changes).validate()
        with self.assertRaisesRegex(ValueError,'совпадающие узлы'):nodes(self.params(ni=120,azimuth_law='geometric',azimuth_strength=100))

    def test_standalone_mesh_and_workflow_keep_normal_layer_and_change_tangential_steps(self):
        p=self.params();uniform=generate_mesh(p);biased=generate_mesh(replace(p,azimuth_law='geometric',azimuth_strength=1.12))
        np.testing.assert_array_equal(uniform.layer_widths,biased.layer_widths)
        theta=np.linspace(np.pi/6,0,p.ni)
        # The default stays on the original evenly spaced circular arc.
        expected=p.d_rod/2*np.column_stack((np.cos(theta),np.sin(theta)))
        np.testing.assert_allclose(np.stack(uniform.blocks[0],-1)[:,0],expected,atol=2e-18)
        self.assertEqual(len(biased.blocks),12);self.assertGreater(biased.diagnostics['min_jacobian'],0)
        self.assertLess(biased.diagnostics['interface_error'],1e-13)
        x,y=biased.blocks[0];points=np.stack((x,y),-1)
        steps=np.linalg.norm(np.diff(points[:,0],axis=0),axis=1);self.assertGreater(steps[0],steps[-1])
        np.testing.assert_allclose(np.linalg.norm(points[:,0],axis=1),p.d_rod/2,atol=1e-16)
        np.testing.assert_allclose(np.linalg.norm(np.diff(points,axis=1),axis=-1),biased.layer_widths,atol=2e-18)
        geometry=GeometryParams.from_mesh_params(biased.params)
        self.assertEqual(WallLayerParams.from_mesh_params(biased.params).to_mesh_params(geometry).azimuth_strength,1.12)

    def test_mixed_assembly_current_and_curved_topologies_keep_shared_faces(self):
        for partition in ('current','curved'):
            for focus in ('gap','center','ends','middle'):
                m=BundleModel(s_flat=80);m.wall_topology=dict(partition=partition,corner_divisions=2)
                ids=[next(s.sub_id for s in m.subchannels.values() if s.sub_type==kind) for kind in ('interior','peripheral','corner')]
                m.selected_subchannels=set(ids)
                for law in ('geometric','tanh','sinh','power'):
                    with self.subTest(partition=partition,focus=focus,law=law):
                        p=self.params(ni=9,azimuth_law=law,azimuth_focus=focus,azimuth_strength=1.08 if law=='geometric' else 1.4)
                        layer=build_mesh_from_bundle_model(m,p)
                        full=fill_subchannel_core(layer,m,core_mode='fixed_count',core_layers=8)
                        self.assertFalse(full.diagnostics['interface_problems']);require_star_conformity(full)
                        self.assertGreater(full.diagnostics['min_jacobian'],0)
                        from scipy.spatial import cKDTree
                        # Physical export can reorder/split complete blocks. Every
                        # original layer node must still exist in the full mesh.
                        all_nodes=np.concatenate([np.stack(b,-1).reshape(-1,2) for b in full.blocks])
                        wall_nodes=np.concatenate([np.stack(b,-1).reshape(-1,2) for b in layer.blocks])
                        self.assertLess(float(cKDTree(all_nodes).query(wall_nodes)[0].max()),2e-15)

    def test_old_bundle_parameters_default_to_uniform_and_roundtrip_new_values(self):
        from meshbuilder.bundle.bundle_project import params
        old=asdict(self.params())
        for name in FIELDS:old.pop(name)
        self.assertEqual(params(old).azimuth_law,'uniform')
        requested=self.params(azimuth_law='power',azimuth_focus='center',azimuth_strength=1.8)
        self.assertEqual(params(asdict(requested)),requested)
        from meshbuilder.meshing.mesh_io import save_configuration,load_configuration
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'mesh.json';save_configuration(requested,'мм','мкм',file)
            self.assertEqual(load_configuration(file)[0],requested)
        from meshbuilder.meshing.mesh_project import MeshProject,project_to_dict,project_from_dict
        self.assertEqual(project_from_dict(project_to_dict(MeshProject(requested,build_target="layer_only"))).project.params,requested)

    def test_adjacent_mixed_rods_and_plot3d_export_keep_shared_nodes(self):
        m=BundleModel(s_flat=80);m.wall_topology=dict(partition='curved',corner_divisions=2)
        chosen={next(s.sub_id for s in m.subchannels.values() if s.sub_type==kind) for kind in ('interior','peripheral','corner')}
        rods={rid for sid in chosen for rid in m.subchannels[sid].rod_ids}
        chosen|={s.sub_id for s in m.subchannels.values() if len(rods.intersection(s.rod_ids))>=2}
        m.selected_subchannels=chosen
        for rid,kind,diameter in zip(sorted(rods),('guide','instrument'),(10.3,9.7)):
            m.rods[rid].rod_type=kind;m.rods[rid].diameter=diameter
        p=self.params(ni=11,azimuth_law='geometric',azimuth_focus='gap',azimuth_strength=1.1)
        layer=build_mesh_from_bundle_model(m,p);full=fill_subchannel_core(layer,m,core_mode='fixed_count',core_layers=8)
        self.assertFalse(full.diagnostics['interface_problems']);require_star_conformity(full)
        from meshbuilder.meshing.mesh_subchannel import export_subchannel_plot3d
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'graded.xyz';export_subchannel_plot3d(full,file)
            header=file.read_text().splitlines();self.assertEqual(int(header[0]),len(full.blocks))
            self.assertTrue(all('nan' not in row.lower() and 'inf' not in row.lower() for row in header))
