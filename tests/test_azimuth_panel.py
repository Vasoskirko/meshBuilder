import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest,tempfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_azimuth_ranges import ranges
from meshbuilder.bundle.bundle_project import capture_project,save_project,load_project
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model


class AzimuthPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def window(self):
        for name in ('warning','critical','information','question'):
            self.enterContext(patch.object(QMessageBox,name,return_value=QMessageBox.Yes))
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.model.selected_subchannels={next(sid for sid,s in w.model.subchannels.items() if s.sub_type=='interior')}
        w.switch_to_mesh_mode()
        w.base_params=replace(w.base_params,ni=13,nj=9,nz=1,law='uniform',mode='shape_count')
        w.mesh_subpanel.load_active_scope_to_ui()
        return w,w.mesh_subpanel

    def test_cells_input_and_projects_keep_node_count_contract(self):
        w,p=self.window()
        self.assertEqual(p.fields['ni'].value(),13)
        self.assertEqual(p.fields['ni'].lineEdit().text(),'12')
        self.assertEqual(p.azimuth.law.currentText(),'Равномерный')
        self.assertEqual(p.azimuth.strength.text(),'1')
        self.assertEqual(p.read_params().azimuth_strength,w.base_params.azimuth_strength)
        edit=p.fields['ni'].lineEdit();edit.selectAll();QTest.keyClicks(edit,'16')
        QTest.keyClick(edit,Qt.Key_Return)
        self.assertEqual(w.base_params.ni,17)
        w.on_build_multiblock_mesh()
        self.assertTrue(all(x.shape[0]==17 for x,y in w.current_mesh_result.blocks))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'cells.json';save_project(capture_project(w),path);project=load_project(path)
        other=BundleBuilderWindow();self.addCleanup(other.deleteLater);other.apply_bundle_project(project)
        self.assertEqual(other.base_params.ni,17)
        self.assertEqual(other.mesh_subpanel.fields['ni'].lineEdit().text(),'16')

    def assert_ranges_match(self,w,p):
        expected={}
        res=build_mesh_from_bundle_model(w.model,w.base_params,allow_nonconformal=True,
                                        center_method=p.combo_center_method.currentData())
        for index,(x,y) in enumerate(res.blocks):
            inst=w.instances_lookup[index+1]
            key=w.model.rods[inst.rod_id].rod_type if inst.rod_id>=0 else 'shell'
            j=0 if res.wall_starts[index] else -1
            widths=np.hypot(np.diff(x[:,j]),np.diff(y[:,j]))
            lo,hi=float(widths.min()),float(widths.max())
            if key in expected:lo,hi=min(lo,expected[key][0]),max(hi,expected[key][1])
            expected[key]=(lo,hi)
        actual=ranges(p)
        self.assertEqual(set(actual),set(expected))
        for key in actual:np.testing.assert_allclose(actual[key],expected[key],rtol=2e-11,atol=1e-14)

    def test_internal_ranges_match_mesh_for_rods_and_centers(self):
        w,p=self.window()
        rods=list(w.model.rods.values())
        for rod,kind,diameter in [(rods[0],'guide',10.),(rods[1],'instrument',10.3)]:
            w.model.apply_rod_change((rod.q,rod.r),kind,diameter,delete_clashes=False)
        w.model.selected_subchannels={sid for sid,sub in w.model.subchannels.items() if sub.sub_type in ('interior','guide_sub','instrument_sub')}
        w.switch_to_mesh_mode()
        for center in ('centroid','equi_clearance'):
            p.combo_center_method.setCurrentIndex(p.combo_center_method.findData(center))
            for law in ('uniform','geometric','tanh'):
                w.base_params=replace(w.base_params,azimuth_law=law,azimuth_strength=1.05)
                p.load_active_scope_to_ui();self.assert_ranges_match(w,p)
        self.assertEqual(set(ranges(p)),{'fuel','guide','instrument'})

    def test_wall_ranges_match_actual_primary_edges_for_both_topologies(self):
        w,p=self.window();w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True)
        w.model.selected_subchannels={next(sid for sid,s in w.model.subchannels.items() if s.sub_type==kind) for kind in ('peripheral','corner')}
        for topology in ('current','curved'):
            w.model.wall_topology['partition']=topology;w.switch_to_mesh_mode()
            for law in ('uniform','geometric'):
                w.base_params=replace(w.base_params,ni=13,nj=9,nz=1,law='uniform',mode='shape_count',azimuth_law=law,azimuth_strength=1.05)
                p.load_active_scope_to_ui();self.assert_ranges_match(w,p)
                self.assertIn('На стенке канала:',p.lbl_azimuth_step.text())
                self.assertNotIn('Средний шаг',p.lbl_azimuth_step.text())
