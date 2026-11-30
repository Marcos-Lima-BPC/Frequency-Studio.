"""Execução cancelável de ferramentas multimídia."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event, Thread


class Cancelled(Exception):
    pass


FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0


def binary(name):
    executable = name + ('.exe' if os.name == 'nt' else '')
    roots = (Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])),
             Path(sys.executable).parent)
    for root in roots:
        path = root / 'bin' / executable
        if path.is_file():
            return str(path)
    found = shutil.which(executable)
    if not found:
        raise RuntimeError(f'Instale {name} e adicione-o ao PATH ou à pasta bin/.')
    return found


def process(args, cancel=None, *, progress=None, log=None):
    cancel = cancel or Event()
    if cancel.is_set():
        raise Cancelled()
    if log is not None:
        with Path(log).open('a', encoding='utf-8') as file:
            file.write('\n' + json.dumps(args, ensure_ascii=False) + '\n')
    p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, creationflags=FLAGS)
    done = Event()

    def monitor():
        while not done.wait(.08):
            if cancel.is_set() and p.poll() is None:
                p.terminate()
                if not done.wait(2) and p.poll() is None:
                    p.kill()
                break

    watcher = Thread(target=monitor, daemon=True)
    watcher.start()
    stderr = []
    drain = Thread(target=lambda: stderr.extend(iter(p.stderr.readline, b'')), daemon=True)
    drain.start()
    output = bytearray()
    try:
        for line in iter(p.stdout.readline, b''):
            if progress is None:
                output.extend(line)
            elif line.startswith(b'out_time_us='):
                try:
                    progress(int(line.split(b'=', 1)[1]) / 1e6)
                except ValueError:
                    pass
        code = p.wait()
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        done.set()
        watcher.join()
        drain.join()
        p.stdout.close()
        p.stderr.close()
    errors = b''.join(stderr).decode('utf-8', 'replace')
    if log is not None:
        with Path(log).open('a', encoding='utf-8') as file:
            file.write(errors)
    if cancel.is_set():
        raise Cancelled()
    if code:
        raise RuntimeError(f'{Path(args[0]).name}: {errors[-3500:]}')
    return bytes(output), errors


def ffmpeg(*args, **kwargs):
    return process([binary('ffmpeg'), '-hide_banner', '-nostdin', '-y', '-filter_threads', '2', '-filter_complex_threads', '2',
                    *map(str, args)], **kwargs)


def probe(path, cancel=None):
    output, _ = process([binary('ffprobe'), '-v', 'error', '-show_streams', '-show_format',
                         '-of', 'json', str(path)], cancel)
    return json.loads(output)
