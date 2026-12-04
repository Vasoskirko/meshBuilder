"""End-to-end checks executed by the packaged EXE, without a system Python."""
import json
from pathlib import Path
import sys
import tempfile
import traceback


def run(output, require_frozen=True):
    report = {'ok': False, 'checks': [], 'frozen': bool(getattr(sys, 'frozen', False))}
    windows = []
    try:
        if require_frozen and not report['frozen']:
            raise AssertionError('Smoke test must run inside the packaged executable')
        import numpy, scipy, shapely, iapws, matplotlib, PySide6
        from meshbuilder import __version__
        report['version'] = __version__
        if require_frozen:
            root = Path(sys.executable).resolve().parent
            modules = (numpy, scipy, shapely, iapws, matplotlib, PySide6)
            for module in modules:
                assert Path(module.__file__).resolve().is_relative_to(root), module.__file__
            for path in sys.path:
                assert Path(path).resolve().is_relative_to(root), path
            assert sys.flags.utf8_mode, 'Frozen interpreter must use UTF-8'
            report['checks'].append('Python and libraries loaded from the portable folder')
        from PySide6.QtWidgets import QApplication, QMessageBox
        from PySide6.QtCore import QCoreApplication, QEvent
        app = QApplication.instance() or QApplication([])
        report['qt_platform'] = app.platformName()
        if require_frozen:
            assert app.platformName() == 'windows', report['qt_platform']
        def unexpected(parent, title, message, *args):
            raise AssertionError(f'{title}: {message}')
        QMessageBox.critical = staticmethod(unexpected)
        QMessageBox.warning = staticmethod(unexpected)
        QMessageBox.information = staticmethod(lambda *args: QMessageBox.Ok)
        from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
        from meshbuilder.ui.mesh_gui import MeshWindow
        from meshbuilder.ui.mesh_help_dialog import HelpDialog
        window = BundleBuilderWindow(); windows.append(window)
        window.show(); app.processEvents(); window.hide()
        editor = MeshWindow(); windows.append(editor)
        help_dialog = HelpDialog(editor); windows.append(help_dialog)
        assert __version__ in window.windowTitle()
        report['checks'].append('Main GUI, mesh editor, Qt platform and help')
        from dataclasses import replace
        ids = [sid for sid, sub in window.model.subchannels.items() if sub.sub_type == 'interior'][:2]
        assert len(ids) == 2
        window.model.selected_subchannels = set(ids); window.switch_to_mesh_mode()
        window.base_params = replace(window.base_params, ni=9, nj=9, nz=1, law='uniform', mode='shape_count')
        window.mesh_subpanel.apply_params(window.base_params)
        window.on_build_multiblock_mesh()
        assert window.can_export_mesh()
        result = window.current_mesh_result
        assert result.complete and len(result.blocks) == 12
        report['checks'].append('Full mesh build for two regular subchannels')
        from meshbuilder.geometry.diagnostics import diagnose
        geometry = diagnose(window.model)
        assert numpy.isfinite(geometry.gap_lower)
        report['checks'].append('Shapely geometry diagnostics')
        from meshbuilder.physics.fluid_properties import water_iapws97
        fluid = water_iapws97(290, 16.2)
        assert fluid['density'] > 700
        report['checks'].append('IAPWS water properties')
        with tempfile.TemporaryDirectory(prefix='meshBuilder проверка ') as directory:
            root = Path(directory)
            from meshbuilder.bundle.bundle_project import capture_project, save_project, load_project
            project = root / 'Проект сборки.json'
            save_project(capture_project(window), project)
            loaded = load_project(project)
            assert loaded.data['geometry']
            report['checks'].append('Project save/load with a Cyrillic path')
            from meshbuilder.meshing.mesh_subchannel import export_subchannel_plot3d
            xyz = root / 'mesh.xyz'; export_subchannel_plot3d(result, xyz)
            assert xyz.stat().st_size > 1000
            from meshbuilder.starccm.starccm_export_dialog import StarCcmExportDialog
            dialog = StarCcmExportDialog(mesh_result=result, bundle_model=window.model, fluid_props=fluid)
            windows.append(dialog)
            from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
            code = generate_starccm_java_macro('mesh.xyz', result, window.model, dialog.read_fluid(), dialog.yplus_data, dialog.read_options())
            assert 'class setup_starccm_subchannels' in code
            report['checks'].append('Plot3D and STAR setup macro export')
            dialog.rb_inter_fuse.setChecked(True); dialog.rb_wall_60.setChecked(True)
            dialog.rb_turb_srh.setChecked(True)
            for field in dialog._heat_fields.values(): field.setValue(10000.)
            dialog.heat_enabled.setChecked(True); dialog.tdc_enabled.setChecked(True)
            dialog._pairs = [dict(first='Inlet', second='Outlet', kind='fully_developed', mass_flow=.1, mass_flow_auto=True)]
            from meshbuilder.starccm.tdc.starccm_tdc_export import write_bundle
            (root / 'tdc').mkdir()
            paths = write_bundle(root / 'tdc', 'mesh.xyz', result, window.model, dialog.read_fluid(), dialog.yplus_data, dialog.read_options(), lambda *args: None)
            assert len(paths) == 5 and all(p.is_file() for p in paths)
            assert 'class TDC_Hybrid' in paths[2].read_text(encoding='utf-8')
            from meshbuilder.starccm.starccm_tmc_export import render_tmc_macro, TMC_DEFAULTS
            assert 'class TMC_Hybrid' in render_tmc_macro(TMC_DEFAULTS)
            report['checks'].append('TDC export, bundled help and Java templates')
            window.apply_bundle_project(loaded)
            assert window.model.selected_subchannels == set(ids)
        report['ok'] = True
    except Exception:
        report['error'] = traceback.format_exc()
    finally:
        for window in reversed(windows):
            window.hide(); window.deleteLater()
        if windows:
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1
