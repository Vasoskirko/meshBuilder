"""Portable unittest runner with a process deadline, live log and stack diagnostics."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading

CHILD = r'''
import sys, threading, traceback, unittest

def stacks():
    while not threading.Event().wait(60):
        for ident, frame in sys._current_frames().items():
            print(f"Thread {ident}:", file=sys.stderr, flush=True)
            traceback.print_stack(frame, file=sys.stderr)
threading.Thread(target=stacks, daemon=True).start()
unittest.main(module=None, argv=["unittest", "discover", *sys.argv[1:]])
'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', default='unittest.log')
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--start-directory', default='tests')
    parser.add_argument('--pattern', default='test*.py')
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    expired = threading.Event()
    env = dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1')
    command = [sys.executable, '-u', '-X', 'faulthandler', '-c', CHILD,
               '-s', args.start_directory, '-p', args.pattern, '-v']
    with Path(args.log).open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding='utf-8', errors='replace', env=env,
                                   start_new_session=os.name != 'nt')

        def terminate():
            if process.poll() is not None:
                return
            expired.set()
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                if process.poll() is None:
                    process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        timer = threading.Timer(args.timeout, terminate)
        timer.daemon = True
        timer.start()
        try:
            for line in process.stdout:
                log.write(line); log.flush()
                print(line, end='', flush=True)
            result = process.wait()
        finally:
            timer.cancel()
            process.stdout.close()
            if process.poll() is None:
                terminate(); process.wait()
        if expired.is_set():
            message = f'Regression timeout after {args.timeout:g} seconds (exit 124).\n'
            log.write(message); print(message, end='', flush=True)
            return 124
        return result if result >= 0 else 128 - result


if __name__ == '__main__':
    raise SystemExit(main())
