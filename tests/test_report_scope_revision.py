"""User-level setup, independent report scopes, heat BC and source ownership."""
import unittest
from PySide6.QtCore import Qt
import test_compact_star_export as fixture
from meshbuilder.starccm.tdc.starccm_tdc_export import render_controller
from meshbuilder.starccm.tdc.starccm_tdc_plan import build_plan

class ReportScopeRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.mesh=fixture.CompactExportTests.mesh;cls.model=fixture.CompactExportTests.model
    dialog=fixture.CompactExportTests.dialog
    macro=fixture.CompactExportTests.macro
    def select(self,d,ids):
        for i in range(d.report_targets.count()):
            item=d.report_targets.item(i);item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in ids else Qt.Unchecked)
    def heat(self,d,q=12000):
        key=next(iter(d._heat_fields));d.boundary_selection_mode.setCurrentIndex(0)
        d.surface_a.setCurrentIndex(d.surface_a.findData(key));d.surface_condition.setCurrentIndex(d.surface_condition.findData('heat_flux'));d.boundary_value.setValue(q);d.add_surface_pair()
        self.assertIn('сохранено',d.surface_status.text());return key
    def test_scopes_are_independent_and_hydraulics_uses_native_fields(self):
        d=self.dialog();self.select(d,[0,2]);d.report_checkboxes['hydraulics'].setChecked(True)
        v=d.read_options();self.assertEqual(v['workflow']['report_subchannels'],[0,2])
        text=self.macro(d);execute=text[:text.index('    private double[][] boundaryGeometry')]
        self.assertIn('createSubchannelAnalysis(sim,0,subchannelRegions',execute)
        self.assertIn('createSubchannelAnalysis(sim,2,sourceParts.get(1)',execute)
        self.assertNotIn('createSubchannelAnalysis(sim,1,',execute)
        self.assertIn('FieldFunction axial=analysisField(sim,"Velocity").getComponentFunction(2)',text)
        self.assertNotIn('getOrCreateFF(sim,"Velocity_k"',text)
        self.assertIn('if(!constantDensity)',text);self.assertIn('constantDensity?"${rho}"',text);self.assertIn('constantDensity?"${dynvis}"',text)
        self.assertIn('ForceReportForceOption.Type.SHEAR',text)
        self.assertIn('choices.contains("wall") || choices.contains("hydraulics")',text)
    def test_heat_assignment_gates_reports_and_roundtrips_with_monitors(self):
        d=self.dialog();self.assertFalse(d.report_checkboxes['thermal'].isEnabled());self.assertFalse(d.report_checkboxes['balance_energy'].isEnabled())
        key=self.heat(d);self.assertTrue(d.report_checkboxes['thermal'].isEnabled())
        self.select(d,[0,1]);d.report_checkboxes['thermal'].setChecked(True);d.report_checkboxes['balance_mass'].setChecked(True);d.report_checkboxes['balance_energy'].setChecked(True)
        d.chk_flow_monitors.setChecked(True);d.chk_thermal_monitors.setChecked(True);d.chk_balance_monitors.setChecked(True)
        v=d.read_options();other=self.dialog();other.apply_options(v);self.assertEqual(other.read_options(),v)
        d.chk_thermal.setChecked(False);self.assertNotIn('thermal',d.read_options()['subchannel_reports']);self.assertNotIn('balance_energy',d.read_options()['subchannel_reports']);self.assertIn('balance_mass',d.read_options()['subchannel_reports'])
        d.chk_thermal.setChecked(True);self.assertIn('thermal',d.read_options()['subchannel_reports'])
        self.assertEqual(d._heat_fields[key].value(),12000.)
    def test_region_sink_is_configured_by_first_macro_and_only_measured_by_tdc(self):
        import test_unified_tdc
        d=test_unified_tdc.enable_tdc(self.dialog());self.heat(d)
        d.boundary_selection_mode.setCurrentIndex(1);d.surface_a.setCurrentIndex(d.surface_a.findData('Inlet'));d.surface_b.setCurrentIndex(d.surface_b.findData('Outlet'));d.surface_condition.setCurrentIndex(d.surface_condition.findData('fully_developed'))
        d.boundary_sink_auto.setChecked(False);d.boundary_sink_enabled.setChecked(True);d.boundary_sink.setValue(3456.);d.add_surface_pair()
        self.assertIn('сохранено',d.surface_status.text());v=d.read_options();self.assertEqual(v['workflow']['boundary_pairs'][0]['volume_sink'],3456.)
        first=self.macro(d);self.assertIn('setValue(-3456)',first)
        p=build_plan(d.mesh_result,d.bundle_model,v,d.read_fluid(),d.yplus_data);addon=render_controller(p,v)
        self.assertNotIn('configureSource()',addon);self.assertNotIn('EnergyUserVolumeSourceOption.Type',addon)
        self.assertNotIn('expression("qvSource"',addon)
        self.assertIn('volume("A_VolumeSource",Collections.singletonList(domains.get(0)),field("UserSpecifiedEnergySource"),false)',addon)
    def test_new_dialog_defaults_and_combined_setup(self):
        from meshbuilder.starccm.starccm_export_dialog import StarCcmExportDialog
        d=StarCcmExportDialog(mesh_result=self.mesh,bundle_model=self.model);self.addCleanup(d.deleteLater)
        self.assertEqual(d.simulation_mode.currentData(),'unsteady');self.assertEqual(d.turbulence_choice.currentData(),'hybrid_srh')
        self.assertFalse(d.tabs.isTabVisible(1));self.assertTrue(d.tabs.widget(0).isAncestorOf(d.constant_properties));self.assertTrue(d.tabs.widget(0).isAncestorOf(d.surface_tree))
        self.assertEqual(sum(d.tabs.isTabVisible(i) for i in range(d.tabs.count())),7)
        self.assertFalse(d.heat_table.isVisible())
    def test_heat_reports_per_group_and_inactive_heat_export(self):
        d=self.dialog();self.heat(d);self.select(d,[0,1]);d.report_checkboxes['thermal'].setChecked(True)
        code=self.macro(d);execute=code[:code.index('    private double[][] boundaryGeometry')]
        for row in d._surface_catalog['rods']:
            if row['kind']=='fuel':self.assertIn('"All_HeatPower_'+row['id']+'"',execute)
        self.assertNotIn('"Reports_All_Section"',execute)
        d.chk_thermal.setChecked(False);v=d.read_options();other=self.dialog();other.apply_options(v)
        inactive=self.macro(other);execute=inactive[:inactive.index('    private double[][] boundaryGeometry')]
        self.assertNotIn('configureHeatInput(sim,"q1"',execute)
        other.chk_thermal.setChecked(True);self.assertTrue(other.heat_enabled.isChecked());self.assertTrue(other.report_checkboxes['thermal'].isEnabled())
