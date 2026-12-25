#!/usr/bin/python3 -I
"""Deploy only road-rash-net from a code archive on stdin, keeping health checks.

Runs as root on vaayu through the rr-net-deploy login shell (see README.md).
vaayu has no public UDP, so the server runs with RR_NETD_RTC=0 and every client
uses WebSocket. Nothing here publishes a port.
"""
import fcntl
import gzip
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

APP = 'road-rash-net'


def validate_archive(path):
    with gzip.open(path, 'rb') as compressed:
        raw=compressed.read(17*1024*1024+1)
    if len(raw)>17*1024*1024:
        raise ValueError('expanded archive too large')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        files = {m.name.removeprefix('./'): m for m in archive.getmembers() if m.isfile()}
        if set(files) != {'Dockerfile', 'app.json', 'rr-netd'}:
            raise ValueError('expected code-only rr-netd archive')
        if any(not m.isfile() and not (m.isdir() and m.name in ('.', './')) for m in archive.getmembers()):
            raise ValueError('links and extra directories are not deployment inputs')
        if sum(m.size for m in files.values()) > 16 * 1024 * 1024:
            raise ValueError('deployment archive too large')
        if len(archive.getmembers()) != 4 or not files['rr-netd'].mode & 0o111:
            raise ValueError('duplicate archive member or non-executable daemon')
        binary = archive.extractfile(files['rr-netd']).read(20)
        if binary[:4] != b'\x7fELF' or binary[4] != 2 or int.from_bytes(binary[18:20], 'little') != 62:
            raise ValueError('expected Linux x86-64 executable')
        checks = json.load(archive.extractfile(files['app.json']))['healthchecks']['web']
        if not any(c.get('type') == 'startup' and c.get('port') == 8081 and c.get('path') == '/net/health' for c in checks):
            raise ValueError('startup healthcheck required')


def container_id():
    return subprocess.check_output(['/usr/bin/docker', 'ps', '--filter',
        r'name=^/road-rash-net\.web\.1$', '--format', '{{.ID}}'], text=True).strip()


def stream_command(args, *, stdin=None, cwd='/', check=False):
    # Preserve live build output without retaining an unbounded log in memory.
    tail=''
    with subprocess.Popen(args, stdin=stdin, cwd=cwd, text=True, errors='replace',
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        while chunk:=child.stdout.read(4096):
            print(chunk,end='',flush=True)
            tail=(tail+chunk)[-4096:]
        result=subprocess.CompletedProcess(args,child.wait(),stdout=tail)
    if check:
        result.check_returncode()
    return result


def publish_archive(path, current=container_id, invoke=stream_command):
    before=current()
    with open(path, 'rb') as archive:
        result=invoke(['/usr/bin/dokku', 'git:from-archive', APP, '--'], stdin=archive,
                      cwd='/')
    # Dokku 0.38.25 returns 1 for its explicit identical-tree skip. Accept only
    # that exact outcome, with the healthy container still running; real errors
    # must propagate.
    skipped=(result.returncode==1 and before and current()==before
             and 'No changes detected, skipping git commit' in result.stdout
             and "Call 'ps:rebuild' on app to rebuild the app from existing source" in result.stdout)
    if not skipped:
        result.check_returncode()


def deploy(path, publish=publish_archive):
    validate_archive(path)
    publish(path)


def main():
    state=Path('/var/lib/road-rash-net-deploy')
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink() or state.stat().st_uid!=0 or state.stat().st_mode & 0o077:
        raise ValueError('deployment lock directory must be root-private')
    with open(state/'lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with tempfile.TemporaryDirectory(prefix='road-rash-net-deploy-') as directory:
            archive = Path(directory) / 'code.tar.gz'
            # A deploy credential must not cause an unbounded disk write.
            data = sys.stdin.buffer.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024:
                raise ValueError('compressed deployment archive too large')
            archive.write_bytes(data)
            deploy(archive)


if __name__ == '__main__':
    main()
