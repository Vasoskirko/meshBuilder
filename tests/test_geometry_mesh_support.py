"""A selected wall region must never disappear silently from a CFD mesh."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from unittest.mock import patch
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.meshing.mesh_core import MeshParams
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model
from meshbuilder.geometry.mesh_support import require_supported_mesh


class MeshSupportTests(unittest.TestCase):
    def test_recovered_and_mixed_selection_rejected_before_build(self):
        m=BundleModel(s_flat=80)
        regular=next(k for k,s in m.subchannels.items() if s.sub_type=='interior')
        sid=next(k for k,s in m.subchannels.items() if s.sub_type=='corner')
        m.subchannels[sid].sub_type='recovered'
        for selection in ([sid],[regular,sid]):
            with self.subTest(selection=selection),patch('meshbuilder.meshing.mesh_subchannel.classify_subchannel_blocks') as classify:
                with self.assertRaisesRegex(ValueError,'S'+str(sid)):
                    build_mesh_from_bundle_model(m,MeshParams(),selected_sub_ids=selection)
                classify.assert_not_called()

    def test_stale_id_rejected_and_regular_mesh_unchanged(self):
        m=BundleModel()
        with self.assertRaisesRegex(ValueError,'отсутствует'):require_supported_mesh(m,[99999])
        sid=next(k for k,s in m.subchannels.items() if s.sub_type=='interior')
        result=build_mesh_from_bundle_model(m,MeshParams(ni=8,nj=5,nz=1),selected_sub_ids=[sid])
        self.assertTrue(result.complete)
        self.assertEqual(result.diagnostics['skipped_peripheral'],0)

    def test_gui_select_all_populates_all_supported_block_types(self):
        from PySide6.QtWidgets import QApplication
        from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
        app=QApplication.instance() or QApplication([])
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True);w.on_select_all_subchannels()
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QMessageBox.warning') as warning:w.switch_to_mesh_mode()
        warning.assert_not_called();self.assertEqual(w.left_stack.currentIndex(),1)
        expected=sum(8 if s.sub_type=='corner' else 6 for s in w.model.subchannels.values())
        self.assertEqual(len(w.instances_lookup),expected)
