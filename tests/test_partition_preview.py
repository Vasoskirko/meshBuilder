"""Partition outlines must agree with mesh boundaries without building cells."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from dataclasses import replace
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_partition_preview import outlines
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model


class PartitionPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        for method in ('critical','warning','information'):
            self.enterContext(patch.object(QMessageBox,method))
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        return w

    def test_internal_outlines_match_full_mesh_with_unequal_rods_and_centers(self):
        w=self.window()
        sid=next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior')
        sub=w.model.subchannels[sid]
        for rid,kind,diameter in zip(sub.rod_ids,('fuel','guide','instrument'),(9.1,10.1,10.4)):
            rod=w.model.rods[rid]
            w.model.apply_rod_change((rod.q,rod.r),kind,diameter,delete_clashes=False)
        # Reclassification preserves the physical subchannel identifier.
        w.model.selected_subchannels={sid};w.switch_to_mesh_mode()
        p=replace(w.base_params,ni=49,nj=5,nz=1,law='uniform',mode='shape_count',azimuth_law='uniform')
        for center in ('centroid','equi_clearance'):
            rows=outlines(w.model,center)[0][1]
            mesh=build_mesh_from_bundle_model(w.model,p,center_method=center)
            self.assertEqual(len(rows),6)
            for (arc,opposite),(x,y) in zip(rows,mesh.blocks):
                # Flipped blocks reverse the tangential index, not the geometry.
                expected=np.stack((x,y),axis=-1)
                for edge in (arc,opposite):
                    candidates=(expected[:,0],expected[:,-1],expected[::-1,0],expected[::-1,-1])
                    self.assertTrue(any(np.allclose(edge,c,rtol=1e-10,atol=1e-13) for c in candidates))

    def test_preview_draws_regular_blocks_and_preserves_a_current_mesh(self):
        w=self.window()
        w.model.selected_subchannels={next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior')}
        w.switch_to_mesh_mode();p=w.mesh_subpanel
        self.assertTrue(p.btn_wall_preview.isEnabled())
        p.btn_wall_preview.click()
        self.assertIsNone(w.current_mesh_result)
        self.assertEqual(len(w.ax_mesh.lines),24)
        self.assertIn('6 блоков · без ячеек',w.mesh_console.toPlainText())
        w.base_params=replace(w.base_params,ni=9,nj=5,nz=1,law='uniform',mode='shape_count')
        p.load_active_scope_to_ui();w.on_build_multiblock_mesh()
        result=w.current_mesh_result;artists=tuple(w.ax_mesh.lines)
        self.assertIsNotNone(result)
        p.btn_wall_preview.click()
        self.assertIs(w.current_mesh_result,result)
        self.assertEqual(tuple(w.ax_mesh.lines),artists)
        self.assertIs(p.partition_group.parentWidget(),w.mesh_object_panel)
        self.assertTrue(p.partition_group.isHidden())
        w.btn_partition_settings.click()
        self.assertFalse(p.partition_group.isHidden())
