"""Verify portable archive integrity and the same smoke scenario before freezing."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class WindowsPackagingTests(unittest.TestCase):
    def test_archive_contains_internal_files_and_matching_checksum(self):
        spec = importlib.util.spec_from_file_location('build_windows', ROOT / 'tools' / 'build_windows.py')
        build = importlib.util.module_from_spec(spec); spec.loader.exec_module(build)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); app = root / 'meshBuilder'
            (app / '_internal').mkdir(parents=True)
            (app / 'meshBuilder.exe').write_bytes(b'archive fixture')
            (app / '_internal' / 'данные.txt').write_text('проверка', encoding='utf-8')
            archive, checksum = build.archive_folder(app, root, '0.1.0')
            with zipfile.ZipFile(archive) as packed:
                self.assertEqual(set(packed.namelist()), {'meshBuilder/meshBuilder.exe', 'meshBuilder/_internal/данные.txt'})
                self.assertEqual(packed.read('meshBuilder/_internal/данные.txt').decode('utf-8'), 'проверка')
            self.assertEqual(checksum.read_text(encoding='utf-8').split()[0], hashlib.sha256(archive.read_bytes()).hexdigest())

    def test_distribution_smoke_builds_saves_and_exports_using_source(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / 'smoke.json'
            code = 'import sys;sys.path.insert(0,sys.argv[1]);from frozen_smoke import run;from pathlib import Path;raise SystemExit(run(Path(sys.argv[2]),require_frozen=False))'
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_API='pyside6', MPLBACKEND='QtAgg')
            result = subprocess.run([sys.executable, '-c', code, str(ROOT / 'packaging' / 'windows'), str(report)],
                                    cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60)
            self.assertEqual(result.returncode, 0, (report.read_text(encoding='utf-8') if report.exists() else '') + result.stdout + result.stderr)
            data = json.loads(report.read_text(encoding='utf-8'))
            self.assertTrue(data['ok']); self.assertGreaterEqual(len(data['checks']), 7)
