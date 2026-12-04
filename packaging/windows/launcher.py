"""Windowed entry point; the application itself stays identical to the source tag."""
import os
from pathlib import Path
import sys
import tempfile
import traceback


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--smoke-test':
        try:
            from frozen_smoke import run
            return run(Path(sys.argv[2]))
        except Exception:
            import json
            Path(sys.argv[2]).write_text(json.dumps({'ok': False, 'error': traceback.format_exc()}, ensure_ascii=False), encoding='utf-8')
            return 1
    folder = Path(os.environ.get('LOCALAPPDATA', tempfile.gettempdir())) / 'meshBuilder'
    log_path = folder / 'meshBuilder.log'
    try:
        folder.mkdir(parents=True, exist_ok=True)
        log = log_path.open('w', encoding='utf-8', buffering=1)
    except OSError:
        log = open(os.devnull, 'w', encoding='utf-8')
    for name in ('stdout', 'stderr'):
        if getattr(sys, name) is None:
            setattr(sys, name, log)
    try:
        from meshbuilder.bundle.bundle_subchannel_builder import main as application
        application()
        return 0
    except Exception:
        error = traceback.format_exc()
        log.write(error); log.flush()
        if os.name == 'nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f'Не удалось запустить meshBuilder.\nЖурнал: {log_path}\n\n{error}', 'meshBuilder', 0x10)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
