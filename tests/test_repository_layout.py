"""Entry points and bundled resources must survive directory reorganization."""
import importlib
from pathlib import Path
import subprocess,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parents[1]


class RepositoryLayoutTests(unittest.TestCase):
    def test_legacy_entry_imports_share_implementation_identity(self):
        for old,new in (('mesh_core','meshbuilder.meshing.mesh_core'),
                        ('mesh_gui','meshbuilder.ui.mesh_gui'),
                        ('bundle_subchannel_builder','meshbuilder.bundle.bundle_subchannel_builder')):
            with self.subTest(entry=old):
                self.assertIs(importlib.import_module(old),importlib.import_module(new))

    def test_cli_launcher_runs_outside_repository(self):
        with tempfile.TemporaryDirectory() as cwd:
            result=subprocess.run([sys.executable,str(ROOT/'mesh_core.py'),'--help'],
                                  cwd=cwd,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('--settings',result.stdout)

    def test_export_templates_resolve_to_repository_resources(self):
        from meshbuilder.starccm.tdc.starccm_tdc_export import ROOT as tdc_root
        from meshbuilder.starccm.starccm_tmc_export import ROOT as tmc_root
        self.assertEqual(tdc_root,ROOT);self.assertEqual(tmc_root,ROOT)
        self.assertTrue((tdc_root/'tmc'/'TMC_Hybrid.java').is_file())
        self.assertTrue((ROOT/'docs'/'tdc_measurements.md').is_file())
