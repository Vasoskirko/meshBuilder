"""Assignments remain editable and region sinks follow actual assigned heat."""
import unittest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QDialogButtonBox,QLineEdit
import test_compact_star_export as fixture
from meshbuilder.starccm.starccm_boundary_editor import heat_sink,edit_assignment

class BoundaryAssignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.mesh=fixture.CompactExportTests.mesh;cls.model=fixture.CompactExportTests.model
    dialog=fixture.CompactExportTests.dialog
    def heat(self,d,q=10000.):
        key=next(iter(d._heat_fields))
        d.boundary_selection_mode.setCurrentIndex(0);d.surface_a.setCurrentIndex(d.surface_a.findData(key))
        d.surface_condition.setCurrentIndex(d.surface_condition.findData('heat_flux'));d.boundary_value.setValue(q);d.add_surface_pair()
        self.assertIn('сохранено',d.surface_status.text());return key
    def inlet(self,d):
        d.boundary_selection_mode.setCurrentIndex(1)
        first=d._surface_catalog['endcaps'][0]['id'];sources=d._surface_catalog['endcaps'][0]['sources']
        second=next(c['id'] for c in d._surface_catalog['endcaps'] if c['role']=='Outlet' and c['sources']==sources)
        d.surface_a.setCurrentIndex(d.surface_a.findData(first));d.surface_b.setCurrentIndex(d.surface_b.findData(second))
        d.surface_condition.setCurrentIndex(d.surface_condition.findData('fully_developed'));return first
    def test_flux_default_is_independent_of_previous_flow_and_dialog_cancel(self):
        d=self.dialog();d.boundary_value.setValue(.123)
        key=self.heat(d)
        self.assertEqual(d.surface_condition.currentText(),'Heat Flux');self.assertEqual(d.boundary_value.value(),10000.)
        self.assertEqual(d.surface_pairs_table.columnCount(),4);self.assertEqual(d.surface_pairs_table.item(0,1).text(),'—')
        before=d.read_options()
        QTimer.singleShot(0,lambda:QApplication.activeModalWidget().reject())
        edit_assignment(d,0);self.assertEqual(d.read_options(),before)
    def test_edit_button_updates_existing_heat_assignment(self):
        d=self.dialog();key=self.heat(d)
        def save():
            dialog=QApplication.activeModalWidget()
            dialog.findChildren(QLineEdit)[0].setText('23000')
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Save).click()
            if dialog.isVisible():dialog.reject()
        QTimer.singleShot(0,save)
        d.surface_pairs_table.cellWidget(0,3).click()
        self.assertEqual(len(d._conditions),1);self.assertEqual(d._heat_fields[key].value(),23000.)
    def test_sink_gate_and_auto_value_track_heating_and_profiles(self):
        d=self.dialog();d.topology_choice.setCurrentIndex(1);first=self.inlet(d)
        self.assertFalse(d.boundary_sink_enabled.isEnabled());self.assertIsNone(heat_sink(d,first))
        self.heat(d);first=self.inlet(d);self.assertTrue(d.boundary_sink_enabled.isEnabled())
        expected=heat_sink(d,first);self.assertGreater(expected,0.)
        d.boundary_sink_enabled.setChecked(True);d.add_surface_pair()
        self.assertAlmostEqual(d.read_options()['workflow']['boundary_pairs'][0]['volume_sink'],expected)
        self.heat(d,20000.)
        self.assertAlmostEqual(d.read_options()['workflow']['boundary_pairs'][0]['volume_sink'],2*expected)
        options=d.read_options();other=self.dialog();other.apply_options(options);self.assertEqual(other.read_options(),options)
        d.chk_thermal.setChecked(False);self.assertFalse(d.boundary_sink_enabled.isEnabled())
    def test_separate_region_sink_does_not_take_heat_from_other_region(self):
        d=self.dialog();key=self.heat(d);first=self.inlet(d)
        heated=next(r for r in d._surface_catalog['endcaps'] if r['role']=='Inlet' and 1 in r['sources'])
        cold=next(r for r in d._surface_catalog['endcaps'] if r['role']=='Inlet' and 2 in r['sources'])
        self.assertIsNotNone(heat_sink(d,heated['id']));self.assertIsNone(heat_sink(d,cold['id']))
    def test_sink_is_invariant_to_wall_grouping(self):
        d=self.dialog();d.topology_choice.setCurrentIndex(1);expected=None
        for mode in ('sectors_60','by_rod','monolithic'):
            d.rod_choice.setCurrentIndex(d.rod_choice.findData(mode))
            for field in d._heat_fields.values():field.setValue(10000.)
            d.heat_enabled.setChecked(True)
            actual=heat_sink(d,'Inlet')
            if expected is None:expected=actual
            self.assertAlmostEqual(actual,expected)
