import os,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from meshbuilder.geometry.rendering import SectionScene
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow


class GeometryRenderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.resize(1500,1050);w.show();self.app.processEvents()
        w.s_flat_spin.setValue(235.1);w.on_rebuild_geometry(silent=True)
        self.app.processEvents();w.canvas.draw()
        return w
    def test_full_assembly_is_batched_without_omitting_geometry(self):
        w=self.window()
        self.assertEqual(len(w.model.rods),331);self.assertEqual(len(w.model.subchannels),660)
        self.assertEqual(len(w.ax.patches),0);self.assertLessEqual(len(w.ax.collections),4)
        self.assertEqual(sum(len(c.get_paths()) for c in w.ax.collections),992)
        self.assertLess(sum(t.get_visible() for t in w.ax.texts),30)
        w.on_select_all_subchannels();w.canvas.draw()
        self.assertEqual(len(w.model.selected_subchannels),660)
        self.assertEqual(sum(len(c.get_paths()) for c in w.ax.collections),992)
    def test_zoom_restores_readable_labels_pan_and_toolbar_limits_do_not_rebuild(self):
        w=self.window();before=w.model.export_dict();actors=tuple(map(id,w.ax.texts))
        rod=w.model.rods[w.model.coord_to_rod_id[(0,0)]]
        label=next(t for t in w.ax.texts if t.get_text()==f'R{rod.rod_id}')
        self.assertFalse(label.get_visible())
        with patch.object(w,'rebuild_view') as rebuild,patch.object(w.model,'get_geometry_diagnostics') as diagnostic:
            event=SimpleNamespace(inaxes=w.ax,xdata=rod.x,ydata=rod.y,button='up')
            for _ in range(7):w.on_mouse_scroll(event)
            self.assertTrue(label.get_visible())
            w.on_mouse_press(SimpleNamespace(inaxes=w.ax,button=3,x=200,y=200))
            w.on_mouse_motion(SimpleNamespace(x=215,y=210));w.on_mouse_release(SimpleNamespace(button=3))
            self.assertIsNone(w._pan_start)
            # Native toolbar also changes axes limits rather than using our wheel handler.
            w.ax.set_xlim(70,90);w.ax.set_ylim(70,90)
            self.assertFalse(label.get_visible())
            rebuild.assert_not_called();diagnostic.assert_not_called()
        self.assertEqual(actors,tuple(map(id,w.ax.texts)));self.assertEqual(before,w.model.export_dict())
        w.on_fit_view();self.assertFalse(label.get_visible())
    def test_selected_rod_and_tube_labels_remain_visible_and_hit_testing_works(self):
        w=self.window();rid=w.model.coord_to_rod_id[(0,0)];rod=w.model.rods[rid]
        w.handle_unified_click(rod.x,rod.y)
        self.assertEqual(w.model.active_rod_id,rid)
        self.assertTrue(next(t for t in w.ax.texts if t.get_text()==f'R{rid}').get_visible())
        w.model.apply_rod_change((0,0),'guide',10.)
        w.model.deselect_rod();w.rebuild_view()
        self.assertTrue(next(t for t in w.ax.texts if t.get_text()==f'R{rid}\nНК').get_visible())
    def test_patch_transform_style_and_label_resize_are_preserved(self):
        fig=Figure(figsize=(6,4),dpi=100);ax=fig.add_subplot();ax.set_xlim(0,100);ax.set_ylim(0,100)
        scene=SectionScene(ax);circle=Circle((20,30),4,facecolor='red',edgecolor='blue',linewidth=2,linestyle='--',zorder=5)
        scene.patch(circle);label=scene.label(20,30,'R1',span_mm=8,min_pixels=40);scene.finish()
        bounds=ax.collections[0].get_paths()[0].get_extents()
        np.testing.assert_allclose(bounds.extents,[16,26,24,34],atol=1e-12)
        np.testing.assert_allclose(ax.collections[0].get_facecolor()[0],[1,0,0,1])
        self.assertEqual(ax.collections[0].get_zorder(),5);self.assertFalse(label.get_visible())
        # A high-DPI display enlarges both geometry and font pixels: it must not
        # reveal tiny labels simply because Windows scaling is 200%.
        fig.set_dpi(200);scene.update_labels();self.assertFalse(label.get_visible())
        fig.set_size_inches(20,20);scene.update_labels();self.assertTrue(label.get_visible())
        scene.disconnect();self.assertFalse(scene.connections)
