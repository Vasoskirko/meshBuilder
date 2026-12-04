"""Regressions for first preview, view navigation, controls and parameter provenance."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from dataclasses import replace
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch
import numpy as np
from matplotlib.collections import LineCollection
from PySide6.QtCore import QLocale,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_mesh_reset import remove_mesh
from meshbuilder.bundle.bundle_mesh_selection import items


class MeshInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        for method in ('information','warning','critical','question'):
            self.enterContext(patch.object(QMessageBox,method,return_value=QMessageBox.Yes))
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        regular=[sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior']
        w.model.selected_subchannels=set(regular[:2]);w.switch_to_mesh_mode()
        w.base_params=replace(w.base_params,ni=9,nj=9,nz=1,law='uniform',mode='shape_count')
        w.mesh_subpanel.load_active_scope_to_ui()
        return w,w.mesh_subpanel

    def test_entering_mesh_mode_shows_partition_before_building(self):
        w,p=self.window()
        self.assertIsNone(w.current_mesh_result)
        self.assertGreater(len(w.ax_mesh.lines),0)
        self.assertFalse(w.ax_mesh.axison)
        self.assertIn('без ячеек',w.mesh_console.toPlainText())
        w.combo_detail.setCurrentIndex(1)
        self.assertGreater(len(w.ax_mesh.lines),0)

    def test_ruler_check_does_not_change_font_or_requested_width(self):
        w,p=self.window();w.show();self.addCleanup(w.close);self.app.processEvents()
        button=w.btn_ruler
        before=button.font().bold(),button.sizeHint().width()
        button.setChecked(True);button.ensurePolished();self.app.processEvents()
        self.assertEqual((button.font().bold(),button.sizeHint().width()),before)
        self.assertTrue(w.ruler_active)

    def test_delete_and_rebuild_remove_only_redundant_assignments(self):
        w,p=self.window()
        w.block_custom_configs[1]=replace(w.base_params)
        w.block_custom_configs[2]=replace(w.base_params,h1=4e-6)
        p.load_active_scope_to_ui();w.on_build_multiblock_mesh()
        remove_mesh(w);w.on_build_multiblock_mesh()
        self.assertNotIn(1,w.block_custom_configs)
        self.assertEqual(w.block_custom_configs[2].h1,4e-6)
        states={item.data(0,Qt.UserRole):item.text(1) for item in items(p)}
        self.assertEqual(states['block',1],'Общие')
        self.assertEqual(states['block',2],'Индивидуально')

    def test_navigation_temporarily_simplifies_only_the_view(self):
        w,p=self.window();w.base_params=replace(w.base_params,ni=151,nj=151)
        p.load_active_scope_to_ui();w.on_build_multiblock_mesh()
        result=w.current_mesh_result
        before=[(x.copy(),y.copy()) for x,y in result.blocks]
        visible=lambda:sum(sum(len(seg) for seg in a.get_segments()) for a in w.ax_mesh.collections if isinstance(a,LineCollection) and a.get_visible())
        full_points=visible()
        w.on_mesh_scroll(SimpleNamespace(inaxes=w.ax_mesh,xdata=0.,ydata=0.,button='up'))
        self.assertLess(visible(),full_points//2)
        # Rendering a large mesh can occupy the event loop longer than 250 ms,
        # especially on Windows. Await the actual timer effect with a deadline.
        deadline=time.monotonic()+3
        while w.mesh_navigation.preview is not None and time.monotonic()<deadline:
            QTest.qWait(10)
        self.assertIsNone(w.mesh_navigation.preview)
        self.assertEqual(visible(),full_points)
        self.assertIs(w.current_mesh_result,result)
        for (x,y),(xx,yy) in zip(result.blocks,before):
            np.testing.assert_array_equal(x,xx);np.testing.assert_array_equal(y,yy)
        w.on_mesh_scroll(SimpleNamespace(inaxes=w.ax_mesh,xdata=0.,ydata=0.,button='up'))
        remove_mesh(w)
        self.assertIsNone(w.mesh_navigation.preview)
        self.assertIsNone(w.current_mesh_result)
        self.assertGreater(len(w.ax_mesh.lines),0)

    def test_geometry_controls_accept_both_marks_under_russian_default(self):
        original=QLocale()
        self.addCleanup(QLocale.setDefault,original);QLocale.setDefault(QLocale('ru_RU'))
        w,p=self.window()
        for field in (w.pitch_spin,w.d_fuel_spin,w.d_guide_spin,w.d_inst_spin):
            for text in ('12.75','12,75'):
                field.lineEdit().selectAll();QTest.keyClicks(field.lineEdit(),text)
                QTest.keyClick(field.lineEdit(),Qt.Key_Return)
                self.assertAlmostEqual(field.value(),12.75)
                self.assertIn('.',field.text())
