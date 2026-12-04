import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import unittest
from dataclasses import replace
from unittest.mock import patch
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QApplication, QMessageBox
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_mesh_selection import items, select_tree, select_same_kind, subchannel_name
from meshbuilder.bundle.bundle_block_editor import effective
from meshbuilder.bundle.bundle_project import capture_project


class PhysicalMeshTreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def window(self):
        for name in ('warning', 'critical', 'information', 'question'):
            self.enterContext(patch.object(QMessageBox, name, return_value=QMessageBox.Yes))
        w = BundleBuilderWindow()
        self.addCleanup(w.deleteLater)
        regular = [sid for sid, sub in w.model.subchannels.items() if sub.sub_type == 'interior']
        w.model.selected_subchannels = set(regular[:2])
        w.switch_to_mesh_mode()
        w.base_params = replace(w.base_params, ni=9, nj=9, nz=1)
        w.mesh_subpanel.load_active_scope_to_ui()
        return w, w.mesh_subpanel

    def select(self, p, *keys):
        with QSignalBlocker(p.tree_blocks):
            p.tree_blocks.clearSelection()
            for item in items(p):
                item.setSelected(item.data(0, Qt.UserRole) in keys)
        select_tree(p)

    def test_physical_hierarchy_scoped_edit_reset_and_global_height(self):
        w, p = self.window()
        root = p.tree_blocks.topLevelItem(0)
        self.assertEqual(root.text(0), 'Вся модель')
        self.assertEqual(root.childCount(), 2)
        channel = root.child(0)
        sid = channel.data(0, Qt.UserRole)[1]
        self.assertIn('Регулярный', channel.text(0))
        self.assertEqual(channel.childCount(), 6)
        self.select(p, ('subchannel', sid))
        targets = p.selected_block_ids()
        self.assertEqual(len(targets), 6)
        self.assertTrue(p.azimuth_group.isEnabled())
        self.assertIn(f'Подканал {sid}', p.lbl_selection.text())
        p.fields['ni'].setValue(13)
        self.assertEqual(set(w.block_custom_configs), set(targets))
        self.assertTrue(all(effective(p, gid).ni == 13 for gid in targets))
        other = set(w.instances_lookup) - set(targets)
        self.assertTrue(all(effective(p, gid).ni == 9 for gid in other))
        self.select(p, ('block', min(other)))
        p.fields['nz'].setValue(3)
        p.fields['z_len'].setValue(.3)
        p.fields['z_len'].edited.emit()
        self.assertNotIn(min(other), w.block_custom_configs)
        for value in w.block_custom_configs.values():
            self.assertEqual(value.nz, 3)
            self.assertAlmostEqual(value.z_len, .3)
        self.select(p, ('subchannel', sid))
        from meshbuilder.bundle.bundle_mesh_reset import apply_action
        apply_action(p, 'defaults')
        self.assertTrue(all(effective(p, gid).ni == w._default_mesh_params.ni for gid in targets))
        self.assertTrue(p.normal_group.isEnabled())
        self.assertEqual(w.base_params.ni, 9)

    def test_kind_edit_changes_selected_field_and_keeps_other_individual_settings(self):
        w, p = self.window()
        self.select(p, ('block', 1))
        p.btn_same_kind.click()
        self.assertEqual(p.scope_mode, 'template')
        self.assertEqual(len(p.selected_block_ids()), 12)
        self.assertIn('Один вид блоков', p.lbl_selection.text())
        p.fields['ni'].setValue(11)
        self.assertFalse(w.block_custom_configs)
        tid = p.combo_templates.currentData()
        self.assertEqual(w.template_configs[tid].ni, 11)
        self.select(p, ('block', 1))
        p.fields['ni'].setValue(15)
        p.fields['h1'].setValue(4e-6);p.fields['h1'].edited.emit()
        self.select(p, ('block', 2))
        select_same_kind(p)
        p.fields['ni'].setValue(17)
        self.assertEqual(effective(p, 1).ni, 17)
        self.assertAlmostEqual(effective(p, 1).h1, 4e-6)
        self.assertEqual(effective(p, 2).ni, 17)
        self.assertIn('Индивидуальных назначений: 1', p.lbl_parameter_origin.text())
        project = capture_project(w)
        other = BundleBuilderWindow()
        self.addCleanup(other.deleteLater)
        other.apply_bundle_project(project)
        self.assertEqual(other.template_configs[tid].ni, 17)
        self.assertEqual(other.block_custom_configs[1].ni, 17)
        self.assertEqual(len(other.mesh_subpanel.selected_block_ids()), 12)
        # Reopening in a reused window must not keep an old kind caption or
        # permission to edit inherited block settings.
        self.select(p, ('block', 2))
        block_project = capture_project(w)
        other.mesh_subpanel._edit_selection = True
        other.mesh_subpanel._kind_selection = True
        other.apply_bundle_project(block_project)
        self.assertIn('Блок 2', other.mesh_subpanel.lbl_selection.text())
        self.assertFalse(other.mesh_subpanel._edit_selection)
        self.assertTrue(other.mesh_subpanel.azimuth_group.isEnabled())

    def test_nonfirst_kind_selection_keeps_all_matching_blocks(self):
        w, p = self.window()
        sid = min(w.model.selected_subchannels)
        rod_id = w.model.subchannels[sid].rod_ids[0]
        rod = w.model.rods[rod_id]
        w.model.apply_rod_change((rod.q, rod.r), 'guide', 12., delete_clashes=False)
        sid = next(sid for sid, sub in w.model.subchannels.items() if sub.sub_type == 'guide_sub' and len(sub.rod_ids) == 3)
        w.model.selected_subchannels = {sid}
        w.switch_to_mesh_mode()
        first_tid = p.combo_templates.itemData(0)
        inst = next(inst for inst in w.instances_lookup.values() if inst.template_id != first_tid)
        self.select(p, ('block', inst.global_block_id))
        p.btn_same_kind.click()
        self.assertEqual(p.scope_mode, 'template')
        self.assertEqual(p.combo_templates.currentData(), inst.template_id)
        expected = sorted(gid for gid, item in w.instances_lookup.items() if item.template_id == inst.template_id)
        self.assertEqual(p.selected_block_ids(), expected)
        self.assertTrue(all(item.data(0, Qt.UserRole)[0] == 'block' for item in p.tree_blocks.selectedItems()))

    def test_same_kind_refines_rounded_legacy_signatures(self):
        w, p = self.window()
        inst = w.instances_lookup[1]
        rod = w.model.rods[inst.rod_id]
        # A sub-micron difference must not be hidden by the legacy 3-digit key.
        rod.diameter += .0001
        self.select(p, ('block', 1))
        select_same_kind(p)
        ids = p.selected_block_ids()
        self.assertLess(len(ids), 12)
        self.assertIn(1, ids)
        self.assertEqual(p.scope_mode, 'block')
        self.assertTrue(all(w.instances_lookup[gid].rod_id == inst.rod_id for gid in ids))

    def test_multiselection_patches_only_changed_values_and_builds(self):
        w, p = self.window()
        w.block_custom_configs[1] = replace(w.base_params, ni=11, h1=3e-6)
        w.block_custom_configs[2] = replace(w.base_params, ni=13, h1=4e-6)
        self.select(p, ('block', 1), ('block', 2))
        self.assertIn('разные значения', p.lbl_azimuth_cells.text())
        p.fields['ni'].setValue(15)
        self.assertEqual(w.block_custom_configs[1].h1, 3e-6)
        self.assertEqual(w.block_custom_configs[2].h1, 4e-6)
        self.select(p, ('all', None))
        p.on_reset_override()
        w.on_build_multiblock_mesh()
        self.assertTrue(w.can_export_mesh())
        self.assertEqual(len(w.current_mesh_result.blocks), 12)

    def test_subchannel_terminology_uses_rod_roles(self):
        w, p = self.window()
        w.s_flat_spin.setValue(80)
        w.on_rebuild_geometry(silent=True)
        model = w.model
        for kind, prefix in [('interior', ''), ('peripheral', 'Периферийный'), ('corner', 'Угловой')]:
            sid = next(sid for sid, sub in model.subchannels.items() if sub.sub_type == kind)
            rods = [model.rods[r] for r in model.subchannels[sid].rod_ids]
            for rod in rods:
                rod.rod_type = 'fuel'
            self.assertEqual(subchannel_name(model, sid), prefix or 'Регулярный')
            for role, suffix in [('guide', 'НК'), ('instrument', 'ИК')]:
                rods[-1].rod_type = role
                self.assertEqual(subchannel_name(model, sid), (prefix or 'ТВЭЛ') + '–' + suffix)
