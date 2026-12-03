"""Show one exchange per row without merging its signed per-side settings."""
import os,unittest
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtCore import Qt
from test_tdc_paths import fixture,enable_tdc,lateral

class ConnectionUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.mesh=fixture.CompactExportTests.mesh;cls.model=fixture.CompactExportTests.model
    dialog=fixture.CompactExportTests.dialog
    def test_readable_overview_maps_swapped_roles_and_preserves_profile(self):
        d=enable_tdc(self.dialog());lateral(d);d.tdc_a.setCurrentIndex(1);d.tdc_b.setCurrentIndex(0)
        before=d.read_options();d.show();d.tabs.setCurrentIndex(6);self.app.processEvents()
        t=d.tdc_connections;self.assertEqual(t.rowCount(),3)
        self.assertEqual(t.item(0,0).text(),'Целевой зазор');self.assertEqual(len(t.item(0,0).data(Qt.UserRole)),2)
        self.assertIn('Sub2 → Sub1',d.tdc_mapping.text())
        self.assertEqual(t.columnCount(),3);self.assertEqual(t.item(1,0).text(),'Боковая периодическая пара')
        self.assertEqual(t.item(1,2).text(),'Измеряется автоматически');self.assertIn('Стороны симметрии',t.item(2,0).text())
        self.assertEqual(t.item(2,2).text(),'Нет переноса по граничному условию')
        self.assertIn('Internal + Periodic',t.item(1,0).toolTip())
        self.assertFalse(d.tdc_details_panel.isVisible());d.tdc_details_toggle.setChecked(True);self.app.processEvents()
        self.assertTrue(d.tdc_paths_table.isVisible());self.assertEqual(d.tdc_paths_table.rowCount(),6)
        t.selectRow(1);self.assertIn('Side_s',d.tdc_connection_details.text())
        self.assertEqual(d.read_options(),before)
        other=self.dialog();other.apply_options(before);self.assertEqual(other.read_options(),before)
    def test_legacy_manual_profile_is_normalized_to_readonly_measurements(self):
        d=enable_tdc(self.dialog());lateral(d);before=d.read_options()
        legacy=d.read_options()
        path=next(p for p in d._tdc_rows if p['kind']=='periodic')
        legacy['workflow']['tdc_settings']['path_methods'][path['id']]='report'
        legacy['workflow']['tdc_settings']['path_reports'][path['id']]='OldSidePower'
        d.apply_options(legacy)
        self.assertEqual(d.read_options(),before)
        self.assertIn('заменены автоматическими',d.tdc_status.text())
        self.assertEqual(d.tdc_paths_table.columnCount(),4)
        for row in range(d.tdc_paths_table.rowCount()):
            self.assertIsNone(d.tdc_paths_table.cellWidget(row,3))
            self.assertFalse(d.tdc_paths_table.item(row,3).flags() & Qt.ItemIsEditable)
