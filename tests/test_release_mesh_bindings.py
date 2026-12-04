"""Selection renumbering must not transfer settings to another physical block."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from dataclasses import replace
import unittest
from PySide6.QtWidgets import QApplication
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_block_editor import effective


class ReleaseMeshBindingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        regular=[sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior'][:2]
        w.model.selected_subchannels=set(regular);w.switch_to_mesh_mode()
        return w,regular

    def test_selecting_subset_preserves_survivors_not_old_numeric_ids(self):
        w,sids=self.window()
        w.block_custom_configs[1]=replace(w.base_params,h1=8e-6)
        w.block_custom_configs[7]=replace(w.base_params,h1=7e-6)
        w.switch_to_geometry_mode();w.model.selected_subchannels={sids[1]};w.rebuild_view();w.switch_to_mesh_mode()
        self.assertEqual(set(w.block_custom_configs),{1})
        self.assertEqual(w.block_custom_configs[1].h1,7e-6)
        w.model.selected_subchannels=set(sids);w.switch_to_mesh_mode()
        self.assertEqual(set(w.block_custom_configs),{7})
        self.assertEqual(effective(w.mesh_subpanel,1).h1,w.base_params.h1)

    def test_changed_rod_drops_affected_settings_but_preserves_other_blocks(self):
        w,sids=self.window()
        w.block_custom_configs[1]=replace(w.base_params,h1=8e-6)
        w.block_custom_configs[7]=replace(w.base_params,h1=7e-6)
        a,b=[w.model.subchannels[sid] for sid in sids]
        rod=w.model.rods[next(rid for rid in a.rod_ids if rid not in b.rod_ids)]
        w.model.apply_rod_change((rod.q,rod.r),'fuel',rod.diameter+.1,delete_clashes=False)
        w.switch_to_mesh_mode()
        self.assertNotIn(1,w.block_custom_configs)
        self.assertEqual(w.block_custom_configs[7].h1,7e-6)

    def test_template_renumbering_uses_signature_and_repeated_entry_is_stable(self):
        w,sids=self.window();w.s_flat_spin.setValue(80.);w.on_rebuild_geometry(silent=True)
        regular=next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior')
        wall=next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='peripheral')
        w.model.selected_subchannels={regular,wall};w.switch_to_mesh_mode()
        target=next(i for i in w.instances_lookup.values() if i.subchannel_id==wall)
        w.template_configs[target.template_id]=replace(w.base_params,h1=8e-6)
        w.model.selected_subchannels={wall};w.switch_to_mesh_mode()
        self.assertEqual(effective(w.mesh_subpanel,1).h1,8e-6)
        snapshot=dict(w.template_configs);w.switch_to_mesh_mode()
        self.assertEqual(w.template_configs,snapshot)

    def test_save_from_geometry_also_remaps_before_serializing(self):
        from meshbuilder.bundle.bundle_project import capture_project
        w,sids=self.window()
        w.block_custom_configs[1]=replace(w.base_params,h1=8e-6)
        w.block_custom_configs[7]=replace(w.base_params,h1=7e-6)
        w.switch_to_geometry_mode();w.model.selected_subchannels={sids[1]};w.rebuild_view()
        project=capture_project(w)
        self.assertEqual(set(project.blocks),{1})
        self.assertEqual(project.blocks[1].h1,7e-6)
