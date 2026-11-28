import os,tempfile,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
from PySide6.QtWidgets import QApplication
from bundle_subchannel_builder import BundleBuilderWindow
from bundle_project import capture_project,save_project,load_project
from starccm_export_dialog import StarCcmExportDialog


class PeripheralGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True)
        w.model.selected_subchannels={next(k for k,s in w.model.subchannels.items() if s.sub_type=='peripheral')}
        w.switch_to_mesh_mode();p=w.peripheral_panel
        p.fields['ni'].setValue(9);p.fields['nj'].setValue(9);p.fields['nz'].setValue(1)
        return w,p
    def build(self,w,p):
        with patch('bundle_peripheral_ui.QMessageBox.warning') as warning:p.build();warning.assert_not_called()
        self.assertTrue(w.can_export_mesh());self.assertEqual(len(w.current_mesh_result.blocks),10)
    def test_build_edit_direct_exports_blocked_rebuild_allowed(self):
        w,p=self.window();self.build(w,p)
        self.assertEqual(w.left_stack.currentIndex(),w._peripheral_page)
        self.assertEqual(w.tabs.currentIndex(),1);self.assertEqual(w.table_blocks.rowCount(),10)
        self.assertTrue(w.ax_mesh.collections);self.assertTrue(w.ax_layers.lines)
        for name in ('height','rod_thickness','shell_growth'):
            self.build(w,p);p.fields[name].setValue(p.fields[name].value()+.01)
            self.assertFalse(w.can_export_mesh());self.assertFalse(p.star_button.isEnabled())
            with patch('bundle_subchannel_builder.QMessageBox.warning'),patch('bundle_subchannel_builder.QFileDialog.getSaveFileName') as chooser:
                w.on_export_plot3d();w.on_export_starccm_dialog();chooser.assert_not_called()
        self.build(w,p);self.assertTrue(p.star_button.isEnabled())
    def test_project_roundtrip_preserves_settings_but_requires_rebuild(self):
        w,p=self.window();p.fields['height'].lineEdit().setText('73,25');p.fields['rod_growth'].setValue(1.15);self.build(w,p)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'периферия.json';save_project(capture_project(w),path);project=load_project(path)
        other=BundleBuilderWindow();self.addCleanup(other.deleteLater);other.apply_bundle_project(project)
        self.assertEqual(other.peripheral_panel.state(),p.state());self.assertFalse(other.can_export_mesh())
        self.assertEqual(other.left_stack.currentIndex(),other._peripheral_page)
        self.build(other,other.peripheral_panel)
    def test_existing_star_dialog_publishes_three_files_and_disables_tdc(self):
        w,p=self.window();self.build(w,p)
        d=StarCcmExportDialog(w,mesh_result=w.current_mesh_result,bundle_model=w.model)
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.tdc_enabled.isEnabled())
        with tempfile.TemporaryDirectory() as tmp:
            macro=Path(tmp)/'my_peripheral.java'
            with patch('starccm_export_dialog.QFileDialog.getSaveFileName',return_value=(str(macro),'')),patch('starccm_export_dialog.QMessageBox.information'),patch('starccm_export_dialog.QMessageBox.critical') as error:
                d.generate_and_save();error.assert_not_called()
            files=list(Path(tmp).iterdir());self.assertEqual(len(files),3)
            self.assertIn('public class my_peripheral ',macro.read_text())
            self.assertTrue(any(str(f).endswith('.topology.json') for f in files))
    def test_geometry_edits_invalidate_and_mixed_selection_still_refused(self):
        w,p=self.window();self.build(w,p)
        w.pitch_spin.setValue(13);self.assertFalse(w.can_export_mesh())
        with patch('bundle_peripheral_ui.QMessageBox.warning') as draft:
            p.build();draft.assert_called_once()
        self.assertFalse(w.can_export_mesh())
        w.on_select_all_subchannels()
        with patch('bundle_subchannel_builder.QMessageBox.warning') as warning:w.switch_to_mesh_mode()
        warning.assert_called_once()
    def test_invalid_saved_settings_do_not_partially_apply(self):
        w,p=self.window();project=capture_project(w);before=w.model
        project=deepcopy(project);project.data['mesh']['peripheral']['ni']=True
        with self.assertRaises(ValueError):w.apply_bundle_project(project)
        self.assertIs(w.model,before)
    def test_yplus_apply_changes_actual_rod_layer_and_invalidates_mesh(self):
        from PySide6.QtWidgets import QDialog
        w,p=self.window();self.build(w,p)
        class Calculator:
            current_fluid_props={};last_yplus_result={}
            def __init__(self,*args,**kwargs):self.target=kwargs['target_field']
            def exec(self):self.target.setValue(1e-6);return QDialog.Accepted
            def deleteLater(self):pass
        state=p.state();expected=.001*sum(state['rod_growth']**k for k in range(state['rod_cells']))
        with patch('yplus_dialog.YPlusDialog',Calculator):p.open_yplus()
        self.assertAlmostEqual(p.fields['rod_thickness'].value(),expected,delta=5e-7)
        self.assertFalse(w.can_export_mesh())
    def test_periodic_automatic_flow_includes_shell_perimeter(self):
        import numpy as np
        from starccm_surface_catalog import surface_catalog
        from starccm_flow_defaults import calculator_mass_flow
        w,p=self.window();self.build(w,p)
        catalog=surface_catalog(w.current_mesh_result,w.model,'by_rod',False)
        perimeter=sum(np.linalg.norm(np.diff(line,axis=0),axis=1).sum() for row in [*catalog['rods'],*catalog['shells']] for line in row['lines'])
        result=calculator_mass_flow(catalog,dict(density=1000.,dyn_vis=.001),dict(reynolds=10000.),'Inlet_s1')
        self.assertAlmostEqual(result,10000*.001*perimeter/4,places=12)

    def test_stale_internal_overrides_can_be_reset_without_losing_peripheral_settings(self):
        w,p=self.window();state=p.state();w.template_configs[999]=w.base_params
        with self.assertRaises(ValueError):capture_project(w)
        p.reset_previous()
        self.assertFalse(w.template_configs);self.assertFalse(w.block_custom_configs)
        self.assertEqual(capture_project(w).data['mesh']['peripheral'],state)
