import os,tempfile,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_project import capture_project,save_project,load_project
from meshbuilder.starccm.starccm_export_dialog import StarCcmExportDialog
from test_local_block_settings import LocalBlockSettingsTests as Helpers


class PeripheralGuiTests(unittest.TestCase):
    select=Helpers.select
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        for name in ('warning','critical','information','question'):
            p=patch.object(QMessageBox,name,return_value=QMessageBox.Yes)
            setattr(self,name,p.start());self.addCleanup(p.stop)
    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True)
        w.model.selected_subchannels={next(k for k,s in w.model.subchannels.items() if s.sub_type=='peripheral')}
        w.switch_to_mesh_mode();p=w.mesh_subpanel
        p.updating=True
        w.base_params=replace(w.base_params,ni=9,nj=9,nz=1,law='uniform',mode='shape_count')
        p.apply_params(w.base_params);p.updating=False;p.refresh_controls()
        return w,p
    def build(self,w):
        w.on_build_multiblock_mesh();self.critical.assert_not_called()
        self.assertTrue(w.can_export_mesh());self.assertEqual(len(w.current_mesh_result.blocks),6)
    def test_common_editor_build_edit_direct_export_guard_and_rebuild(self):
        w,p=self.window();self.build(w)
        self.assertEqual(w.left_stack.currentIndex(),1);self.assertFalse(hasattr(w,'peripheral_panel'))
        self.assertEqual(p.combo_templates.count(),3);self.assertEqual(w.table_blocks.rowCount(),6)
        self.assertIn('На стенке канала',p.lbl_azimuth_step.text());self.assertNotIn('60°',p.lbl_azimuth_step.text())
        p.fields['ni'].setValue(11);self.assertFalse(w.can_export_mesh())
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName') as chooser:
            w.on_export_plot3d();w.on_export_starccm_dialog();chooser.assert_not_called()
        self.build(w);self.assertTrue(w.ax_mesh.collections);self.assertTrue(w.ax_layers.lines)
    def test_project_restores_common_settings_and_requires_rebuild(self):
        w,p=self.window();self.build(w)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'периферия.json';save_project(capture_project(w),path);project=load_project(path)
        other=BundleBuilderWindow();self.addCleanup(other.deleteLater);other.apply_bundle_project(project)
        self.assertEqual(other.base_params,w.base_params);self.assertFalse(other.can_export_mesh())
        self.assertEqual(other.left_stack.currentIndex(),1);self.build(other)
    def test_star_dialog_exports_catalog_and_macro(self):
        w,p=self.window();self.build(w)
        d=StarCcmExportDialog(w,mesh_result=w.current_mesh_result,bundle_model=w.model);self.addCleanup(d.deleteLater)
        self.assertFalse(d.tdc_enabled.isEnabled())
        with tempfile.TemporaryDirectory() as tmp:
            macro=Path(tmp)/'peripheral.java'
            with patch('meshbuilder.starccm.starccm_export_dialog.QFileDialog.getSaveFileName',return_value=(str(macro),'')):
                d.generate_and_save()
            self.critical.assert_not_called();self.assertEqual(len(list(Path(tmp).iterdir())),3)
            self.assertIn('public class peripheral ',macro.read_text())
    def test_local_shell_settings_and_nonconformal_confirmation(self):
        w,p=self.window();self.build(w)
        self.select(p,[3,4]);p.fields['ni'].setValue(13)
        self.assertEqual(w.block_custom_configs[3].ni,13);self.assertEqual(w.block_custom_configs[4].ni,13)
        self.assertEqual(w.base_params.ni,9)
        self.build(w);self.question.assert_called();self.assertTrue(w.current_mesh_result.diagnostics['interface_problems'])
        self.assertFalse(p.btn_export_star.isEnabled())
    def test_common_layer_and_core_edit_retains_layer(self):
        w,p=self.window()
        p.updating=True;w.base_params=replace(w.base_params,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=5e-6,layer_growth=1.2)
        p.apply_params(w.base_params);p.updating=False;p.refresh_controls()
        self.build(w);layer=w.current_layer_result;self.assertIsNotNone(layer)
        p.fields['core_growth'].setValue(1.3)
        self.assertIs(w.current_layer_result,layer);self.assertFalse(w.can_export_mesh())
        w.on_fill_core_clicked();self.critical.assert_not_called();self.assertTrue(w.can_export_mesh())


del Helpers
