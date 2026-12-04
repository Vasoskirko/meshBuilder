import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import unittest
from dataclasses import replace
from unittest.mock import patch
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import QApplication,QMessageBox,QDialog
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_mesh_selection import items,select_tree,selected_objects
from meshbuilder.bundle.bundle_mesh_reset import MeshResetDialog,apply_action,show_dialog
from meshbuilder.bundle.bundle_block_editor import effective,effective_core
from meshbuilder.bundle.bundle_project import capture_project


class MeshResetSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        for name in ('warning','critical','information','question'):
            self.enterContext(patch.object(QMessageBox,name,return_value=QMessageBox.Yes))
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        regular=[sid for sid,sub in w.model.subchannels.items() if sub.sub_type=='interior']
        w.model.selected_subchannels=set(regular[:2]);w.switch_to_mesh_mode()
        w.base_params=replace(w.base_params,ni=9,nj=9,nz=1)
        w.mesh_subpanel.load_active_scope_to_ui()
        return w,w.mesh_subpanel

    def select(self,p,*objects):
        with QSignalBlocker(p.tree_blocks):
            p.tree_blocks.clearSelection()
            for item in items(p):item.setSelected(item.data(0,Qt.UserRole) in objects)
        select_tree(p)

    def test_right_panel_and_level_aware_type_selection(self):
        w,p=self.window()
        self.assertIs(p.selection_panel.parentWidget(),w.mesh_object_panel)
        self.assertFalse(hasattr(p,'btn_enable_override'))
        self.assertFalse(p.btn_same_kind.isEnabled())
        first=min(w.model.selected_subchannels)
        self.select(p,('subchannel',first));p.btn_same_kind.click()
        self.assertEqual(set(selected_objects(p)),{('subchannel',sid) for sid in w.model.selected_subchannels})
        self.assertEqual(p.selected_block_ids(),list(range(1,13)))
        self.assertTrue(p.normal_group.isEnabled())
        self.select(p,('block',1),('block',2));p.btn_same_kind.click()
        self.assertTrue(all(kind=='block' for kind,ident in selected_objects(p)))
        self.assertEqual(p.selected_block_ids(),list(range(1,13)))

    def test_model_shows_actual_common_values_and_mixed_numbers_and_laws(self):
        w,p=self.window()
        for gid in w.instances_lookup:w.block_custom_configs[gid]=replace(w.base_params,ni=13)
        p.load_active_scope_to_ui()
        self.assertEqual(p.fields['ni'].value(),13)
        self.assertEqual(p.fields['ni'].lineEdit().text(),'12')
        w.block_custom_configs[1]=replace(w.block_custom_configs[1],ni=15,azimuth_law='tanh',azimuth_strength=3)
        p.load_active_scope_to_ui()
        self.assertEqual(p.fields['ni'].lineEdit().text(),'Разные значения')
        self.assertEqual(p.azimuth.law.currentText(),'Разные значения')
        self.assertEqual(p.azimuth.strength.text(),'Разные значения')
        before={gid:effective(p,gid).azimuth_law for gid in w.instances_lookup}
        p.fields['ni'].setValue(17)
        self.assertTrue(all(effective(p,gid).ni==17 for gid in w.instances_lookup))
        self.assertEqual({gid:effective(p,gid).azimuth_law for gid in w.instances_lookup},before)
        p.azimuth.law.setCurrentIndex(p.azimuth.law.findData('geometric'))
        self.assertTrue(all(effective(p,gid).azimuth_law=='geometric' for gid in w.instances_lookup))
        self.assertNotEqual(p.azimuth.law.currentText(),'Разные значения')

    def test_mixed_normal_modes_core_and_save_do_not_copy_anchor(self):
        w,p=self.window()
        w.base_params=replace(w.base_params,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=5e-6)
        w.block_custom_configs[1]=replace(w.base_params,ni=11,local_core_mode='fixed_count',local_core_layers=7)
        w.block_custom_configs[2]=replace(w.base_params,ni=13,local_core_mode='fixed_count',local_core_layers=9)
        p.load_active_scope_to_ui()
        self.assertEqual(p.combo_core_mode.currentText(),'Разные значения')
        self.assertEqual(p.fields['core_layers'].lineEdit().text(),'Разные значения')
        before={gid:effective_core(p,gid) for gid in w.instances_lookup}
        project=capture_project(w)
        self.assertEqual(project.blocks[1].ni,11);self.assertEqual(project.blocks[2].ni,13)
        self.assertEqual({gid:effective_core(p,gid) for gid in w.instances_lookup},before)
        self.assertEqual(project.data['mesh']['core']['mode'],p._global_core_state['local_core_mode'])
        p.fields['core_layers'].setValue(12)
        self.assertEqual(effective_core(p,1)['local_core_layers'],12)
        self.assertEqual(effective_core(p,2)['local_core_layers'],12)
        self.assertEqual(effective_core(p,3)['local_core_mode'],'controlled_growth')
        w.block_custom_configs[2]=replace(w.block_custom_configs[2],law='uniform',mode='shape_count')
        p.load_active_scope_to_ui()
        self.assertEqual(p.law.currentText(),'Разные значения')
        self.assertEqual(p.goal.currentText(),'Разные значения')

    def test_entering_the_anchor_value_still_unifies_a_mixed_model_field(self):
        from PySide6.QtTest import QTest
        w,p=self.window()
        w.block_custom_configs[1]=replace(w.base_params,ni=13,h1=3e-6)
        w.block_custom_configs[2]=replace(w.base_params,ni=15,h1=4e-6)
        p.load_active_scope_to_ui()
        edit=p.fields['ni'].lineEdit();edit.selectAll();QTest.keyClicks(edit,'12')
        p.fields['ni'].editingFinished.emit()
        self.assertTrue(all(effective(p,gid).ni==13 for gid in w.instances_lookup))
        self.assertEqual(effective(p,1).h1,3e-6);self.assertEqual(effective(p,2).h1,4e-6)
        w.block_custom_configs[2]=replace(w.block_custom_configs[2],law='uniform',mode='shape_count')
        p.load_active_scope_to_ui()
        self.assertEqual(p.law.currentText(),'Разные значения')
        p.law.setCurrentIndex(p.law.findData('geometric'))
        self.assertTrue(all(effective(p,gid).law=='geometric' for gid in w.instances_lookup))
        self.assertEqual(effective(p,2).mode,'shape_count')

    def test_remove_blocks_preserves_other_arrays_but_blocks_export_and_rebuilds(self):
        w,p=self.window();w.on_build_multiblock_mesh()
        original=w.current_mesh_result
        self.assertTrue(w.can_export_mesh())
        self.select(p,('block',1),('block',2))
        apply_action(p,'blocks')
        self.assertEqual(set(w._mesh_fragments),set(range(3,13)))
        self.assertIs(w._mesh_fragments[3][0],original.blocks[2][0])
        self.assertIsNone(w.current_mesh_result);self.assertIsNone(w.current_layer_result)
        self.assertFalse(w.can_export_mesh())
        self.assertFalse(p.btn_fill_core.isEnabled());self.assertFalse(p.btn_quality.isEnabled())
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName') as chooser:
            w.on_export_plot3d();w.on_export_starccm_dialog();chooser.assert_not_called()
        self.assertEqual(len(w.model.selected_subchannels),2)
        w.on_build_multiblock_mesh()
        self.assertTrue(w.can_export_mesh());self.assertFalse(w._mesh_fragments)
        self.assertEqual(len(w.current_mesh_result.blocks),12)

    def test_channel_delete_and_fragment_invalidation_and_all_delete(self):
        w,p=self.window();w.on_build_multiblock_mesh()
        sid=min(w.model.selected_subchannels)
        self.select(p,('subchannel',sid));deleted=set(p.selected_block_ids())
        apply_action(p,'subchannels')
        self.assertEqual(set(w._mesh_fragments),set(w.instances_lookup)-deleted)
        gid=min(w._mesh_fragments)
        self.select(p,('block',gid));p.fields['ni'].setValue(11)
        self.assertNotIn(gid,w._mesh_fragments)
        self.assertEqual(len(w._mesh_fragments),5)
        apply_action(p,'all');self.assertFalse(w._mesh_fragments)
        self.assertIsNone(w.current_quality_report);self.assertEqual(len(w.ax_mesh.collections),0)

    def test_dialog_options_cancel_and_defaults_are_distinct_from_deletion(self):
        w,p=self.window()
        for objects,enabled in [((('all',None),),(False,False)),
                                ((('block',1),),(True,False)),
                                ((('subchannel',min(w.model.selected_subchannels)),),(False,True))]:
            self.select(p,*objects)
            dialog=MeshResetDialog(p);self.addCleanup(dialog.deleteLater)
            self.assertEqual(dialog.options['blocks'].isEnabled(),enabled[0])
            self.assertEqual(dialog.options['subchannels'].isEnabled(),enabled[1])
            dialog.show();self.app.processEvents()
            self.assertGreaterEqual(dialog.note.height(),dialog.note.heightForWidth(dialog.note.width()))
            dialog.hide()
        snapshot=capture_project(w).data
        with patch.object(MeshResetDialog,'exec',return_value=QDialog.Rejected):show_dialog(p)
        self.assertEqual(capture_project(w).data,snapshot)
        self.select(p,('block',1));p.fields['ni'].setValue(15)
        height=w.base_params.z_len
        apply_action(p,'defaults')
        self.assertEqual(effective(p,1).ni,w._default_mesh_params.ni)
        self.assertEqual(effective(p,2).ni,9)
        self.assertEqual(w.base_params.z_len,height)
        self.select(p,('all',None));apply_action(p,'defaults')
        self.assertEqual(w.base_params,replace(w._default_mesh_params,pitch=w.model.pitch*1e-3,d_rod=w.model.d_fuel*1e-3))
        self.assertFalse(w.block_custom_configs);self.assertFalse(w.template_configs)
