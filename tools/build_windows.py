"""Build a portable Windows folder and ZIP from an explicit application checkout."""
import argparse
import ast
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import zipfile

TOOLS_ROOT = Path(__file__).resolve().parents[1]


def application_version(source):
    tree = ast.parse((source / 'meshbuilder' / '__init__.py').read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '__version__' for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError('Application version is missing')


def commit(folder):
    return subprocess.check_output(['git', '-C', str(folder), 'rev-parse', 'HEAD'], text=True).strip()


def archive_folder(folder, output, app_version):
    archive = output / f'meshBuilder-v{app_version}-windows-x64.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as target:
        for file in sorted(folder.rglob('*')):
            if file.is_file():
                target.write(file, Path(folder.name) / file.relative_to(folder))
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    checksum = archive.with_suffix('.zip.sha256')
    checksum.write_text(f'{digest}  {archive.name}\n', encoding='utf-8')
    return archive, checksum


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=TOOLS_ROOT)
    parser.add_argument('--output', type=Path, default=TOOLS_ROOT / 'dist')
    parser.add_argument('--work', type=Path, default=TOOLS_ROOT / 'build' / 'pyinstaller')
    parser.add_argument('--release-tag', default='')
    args = parser.parse_args(argv)
    if sys.platform != 'win32' or struct.calcsize('P') != 8 or platform.machine().lower() not in ('amd64', 'x86_64'):
        parser.error('Build on Windows x64 with 64-bit Python 3.11')
    source, output, work = args.source.resolve(), args.output.resolve(), args.work.resolve()
    app_version = application_version(source)
    if args.release_tag and args.release_tag != f'v{app_version}':
        parser.error('Release tag does not match the application version')
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MESHBUILDER_SOURCE_ROOT=str(source), PYTHONPATH=str(source))
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    '--distpath', str(output), '--workpath', str(work),
                    str(TOOLS_ROOT / 'packaging' / 'windows' / 'meshBuilder.spec')], env=env, cwd=source, check=True)
    folder = output / 'meshBuilder'
    shutil.copy2(TOOLS_ROOT / 'packaging' / 'windows' / 'WINDOWS_START.txt', folder)
    manifest = dict(applicationVersion=app_version, applicationCommit=commit(source),
                    packagingCommit=commit(TOOLS_ROOT), releaseTag=args.release_tag,
                    python=sys.version, platform=platform.platform(),
                    dependencies={name: version(name) for name in
                                  ('pyinstaller', 'pyinstaller-hooks-contrib', 'numpy', 'scipy',
                                   'matplotlib', 'PySide6', 'shapely', 'iapws')})
    (folder / 'BUILD_INFO.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    archive, checksum = archive_folder(folder, output, app_version)
    print(archive); print(checksum)


if __name__ == '__main__':
    main()
