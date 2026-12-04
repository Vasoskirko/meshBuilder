import unittest
from dataclasses import replace
import numpy as np
import meshbuilder.meshing.mesh_core as mc
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.bundle.block_classifier import classify_subchannel_blocks
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model,fill_subchannel_core
from meshbuilder.geometry.peripheral_common import peripheral_layout


class PeripheralCommonTests(unittest.TestCase):
    def model(self):
        m=BundleModel(s_flat=80);s=next(s for s in m.subchannels.values() if s.sub_type=='peripheral')
        m.selected_subchannels={s.sub_id};return m,s
    def test_three_mirrored_templates_or_six_asymmetric_templates(self):
        m,s=self.model();templates,instances=classify_subchannel_blocks(m)
        self.assertEqual(len(templates),3)
        self.assertEqual([t.blocks_count for t in templates.values()],[2,2,2])
        for a,b in ((0,5),(1,4),(2,3)):self.assertEqual(instances[a].template_id,instances[b].template_id)
        m.rods[s.rod_ids[0]].diameter=10.3;m.rods[s.rod_ids[0]].rod_type='guide'
        templates,instances=classify_subchannel_blocks(m)
        self.assertEqual(len(templates),6)
        self.assertEqual(sum(t.rod_type=='shell' for t in templates.values()),2)
        result=build_mesh_from_bundle_model(m,mc.MeshParams(ni=11,nj=11,nz=1,law='uniform',mode='shape_count'))
        self.assertTrue(result.complete);self.assertTrue(result.physical_plan)
    def test_each_normal_law_uses_shared_distribution_and_hermite_switch(self):
        m,s=self.model()
        for law in ('uniform','geometric','tanh','sinh','power'):
            for hermite in (False,True):
                p=mc.MeshParams(ni=13,nj=13,nz=1,law=law,mode='shape_count' if law=='uniform' else 'first_count',h1=5e-6,shape=1.2)
                result=build_mesh_from_bundle_model(m,p,hermite_tfi=hermite)
                self.assertTrue(result.complete);self.assertEqual(len(result.interfaces),6)
                for g,widths in zip(result.geom_data,result.all_block_widths):
                    actual,parameter=mc.solve_distribution(g['lengths'],p)
                    expected=g['lengths'][:,None]*mc.fractions(parameter,actual.nj-1,actual)
                    np.testing.assert_allclose(widths,expected,rtol=1e-12,atol=1e-15)
    def test_common_layer_shell_override_and_refill_preserve_wall_nodes(self):
        m,s=self.model();templates,instances=classify_subchannel_blocks(m)
        p=mc.MeshParams(ni=13,nz=1,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=5e-6,layer_growth=1.2)
        shell=replace(p,h1=8e-6,wall_layers=5,layer_growth=1.1)
        overrides={t: shell for t,v in templates.items() if v.rod_type=='shell'}
        layer=build_mesh_from_bundle_model(m,p,template_overrides=overrides,allow_nonconformal=True)
        self.assertFalse(layer.complete)
        for i,widths in enumerate(layer.all_block_widths):
            wall=mc.layer_distribution(shell if i in (2,3) else p)[0]
            np.testing.assert_allclose(widths,np.broadcast_to(wall,widths.shape),atol=1e-15)
        for mode in ('controlled_growth','fixed_count','aspect_alignment'):
            full=fill_subchannel_core(layer,m,core_mode=mode,growth=1.2,max_size=.0003,core_layers=12,allow_nonconformal=True)
            self.assertTrue(full.complete)
            for original,filled in zip(layer.blocks,full.blocks):
                for a,b in zip(original,filled):np.testing.assert_array_equal(a,b[:,:a.shape[1]])
            if mode=='controlled_growth':
                for widths in full.all_block_widths:
                    self.assertGreaterEqual(np.min(np.diff(widths[:,5:],axis=1)),-1e-14)
    def test_geometry_center_independent_of_flow_layers_and_mixed_selection_complete(self):
        m,s=self.model();before=peripheral_layout(m,s.sub_id)[1].copy()
        internal=next(k for k,t in m.subchannels.items() if t.sub_type=='interior' and set(s.rod_ids)<=set(t.rod_ids))
        m.selected_subchannels.add(internal)
        p=mc.MeshParams(ni=13,nz=1,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=5e-6,layer_growth=1.2)
        for h1 in (5e-6,1e-5):
            layer=build_mesh_from_bundle_model(m,replace(p,h1=h1),allow_nonconformal=True)
            full=fill_subchannel_core(layer,m,core_mode='controlled_growth',growth=1.2,max_size=.0003,allow_nonconformal=True)
            self.assertEqual(len(full.blocks),12);self.assertEqual(full.subchannels_count,2)
            self.assertFalse(full.diagnostics['interface_problems']);self.assertTrue(full.physical_plan)
            np.testing.assert_array_equal(peripheral_layout(m,s.sub_id)[1],before)
