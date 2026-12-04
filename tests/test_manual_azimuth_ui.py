"""User-controlled angular laws persist in global/template/block mesh settings."""
import tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import QApplication,QMessageBox
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.meshing.mesh_core import MeshParams
from meshbuilder.bundle.bundle_project import capture_project,save_project,load_project


class ManualAzimuthUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.model=BundleModel();w.model.selected_subchannels={next(s.sub_id for s in w.model.subchannels.values() if s.sub_type=='interior')}
        w.switch_to_mesh_mode();w.base_params=MeshParams(ni=9,nj=9,nz=1)
        w.mesh_subpanel.load_active_scope_to_ui();return w

    def select(self,p,ids):
        with QSignalBlocker(p.tree_blocks):
            p.tree_blocks.clearSelection()
            for item in p.tree_blocks.findItems('',Qt.MatchContains|Qt.MatchRecursive,0):
                value=item.data(0,Qt.UserRole)
                if value and value[0]=='block':item.setSelected(value[1] in ids)
        from meshbuilder.bundle.bundle_block_editor import selected
        selected(p)

    def test_global_template_and_batch_edits_roundtrip_without_changing_normal_law(self):
        w=self.window();p=w.mesh_subpanel
        p.azimuth.law.setCurrentIndex(p.azimuth.law.findData('geometric'));p.azimuth.strength.setValue(1.08);p.azimuth.strength.editingFinished.emit()
        self.assertEqual(w.base_params.azimuth_law,'geometric');self.assertEqual(w.base_params.azimuth_strength,1.08)
        self.assertEqual(w.base_params.nj,9);self.assertEqual(w.base_params.h1,MeshParams().h1)
        p.radio_template.setChecked(True);tid=p.combo_templates.currentData()
        p.azimuth.focus.setCurrentIndex(p.azimuth.focus.findData('center'))
        self.assertEqual(w.template_configs[tid].azimuth_focus,'center');self.assertEqual(w.base_params.azimuth_focus,'gap')
        self.select(p,[1]);p.azimuth.strength.setValue(1.12);p.azimuth.strength.editingFinished.emit()
        self.assertEqual(w.block_custom_configs[1].azimuth_strength,1.12)
        other=replace(w.base_params,azimuth_strength=1.2,h1=9e-6)
        w.block_custom_configs[2]=other;self.select(p,[1,2]);p.azimuth.strength.setValue(1.15);p.azimuth.strength.editingFinished.emit()
        self.assertEqual([w.block_custom_configs[k].azimuth_strength for k in (1,2)],[1.15,1.15])
        self.assertEqual(w.block_custom_configs[2].h1,9e-6)
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'bundle.json';save_project(capture_project(w),file);project=load_project(file)
        restored=self.window();restored.apply_bundle_project(project)
        self.assertEqual(restored.base_params.azimuth_law,'geometric')
        self.assertEqual(restored.block_custom_configs[2].azimuth_strength,1.15)
        self.assertEqual(restored.template_configs[tid].azimuth_focus,'center')
        old=capture_project(w).data
        from meshbuilder.meshing.mesh_azimuth import FIELDS
        rows=[old['mesh']['base']]+[r['params'] for part in ('templates','blocks') for r in old['mesh'][part].values()]
        for row in rows:
            for name in FIELDS:row.pop(name)
        from meshbuilder.bundle.bundle_project import validate_project
        legacy=validate_project(old)
        self.assertTrue(all(v.azimuth_law=='uniform' for v in [legacy.base,*legacy.templates.values(),*legacy.blocks.values()]))

    def test_edit_invalidates_mesh_and_incompatible_local_law_blocks_star(self):
        w=self.window();p=w.mesh_subpanel
        with patch.object(QMessageBox,'critical') as critical,patch.object(QMessageBox,'information'):
            w.on_build_multiblock_mesh();critical.assert_not_called()
        self.assertTrue(w.can_export_mesh())
        p.azimuth.law.setCurrentIndex(p.azimuth.law.findData('geometric'))
        self.assertFalse(w.can_export_mesh())
        with patch.object(QMessageBox,'critical') as critical,patch.object(QMessageBox,'information'):
            w.on_build_multiblock_mesh();critical.assert_not_called()
        self.assertTrue(w.can_export_mesh())
        p.azimuth.strength.setText('bad');p.azimuth.strength.edited.emit()
        self.assertFalse(w.can_export_mesh())
        p.azimuth.strength.setValue(w.base_params.azimuth_strength);p.azimuth.strength.edited.emit()
        from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model
        from meshbuilder.meshing.mesh_interface_diagnostics import require_star_conformity
        result=build_mesh_from_bundle_model(w.model,w.base_params,block_custom_overrides={1:replace(w.base_params,azimuth_strength=1.12)},allow_nonconformal=True)
        self.assertTrue(result.diagnostics['interface_problems'])
        with self.assertRaises(ValueError):require_star_conformity(result)

    def test_standalone_editor_preserves_manual_distribution_and_legacy_project(self):
        from meshbuilder.ui.mesh_gui import MeshWindow
        from meshbuilder.meshing.mesh_project import MeshProject,project_to_dict,project_from_dict
        w=MeshWindow();self.addCleanup(w.deleteLater)
        p=MeshParams(ni=9,nz=1,law='wall_core',mode='layer_first_growth',wall_layers=4,h1=3e-6,azimuth_law='sinh',azimuth_focus='gap',azimuth_strength=1.812345678901234)
        w.apply_project(MeshProject(p,build_target='layer_only'))
        self.assertEqual(w.read_project().params.azimuth_law,'sinh')
        self.assertEqual(w.read_project().params.azimuth_strength,p.azimuth_strength)
        w.azimuth.strength.setValue(2.1);w.azimuth.strength.editingFinished.emit();self.assertEqual(w.read_project().params.azimuth_strength,2.1)
        data=project_to_dict(MeshProject(p,build_target='layer_only'))
        from meshbuilder.meshing.mesh_azimuth import FIELDS
        for name in FIELDS:data['distribution'].pop(name)
        self.assertEqual(project_from_dict(data).project.params.azimuth_law,'uniform')
