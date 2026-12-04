"""Exercise the real GUI button and the published files, not a renderer spy."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QMessageBox,QLabel
import test_unified_tdc as fixture
from meshbuilder.starccm.starccm_export_contract import GENERATOR_ID,verify_native_export
from meshbuilder.starccm.tdc.starccm_tdc_export import render_controller,render_legacy_template,write_bundle

class NativeExportEntrypointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app;cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan
    def configured(self):
        d=fixture.enable_tdc(self.dialog());d.blocks_per_run.setValue(5);return d
    def test_public_and_compatibility_tdc_apis_are_native(self):
        d=self.configured();options=d.read_tdc_options(d._workflow)
        self.assertEqual(options['export_mode'],'tdc')
        code=render_controller(self.plan(d),options);verify_native_export(code,options)
        self.assertTrue(any(GENERATOR_ID in label.text() for label in d.findChildren(QLabel)))
        from meshbuilder.starccm.starccm_tmc_export import write_tmc_bundle,TMC_DEFAULTS
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'Legacy TMC'):
                write_tmc_bundle(tmp,'mesh.xyz',d.mesh_result,d.bundle_model,TMC_DEFAULTS,lambda *a:None,unified_options=options)
            self.assertFalse(list(Path(tmp).iterdir()))
    def test_gui_button_writes_five_block_events_and_formulas_from_old_profile(self):
        d=self.configured();values=d.read_options();values['workflow']['tdc_settings']['blocks']=True
        d.apply_options(values);self.assertFalse(d.read_options()['workflow']['tdc_settings']['blocks'])
        def sync(parent,title,compute,success,failure):
            try:success(compute(lambda *a:None))
            except Exception as exc:failure(exc)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'TDC_Hybrid.java').write_text('OLD Action macro')
            with patch('meshbuilder.meshing.mesh_subchannel.export_subchannel_plot3d',side_effect=lambda r,p,**kw:Path(p).write_text('XYZ')),patch('meshbuilder.meshing.mesh_export_jobs.run_export',side_effect=sync),patch('meshbuilder.starccm.starccm_unified_export.QFileDialog.getExistingDirectory',return_value=tmp),patch('meshbuilder.starccm.starccm_unified_export.QMessageBox.question',return_value=QMessageBox.Yes),patch('meshbuilder.starccm.starccm_unified_export.QMessageBox.information') as info,patch('meshbuilder.starccm.starccm_unified_export.QMessageBox.critical') as critical,patch.object(d,'accept') as accepted:
                d.generate_button.click();self.app.processEvents()
                self.assertIs(d.tabs.currentWidget(),d.summary_tab)
                self.assertEqual(d.generate_button.text(),'Сохранить комплект…')
                d.generate_button.click();self.app.processEvents()
                critical.assert_not_called();accepted.assert_called_once();info.assert_called_once()
            code=(root/'TDC_Hybrid.java').read_text();verify_native_export(code,d.read_options())
            self.assertTrue(code.startswith('// meshBuilder generator: '+GENERATOR_ID))
            self.assertIn('LogicUpdateEvent window_AllTime=',code)
            self.assertNotIn('LogicUpdateEvent window_Block_',code)
            self.assertNotIn('LogicUpdateEvent snapshot',code)
            self.assertNotIn('createParam(sim,meanParameters',code)
            setup=(root/'setup_starccm_subchannels.java').read_text()
            for expr in ('${ExportHeight}/${U_b}','${N_prolet_start}*${t_prolet}','${N_prolet_stat}*${t_prolet}'):self.assertIn(expr,setup)
            metadata=json.loads((root/'TDC_export.json').read_text())
            self.assertEqual(metadata['generator'],GENERATOR_ID);self.assertEqual(metadata['blocks'],[])
            from meshbuilder.starccm.tdc.starccm_tdc_statistics import statistics_manifest
            self.assertEqual(metadata['statistics'],statistics_manifest(self.plan(d),d.read_options()))
    def test_publication_rejects_legacy_renderer_without_overwriting_old_files(self):
        d=self.configured();options=d.read_options();legacy=render_legacy_template(self.plan(d),options)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'TDC_Hybrid.java';target.write_text('KEEP')
            with patch('meshbuilder.starccm.tdc.starccm_tdc_export.render_controller',return_value=legacy),patch('meshbuilder.meshing.mesh_subchannel.export_subchannel_plot3d') as exporter:
                with self.assertRaisesRegex(ValueError,'устаревший'):write_bundle(tmp,'mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,options,lambda *a:None)
            exporter.assert_not_called();self.assertEqual(target.read_text(),'KEEP')
        with self.assertRaisesRegex(ValueError,'старые параметры'):verify_native_export('// meshBuilder generator: '+GENERATOR_ID+'\n'+legacy,options)
    def test_contract_detects_missing_block_before_publication(self):
        d=self.configured();options=d.read_options();code=render_controller(self.plan(d),options)
        with self.assertRaisesRegex(ValueError,'AllTime'):
            verify_native_export(code.replace('LogicUpdateEvent window_AllTime=','LogicUpdateEvent missing='),options)
