import os,tempfile,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from dataclasses import replace
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_project import capture_project,save_project,load_project,validate_project,BundleProjectError
from meshbuilder.bundle.block_classifier import classify_subchannel_blocks

class CurvilinearGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        for name in ('warning','critical','information','question'):
            p=patch.object(QMessageBox,name,return_value=QMessageBox.Yes);setattr(self,name,p.start());self.addCleanup(p.stop)
    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater);w.s_flat_spin.setValue(80);w.on_rebuild_geometry(silent=True)
        w.model.selected_subchannels={29,54,55,71};w.switch_to_mesh_mode();p=w.mesh_subpanel
        w.base_params=replace(w.base_params,ni=9,nz=1,law='wall_core',mode='layer_first_growth',h1=5e-6,wall_layers=4,layer_growth=1.2)
        p.load_active_scope_to_ui();return w,p
    def build(self,w):
        w.on_build_multiblock_mesh();self.critical.assert_not_called();self.assertTrue(w.can_export_mesh())
    def blocked(self,w):
        self.assertFalse(w.can_export_mesh());self.assertIsNone(w.current_layer_result)
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName') as choose:
            w.on_export_plot3d();w.on_export_starccm_dialog();choose.assert_not_called()
    def test_build_edit_export_blocked_rebuild_and_scope_switch(self):
        w,p=self.window();self.build(w)
        p.combo_wall_partition.setCurrentIndex(p.combo_wall_partition.findData('curved'));self.blocked(w)
        self.assertIn('без ячеек',w.mesh_console.toPlainText());self.assertEqual(len(w.instances_lookup),28)
        self.build(w);result=w.current_mesh_result
        p.radio_template.setChecked(True);self.assertIs(w.current_mesh_result,result);self.assertTrue(w.can_export_mesh())
        p.spin_corner_divisions.setValue(2);self.blocked(w);self.assertEqual(len(w.instances_lookup),40)
        self.build(w);self.assertEqual(len(w.current_mesh_result.blocks),40)
        p.combo_wall_partition.setCurrentIndex(p.combo_wall_partition.findData('current'));self.blocked(w)
        self.assertFalse(p.spin_corner_divisions.isEnabled());self.build(w);self.assertEqual(len(w.current_mesh_result.blocks),28)
    def test_roundtrip_bindings_old_projects_and_bad_settings(self):
        w,p=self.window();p.combo_wall_partition.setCurrentIndex(1);p.spin_corner_divisions.setValue(3)
        p.radio_block.setChecked(True);p.fields['h1'].setValue(6e-6)
        project=capture_project(w)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'криволинейный.json';save_project(project,path);loaded=load_project(path)
        other,q=self.window();other.apply_bundle_project(loaded)
        self.assertEqual(capture_project(other).data,project.data)
        self.assertEqual(other.model.wall_topology,dict(partition='curved',corner_divisions=3))
        self.assertEqual(q.spin_corner_divisions.value(),3);self.assertEqual(len(other.instances_lookup),52)
        self.assertFalse(other.can_export_mesh())
        for version in (1,2):
            old=deepcopy(project.data);old['version']=version;old['mesh'].pop('wall_topology');old['mesh']['blocks']={};old['mesh']['templates']={};old['view'].update(scope='all',block=None,template=None)
            self.assertEqual(validate_project(old).model.wall_topology,dict(partition='current',corner_divisions=1))
        for bad in (dict(partition='bad',corner_divisions=1),dict(partition='curved',corner_divisions=True),dict(partition='curved',corner_divisions=500)):
            data=deepcopy(project.data);data['mesh']['wall_topology']=bad
            with self.assertRaises(BundleProjectError):validate_project(data)
    def test_topology_change_preserves_internal_override_but_not_wall_bindings(self):
        w,p=self.window();templates,instances=classify_subchannel_blocks(w.model)
        internal=next(i for i in instances if i.subchannel_id==29);wall=next(i for i in instances if i.subchannel_id==54)
        local=replace(w.base_params,h1=7e-6)
        w.block_custom_configs={internal.global_block_id:local,wall.global_block_id:local}
        p.combo_wall_partition.setCurrentIndex(1)
        new=next(i for i in w.instances_lookup.values() if i.subchannel_id==29 and i.block_index==internal.block_index)
        self.assertEqual(w.block_custom_configs,{new.global_block_id:local})
        self.assertIn('переопределения стеночных блоков сброшены',w.mesh_console.toPlainText())

    def test_inactive_topology_does_not_invalidate_internal_or_peripheral_mesh(self):
        w,p=self.window();w.model.selected_subchannels={29};w.switch_to_mesh_mode();self.build(w)
        self.assertFalse(p.combo_wall_partition.isEnabled())
        w.model.wall_topology=dict(partition='curved',corner_divisions=4)
        self.assertTrue(w.can_export_mesh())
        w.model.selected_subchannels={55};w.switch_to_mesh_mode();self.build(w)
        self.assertFalse(p.spin_corner_divisions.isEnabled())
        w.model.wall_topology['corner_divisions']=2
        self.assertTrue(w.can_export_mesh())
