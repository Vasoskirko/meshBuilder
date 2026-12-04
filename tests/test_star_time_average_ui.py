"""Temporal averaging visibility, component sources and planned sampling window."""
import os,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from copy import deepcopy
import test_compact_star_export as fixture

class TimeAverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.model=fixture.CompactExportTests.model;cls.mesh=fixture.CompactExportTests.mesh
    dialog=fixture.CompactExportTests.dialog
    macro=fixture.CompactExportTests.macro
    def test_collection_controls_are_single_window_without_tdc(self):
        from PySide6.QtWidgets import QLabel
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);d.show();d.tabs.setCurrentIndex(4);self.app.processEvents()
        self.assertFalse(d.tdc_enabled.isChecked())
        self.assertFalse(d.blocks_per_run.isVisible())
        labels=[w.text() for w in d.averaging_tab.findChildren(QLabel) if w.isVisible()]
        self.assertTrue(any('Окончание статистики' in s for s in labels))
        self.assertFalse(any('блок' in s.lower() for s in labels))
        d.mean_checkboxes['pressure'].setChecked(True)
        code=self.macro(d);self.assertNotIn('LogicUpdateEvent window_Block_',code)
        d.close()
    def test_old_multiblock_profile_preserves_rounded_collection_duration(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);v=d.read_options()
        v['time_step']=.01
        v['workflow'].update(statistics_absolute_end=False,time_input_mode='seconds',warmup_duration=.2,block_duration=.303,blocks_per_run=5,end_time=0.)
        d.apply_options(v);now=d.read_options()['workflow']
        self.assertEqual(now['blocks_per_run'],1)
        self.assertAlmostEqual(now['block_duration'],1.715)
        self.assertAlmostEqual(d.end_time.value(),1.715)
        other=self.dialog();other.apply_options(d.read_options())
        self.assertEqual(other.read_options(),d.read_options())
    def test_old_pass_counts_preserve_total_time_after_step_rounding(self):
        from meshbuilder.starccm.starccm_time_schedule import schedule
        for dt in (.01,.003):
            with self.subTest(dt=dt):
                d=self.dialog();d.simulation_mode.setCurrentIndex(1);v=d.read_options();v['time_step']=dt
                v['workflow'].update(statistics_absolute_end=False,time_input_mode='passes',runup_passes=10,block_passes=7,blocks_per_run=5,end_time=0.)
                before=schedule(v['workflow'],d._surface_catalog,d.read_fluid(),d.yplus_data,d.lz_m,dt)
                d.apply_options(v);w=d.read_options()['workflow']
                after=schedule(w,d._surface_catalog,d.read_fluid(),d.yplus_data,d.lz_m,dt)
                self.assertEqual(w['blocks_per_run'],1)
                self.assertAlmostEqual(after['block'],before['block'])
                self.assertAlmostEqual(after['end'],before['end'])
    def test_tab_enabled_for_unsteady_rst_or_hybrid_only(self):
        d=self.dialog();self.assertEqual(d.tabs.tabText(4),'4. Среднее по времени');self.assertEqual(d.tabs.tabText(5),'5. Качество сетки')
        self.assertFalse(d.tabs.isTabEnabled(4));d.simulation_mode.setCurrentIndex(1);self.assertTrue(d.tabs.isTabEnabled(4))
        d.turbulence_choice.setCurrentIndex(1);self.assertTrue(d.tabs.isTabEnabled(4));d.simulation_mode.setCurrentIndex(0);self.assertFalse(d.tabs.isTabEnabled(4))
    def test_component_fields_have_units_and_distinct_sources(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1)
        for base in ('velocity','wall_shear'):
            for axis in ('i','j','k'):d.mean_checkboxes[base+'_'+axis].setChecked(True)
        values=d.read_options();self.assertNotIn('velocity',values['time_mean_fields']);self.assertNotIn('wall_shear',values['time_mean_fields'])
        code=self.macro(d)
        for source,parts in (('Velocity','meanVolumeParts'),('WallShearStress','allRods')):
            for index,axis in enumerate(('i','j','k')):
                self.assertIn(f'getFunction("{source}").getComponentFunction({index})',code)
                self.assertIn(f'sim.getFieldFunctionManager().getFunction("{source}").getComponentFunction({index}),{parts},window_AllTime)',code)
        self.assertIn('м/с',d.mean_checkboxes['velocity_i'].text());self.assertIn('Па',d.mean_checkboxes['wall_shear_i'].text())
        self.assertIn('Дж/кг',d.mean_checkboxes['enthalpy'].text());self.assertIn('Вт/м²',d.mean_checkboxes['wall_heat_flux'].text())
    def test_energy_and_iapws_gates_preserve_selected_fields(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);d.show();d.tabs.setCurrentIndex(4);self.app.processEvents()
        self.assertFalse(d.mean_checkboxes['density'].isVisible());self.assertFalse(d.mean_checkboxes['viscosity'].isVisible())
        d.property_choice.setCurrentIndex(1);self.assertTrue(d.mean_checkboxes['density'].isVisible())
        for key in ('density','viscosity','enthalpy','temperature','wall_heat_flux'):d.mean_checkboxes[key].setChecked(True)
        d.property_choice.setCurrentIndex(0);d.chk_thermal.setChecked(False)
        code=self.macro(d)
        for field in ('Density','DynamicViscosity','TotalEnthalpy','Temperature','BoundaryHeatFlux'):
            self.assertNotIn(f'createTimeMean(sim,subchannelRegions,"{field}"',code)
            self.assertNotIn(f'createTimeMean(sim,allRods,"{field}"',code)
        self.assertTrue(d.mean_checkboxes['density'].isChecked());d.close()
    def test_start_after_runup_and_collection_window(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);d.time_input_mode.setCurrentIndex(d.time_input_mode.findData('seconds'));d.warmup_duration.setValue(.2);d.field_time_step.setValue(.01);d.block_duration.setValue(.8)
        d.mean_checkboxes['pressure'].setChecked(True);values=d.read_options();self.assertEqual(values['mean_start_step'],21)
        self.assertTrue(values['workflow']['mean_start_auto']);self.assertIn('scheduledMean(sim,"Mean_AllTime_Pressure"',self.macro(d))
        self.assertIn('configureUnsteadyWorkflow(sim,5,0.8)',self.macro(d))
        d.mean_start_auto.setChecked(False);self.assertTrue(d.manual_mean_start_row.isHidden());d.spin_mean_start.setValue(7);self.assertEqual(d.read_options()['mean_start_step'],21)
        other=self.dialog();other.apply_options(d.read_options());self.assertEqual(other.read_options(),d.read_options())
    def test_legacy_vector_profile_expands_and_migrates_to_timed_events(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);values=d.read_options();values['workflow'].pop('mean_start_auto');values.update(time_mean_fields=['velocity','wall_shear'],mean_start_step=125)
        d.apply_options(values);self.assertTrue(d.mean_start_auto.isChecked());self.assertNotEqual(d.read_options()['mean_start_step'],125)
        self.assertEqual(set(d.read_options()['time_mean_fields']),{base+'_'+axis for base in ('velocity','wall_shear') for axis in ('i','j','k')})
