"""One import-owned schedule for hydraulic, heated and TDC exports."""
import unittest,re
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_export import render_controller
from meshbuilder.starccm.starccm_time_schedule import schedule

class SharedTimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app;cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan
    def test_import_owns_exact_five_parameters_even_without_means_or_tdc(self):
        from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
        for thermal,tdc in ((False,False),(True,False),(True,True)):
            with self.subTest(thermal=thermal,tdc=tdc):
                d=self.dialog()
                if tdc:fixture.enable_tdc(d)
                else:d.simulation_mode.setCurrentIndex(1);d.chk_thermal.setChecked(thermal)
                d.runup_passes.setValue(10);d.block_passes.setValue(50)
                for cb in d.mean_checkboxes.values():cb.setChecked(False)
                v=d.read_options();code=generate_starccm_java_macro('mesh.xyz',self.mesh,self.model,d.read_fluid(),d.yplus_data,v)
                names=re.findall(r'createParam\(sim,meanParameters,null,"([^"]+)"',code)
                self.assertEqual(set(names),{'N_prolet_start','N_prolet_stat','t_prolet','t_statistic','t_end'})
                self.assertEqual(len(names),5)
                for formula in ('${ExportHeight}/${U_b}','${N_prolet_start}*${t_prolet}','${N_prolet_stat}*${t_prolet}'):self.assertIn(formula,code)
                p=schedule(v['workflow'],d._surface_catalog,d.read_fluid(),d.yplus_data,d.lz_m,v['time_step'])
                self.assertAlmostEqual(p['warmup'],10*p['flight']);self.assertAlmostEqual(p['end'],50*p['flight'])
                self.assertAlmostEqual(p['end']-p['warmup'],40*p['flight'])
                if tdc:
                    addon=render_controller(self.plan(d),v)
                    self.assertNotIn('createParam(sim,meanParameters',addon)
                    self.assertNotIn('TDC_TargetGapArea',addon);self.assertNotIn('${t_finalize}',addon)
    def test_end_must_be_after_start(self):
        d=self.dialog();d.simulation_mode.setCurrentIndex(1);d.block_passes.setValue(10);d.runup_passes.setValue(10)
        with self.assertRaisesRegex(ValueError,'позже'):d.read_options()
