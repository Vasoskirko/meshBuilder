import os,tempfile,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_project import capture_project,save_project,load_project
from meshbuilder.bundle.block_classifier import classify_subchannel_blocks
from meshbuilder.starccm.starccm_export_dialog import StarCcmExportDialog
from test_local_block_settings import LocalBlockSettingsTests as Helpers


class CornerGuiTests(unittest.TestCase):
    select=Helpers.select
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        for name in ('warning','critical','information','question'):
            p=patch.object(QMessageBox,name,return_value=QMessageBox.Yes)
            setattr(self,name,p.start());self.addCleanup(p.stop)
    def window(self,ids=(54,)):
        self.warning.reset_mock()
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True)
        w.model.selected_subchannels=set(ids);w.switch_to_mesh_mode()
        self.warning.assert_not_called();self.assertEqual(w.left_stack.currentIndex(),1)
        w.base_params=replace(w.base_params,ni=9,nj=9,nz=1,law='wall_core',mode='layer_first_growth',h1=5e-6,wall_layers=4,layer_growth=1.2)
        w.mesh_subpanel.load_active_scope_to_ui()
        return w,w.mesh_subpanel
    def build(self,w,count):
        w.on_build_multiblock_mesh();self.critical.assert_not_called();self.assertTrue(w.can_export_mesh())
        r=w.current_mesh_result;self.assertEqual(len(r.blocks),count);self.assertFalse(r.diagnostics['interface_problems'])
        self.assertEqual(w.table_blocks.rowCount(),count)
        self.assertEqual(sorted(w.instances_lookup),list(range(1,count+1)))
        return r
    def test_mixed_and_two_corner_one_click_build_layer_edit_export_guard_rebuild(self):
        for ids,count in (((54,55),14),((54,71),16)):
            w,p=self.window(ids);self.build(w,count)
            self.assertNotIn('60°',p.lbl_azimuth_step.text())
            layer=w.current_layer_result;p.fields['core_growth'].setValue(1.2)
            self.assertIs(w.current_layer_result,layer);self.assertFalse(w.can_export_mesh())
            with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName') as chooser:
                w.on_export_plot3d();w.on_export_starccm_dialog();chooser.assert_not_called()
            w.on_fill_core_clicked();self.critical.assert_not_called();self.assertTrue(w.can_export_mesh())
            p.fields['h1'].setValue(6e-6);p.fields['h1'].edited.emit();self.assertIsNone(w.current_layer_result);self.assertFalse(w.can_export_mesh())
            self.build(w,count)
    def test_remainder_local_ni_can_be_edited_and_reset_with_visible_nonconformity(self):
        w,p=self.window();self.build(w,8)
        self.select(p,[7]);p.fields['ni'].setValue(13)
        w.on_build_multiblock_mesh();self.critical.assert_not_called();self.question.assert_called()
        self.assertEqual(w.current_mesh_result.blocks[6][0].shape[0],13)
        self.assertTrue(w.current_mesh_result.diagnostics['interface_problems']);self.assertFalse(p.btn_export_star.isEnabled())
        w.block_custom_configs.clear();p.load_active_scope_to_ui();w.validate_mesh_inputs()
        self.build(w,8)
    def test_template_and_last_block_project_bindings_roundtrip_in_json(self):
        w,p=self.window((54,55))
        templates=classify_subchannel_blocks(w.model)[0]
        for tid,t in templates.items():
            if t.rod_type=='shell':w.template_configs[tid]=replace(w.base_params,wall_layers=5,h1=7e-6)
        w.block_custom_configs[14]=replace(w.base_params,h1=7e-6)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'угловой.json';save_project(capture_project(w),path);project=load_project(path)
        other=BundleBuilderWindow();self.addCleanup(other.deleteLater);other.apply_bundle_project(project)
        self.assertEqual(other.template_configs,w.template_configs);self.assertEqual(other.block_custom_configs,w.block_custom_configs)
        self.assertIsNone(other.current_mesh_result)
        # Reset only the intentionally unmatched last-block layer before conformal build.
        other.block_custom_configs.clear();other.mesh_subpanel.load_active_scope_to_ui()
        self.build(other,14)
    def test_actual_star_dialog_exports_16_zones_and_three_files(self):
        w,p=self.window((54,71));r=self.build(w,16)
        d=StarCcmExportDialog(w,mesh_result=r,bundle_model=w.model);self.addCleanup(d.deleteLater)
        with tempfile.TemporaryDirectory() as tmp:
            macro=Path(tmp)/'corners.java'
            with patch('meshbuilder.starccm.starccm_export_dialog.QFileDialog.getSaveFileName',return_value=(str(macro),'')):d.generate_and_save()
            self.critical.assert_not_called();self.assertTrue(macro.is_file())
            self.assertEqual(len(list(Path(tmp).iterdir())),3)
    def test_excessive_layer_fails_without_publishing_stale_result(self):
        w,p=self.window();self.build(w,8)
        p.fields['h1'].setValue(.01);self.assertFalse(w.can_export_mesh())
        w.on_build_multiblock_mesh();self.critical.assert_called_once()
        self.assertIsNone(w.current_mesh_result);self.assertIsNone(w.current_layer_result)


del Helpers
