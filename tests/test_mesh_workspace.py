"""Interaction checks for the frameless mesh canvas and its shared panels."""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from unittest.mock import patch
from dataclasses import replace
import numpy as np
from matplotlib.backend_bases import MouseEvent
from PySide6.QtWidgets import QApplication, QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow


class MeshWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        for method in ('critical', 'warning', 'information'):
            self.enterContext(patch.object(QMessageBox, method))
        self.window = w = BundleBuilderWindow()
        self.addCleanup(w.deleteLater)
        sid = next(sid for sid, sub in w.model.subchannels.items() if sub.sub_type == 'interior')
        w.model.selected_subchannels = {sid}
        w.switch_to_mesh_mode()
        w.base_params = replace(w.base_params, ni=9, nj=9, nz=1)
        w.mesh_subpanel.load_active_scope_to_ui()
        w.on_build_multiblock_mesh()
        self.assertIsNotNone(w.current_mesh_result)
        w.resize(1440, 980)
        w.show()
        self.addCleanup(w.close)
        self.app.processEvents()
        w.canvas_mesh.draw()

    def event(self, name, x, y, button):
        canvas = self.window.canvas_mesh
        event = MouseEvent(name, canvas, x, y, button=button)
        canvas.callbacks.process(name, event)
        return event

    def test_drag_and_zoom_at_canvas_edge_keep_selection_and_ruler(self):
        w = self.window
        ax = w.ax_mesh
        self.assertFalse(ax.axison)
        self.assertEqual(ax.get_title(), '')
        bounds = ax.get_window_extent()
        # This used to lie outside the subplot, so navigation did not work here.
        x, y = bounds.x0 + 5, bounds.y0 + 5
        before = np.array([ax.get_xlim(), ax.get_ylim()])
        selected = w.mesh_subpanel.selected_block_ids()
        w.btn_ruler.setChecked(True)
        w.ruler_p1 = (0., 0.)
        self.event('button_press_event', x, y, 2)
        self.event('motion_notify_event', x + 40, y + 30, 2)
        after = np.array([ax.get_xlim(), ax.get_ylim()])
        self.assertFalse(np.allclose(before, after))
        np.testing.assert_allclose(np.diff(before), np.diff(after))
        self.assertEqual(selected, w.mesh_subpanel.selected_block_ids())
        self.assertEqual(w.ruler_p1, (0., 0.))
        self.assertIsNone(w.ruler_line)
        # Releasing outside the axes must still end the drag.
        self.event('button_release_event', -10, -10, 2)
        self.event('motion_notify_event', x + 80, y + 60, None)
        np.testing.assert_allclose(after, [ax.get_xlim(), ax.get_ylim()])
        w.btn_ruler.setChecked(False)
        self.event('scroll_event', x, y, 'up')
        self.assertLess(np.diff(ax.get_xlim())[0], np.diff(after[0])[0])

    def test_panels_switch_without_losing_tree_and_redraw_keeps_view(self):
        w = self.window
        tree = w.mesh_subpanel.tree_blocks
        parent = tree.parentWidget()
        self.assertGreater(tree.topLevelItemCount(), 0)
        self.assertTrue(parent.isVisible())
        self.assertTrue(w.mesh_console_panel.isVisible())
        self.assertGreater(parent.mapTo(w, parent.rect().topLeft()).x(),
                           w.canvas_mesh.mapTo(w, w.canvas_mesh.rect().topRight()).x())
        w.ax_mesh.set_xlim(-4, 4)
        w.canvas_mesh.draw()
        before = (w.ax_mesh.get_xlim(), w.ax_mesh.get_ylim())
        w.redraw_mesh_views()
        w.canvas_mesh.draw()
        np.testing.assert_allclose(before, [w.ax_mesh.get_xlim(), w.ax_mesh.get_ylim()])
        self.assertFalse(w.ax_mesh.axison)
        w.switch_to_geometry_mode()
        self.assertFalse(parent.isVisible())
        self.assertFalse(w.mesh_console_panel.isVisible())
        w.tabs.setCurrentIndex(1)
        self.assertTrue(parent.isVisible())
        self.assertTrue(w.mesh_console_panel.isVisible())
        self.assertIs(tree, w.mesh_subpanel.tree_blocks)
