#!/usr/bin/env python3
"""Exercise archive rejection and Dokku outcome handling without root/Dokku."""
import importlib.util
import io
import os
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if os.name == 'nt':  # plan 33b: deploy.py runs on the Linux VPS host only (fcntl locks)
    print('net_deploy: skipped on Windows (Linux-only deploy tool)')
    sys.exit(77)
spec = importlib.util.spec_from_file_location('deploy_net', ROOT/'deploy/road-rash-net/deploy.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='rr-net-deploy-test-')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'archive.tar.gz'
        binary = bytearray(20)
        binary[:4] = b'\x7fELF'; binary[4] = 2; binary[18] = 62
        self.files = {'rr-netd': bytes(binary), 'Dockerfile': b'FROM debian:bookworm-slim',
                      'app.json': json.dumps({'healthchecks': {'web': [dict(type='startup', port=8081, path='/net/health')]}}).encode()}
        self.write()

    def write(self, extra=None):
        with tarfile.open(self.path, 'w:gz') as archive:
            directory = tarfile.TarInfo('.'); directory.type = tarfile.DIRTYPE; archive.addfile(directory)
            for name, data in self.files.items():
                info = tarfile.TarInfo('./'+name); info.size = len(data); info.mode = 0o755 if name == 'rr-netd' else 0o644
                archive.addfile(info, io.BytesIO(data))
            if extra:
                archive.addfile(extra)

    SKIP = ("No changes detected, skipping git commit\n"
            "Call 'ps:rebuild' on app to rebuild the app from existing source")

    def publish(self, code, output, ids=('old', 'old')):
        ids = iter(ids); calls = []
        def invoke(args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, code, stdout=output)
        module.publish_archive(self.path, current=lambda: next(ids), invoke=invoke)
        return calls

    def test_deploys_only_this_app(self):
        calls = self.publish(0, '', ('old', 'new'))
        self.assertEqual(calls, [['/usr/bin/dokku', 'git:from-archive', module.APP, '--']])

    def test_identical_archive_is_success(self):
        self.assertEqual(len(self.publish(1, self.SKIP)), 1)

    def test_identical_archive_without_running_container_fails(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(1, self.SKIP, ('', ''))

    def test_other_failure_propagates(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(1, 'build failed')

    def test_skip_marker_with_changed_container_is_not_ignored(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(1, self.SKIP, ('old', 'new'))

    def test_valid_archive_is_published(self):
        published = []
        module.deploy(self.path, published.append)
        self.assertEqual(published, [self.path])

    def test_links_rejected_before_mutation(self):
        extra = tarfile.TarInfo('./escape'); extra.type = tarfile.SYMTYPE; extra.linkname = '/etc/passwd'
        self.write(extra); published = []
        with self.assertRaises(ValueError):
            module.deploy(self.path, published.append)
        self.assertEqual(published, [])

    def test_missing_health_rejected(self):
        self.files['app.json'] = b'{"healthchecks":{"web":[]}}'; self.write()
        with self.assertRaisesRegex(ValueError, 'healthcheck'):
            module.validate_archive(self.path)


if __name__ == '__main__':
    unittest.main()
