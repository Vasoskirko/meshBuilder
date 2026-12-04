"""User data survives cancelled close/open/save paths in the bundle editor."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
from meshbuilder.bundle.bundle_project import capture_project,save_project
from meshbuilder.ui.mesh_gui import MeshWindow


class ReleaseProjectSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def window(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        w.show();self.app.processEvents();return w

    def choose(self,w,button):
        box=w.project_guard.dialog;self.assertIsNotNone(box)
        box.button(button).click();QTest.qWait(20)

    def test_project_and_report_defaults_are_not_python_module_names(self):
        w=BundleBuilderWindow();self.addCleanup(w.deleteLater)
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName',return_value=('','')) as ask:
            w.on_save_json()
        self.assertEqual(ask.call_args.args[2],'bundle_project.json')
        other=MeshWindow();self.addCleanup(other.deleteLater)
        with patch.object(other,'pick_save',return_value='') as ask:other.save_project_file()
        self.assertEqual(ask.call_args.args[1],'mesh_project.json')
        with patch.object(other,'pick_save',return_value='') as ask:other.save_quality_report({})
        self.assertEqual(ask.call_args.args[1],'mesh_quality.json')

    def test_cancel_close_and_cancel_save_preserve_pending_input(self):
        w=self.window();w.pitch_spin.setValue(13.)
        self.assertFalse(w.close());self.assertTrue(w.isVisible())
        self.choose(w,QMessageBox.Cancel);self.assertTrue(w.isVisible())
        w.close()
        with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName',return_value=('','')):
            self.choose(w,QMessageBox.Save)
        self.assertTrue(w.isVisible());self.assertEqual(w.pitch_spin.value(),13.)
        w.close();self.choose(w,QMessageBox.Discard);self.assertFalse(w.isVisible())

    def test_save_before_close_preserves_unicode_path_and_unapplied_geometry(self):
        w=self.window();w.pitch_spin.setValue(13.);w.close()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'Проект сборки.json'
            with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getSaveFileName',return_value=(str(path),'')):
                self.choose(w,QMessageBox.Save)
            self.assertFalse(w.isVisible())
            data=json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(data['view']['geometry_inputs'][1],13.)
            self.assertEqual(data['geometry']['lattice']['pitch'],12.75)

    def test_cancel_open_keeps_current_project_and_invalid_file_never_prompts(self):
        w=self.window()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'other.json';save_project(capture_project(w),path)
            w.pitch_spin.setValue(13.)
            with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getOpenFileName',return_value=(str(path),'')):
                w.on_load_json()
            self.assertEqual(w.pitch_spin.value(),13.)
            self.choose(w,QMessageBox.Cancel)
            self.assertEqual(w.pitch_spin.value(),13.);self.assertIsNone(w.project_path)
            path.write_text('{broken',encoding='utf-8')
            with patch('meshbuilder.bundle.bundle_subchannel_builder.QFileDialog.getOpenFileName',return_value=(str(path),'')),patch.object(QMessageBox,'warning'):
                w.on_load_json()
            self.assertIsNone(w.project_guard.dialog);self.assertEqual(w.pitch_spin.value(),13.)

    def test_clean_close_and_view_changes_do_not_prompt(self):
        w=self.window();w.geometry_rod_labels.setChecked(False)
        w.tabs.setCurrentIndex(2);w.tabs.setCurrentIndex(0)
        self.assertFalse(w.project_guard.has_changes())
        self.assertTrue(w.close());self.assertIsNone(w.project_guard.dialog)

    def test_invalid_draft_cannot_be_saved_or_lost_on_save_failure(self):
        w=self.window();w.mesh_subpanel.fields['h1'].setText('invalid')
        w.close()
        with patch.object(QMessageBox,'warning') as warning:
            self.choose(w,QMessageBox.Save)
        warning.assert_called_once();self.assertTrue(w.isVisible())
        self.assertEqual(w.mesh_subpanel.fields['h1'].text(),'invalid')
        w.close();self.choose(w,QMessageBox.Discard);self.assertFalse(w.isVisible())
