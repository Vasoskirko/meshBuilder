"""Geometry controls stay accessible without mixing assembly and selection data."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from unittest.mock import patch
import unittest
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow


class GeometryWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        for name in ('warning','critical','information','question'):
            self.enterContext(patch.object(QMessageBox,name,return_value=QMessageBox.Yes))
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.resize(1440,880);w.show();self.addCleanup(w.close);self.app.processEvents()
        return w

    def test_controls_flank_canvas_and_actions_stay_outside_scroll(self):
        w=self.window()
        regular=[sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior']
        w.model.selected_subchannels=set(regular[:2]);w.rebuild_view();self.app.processEvents()
        canvas=w.canvas.mapTo(w,w.canvas.rect().topLeft())
        right=w.geometry_selection_group.mapTo(w,w.geometry_selection_group.rect().topLeft())
        left=w.geometry_parameters.mapTo(w,w.geometry_parameters.rect().topRight())
        self.assertLess(left.x(),canvas.x())
        self.assertGreater(right.x(),w.canvas.mapTo(w,w.canvas.rect().topRight()).x())
        self.assertFalse(w.scroll_geom.isAncestorOf(w.geometry_action_panel))
        for button in (w.btn_geometry_open,w.btn_geometry_save,w.btn_goto_mesh):
            self.assertTrue(button.isVisible())
            point=button.mapTo(w,button.rect().bottomRight())
            self.assertLessEqual(point.y(),w.height());self.assertLessEqual(point.x(),w.width())
        total=w.model.get_total_assembly_summary()['total_a_fluid_mm2']
        selected=w.model.get_selection_summary()['total_a_fluid_mm2']
        self.assertNotEqual(total,selected)
        self.assertIn(f'{total:.2f}',w.summary_text.text())
        self.assertIn(f'{selected:.2f}',w.selection_summary.text())
        self.assertNotIn(f'{selected:.2f}',w.summary_text.text())
        w.geometry_diagnostics_toggle.click();self.app.processEvents()
        self.assertTrue(w.geometry_status.isVisible())
        self.assertTrue(w.btn_goto_mesh.isEnabled())
        self.assertFalse(w.btn_restore_rods.isVisible())
        rod=next(iter(w.model.rods.values()));count=len(w.model.rods)
        w.handle_unified_click(rod.x,rod.y);w.on_delete_rod_manually();self.app.processEvents()
        self.assertTrue(w.btn_restore_rods.isVisible())
        w.btn_restore_rods.click();self.app.processEvents()
        self.assertEqual(len(w.model.rods),count)
        self.assertFalse(w.btn_restore_rods.isVisible())

    def test_display_and_workspace_switch_preserve_geometry(self):
        w=self.window();before=w.model.export_dict()
        w.geometry_rod_labels.setChecked(False);w.canvas.draw()
        self.assertFalse(any(t.get_visible() and t.get_text().startswith('R') for t in w.ax.texts))
        w.geometry_rod_labels.setChecked(True);w.canvas.draw()
        self.assertTrue(any(t.get_visible() and t.get_text().startswith('R') for t in w.ax.texts))
        self.assertEqual(w.model.export_dict(),before)
        self.assertFalse(w.btn_goto_mesh.isEnabled())
        sid=next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior')
        w.model.selected_subchannels={sid};w.rebuild_view();state=w.model.export_dict()
        w.switch_to_mesh_mode();self.app.processEvents()
        self.assertIs(w.right_stack.currentWidget(),w.mesh_object_panel)
        self.assertTrue(w.mesh_subpanel.tree_blocks.isVisible())
        w.switch_to_geometry_mode();self.app.processEvents()
        self.assertIs(w.right_stack.currentWidget(),w.geometry_details_scroll)
        self.assertTrue(w.inspect_group.isVisible());self.assertFalse(w.mesh_subpanel.tree_blocks.isVisible())
        self.assertEqual(w.model.export_dict(),state)
