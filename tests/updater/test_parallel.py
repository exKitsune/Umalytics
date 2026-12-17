"""Exercise the download scheduler and HTTPS reuse without a remote release."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop'))
import update_http
from update_transfer import MIB, RangePolicy, Transfer
from updater import REPOSITORY, validated_url

URL = REPOSITORY + '/releases/download/v0.3.0/Umalytics.exe'
CDN = 'https://release-assets.githubusercontent.com/test?temporary=yes'
# Distinct bytes at every 256 KiB boundary catch misordered segments.
DATA = b''.join(bytes([i]) * (MIB // 4) for i in range(104))
MANIFEST = dict(bytes=len(DATA), sha256=hashlib.sha256(DATA).hexdigest())
FULL = [(0, len(DATA), None)]
DELTA = [(0, 6*MIB, None), (6*MIB, 10*MIB, 0), (10*MIB, len(DATA), None)]


class Response(io.BytesIO):
    def __init__(self, data=b'', status=206, **headers):
        super().__init__(data)
        self.status = status
        self.headers = {'Content-Length': str(len(data)), **headers}

    def geturl(self):
        return self.url


class Site:
    """Stand in for HTTPSConnection, including a distinct GitHub redirect."""
    def __init__(self, mode):
        self.mode = mode
        self.lock = threading.Lock()
        self.requests = []
        self.connections = []
        self.redirects = 0
        self.workers = threading.Barrier(4, timeout=5)

    def connect(self, host, timeout, context):
        site = self

        class Connection:
            def __init__(self):
                self.host = host
                self.sock = self
                self.timeout = timeout

            def settimeout(self, value):
                self.timeout = value

            def request(self, method, path, headers):
                assert method == 'GET' and self.sock and headers['Accept-Encoding'] == 'identity'
                self.path = path
                self.requested = headers.get('Range')

            def getresponse(self):
                return site.respond(self)

            def close(self):
                self.sock = None

        with self.lock:
            conn = Connection()
            self.connections.append(conn)
            return conn

    def respond(self, conn):
        if conn.host == 'github.com':
            assert conn.path == '/exKitsune/Umalytics/releases/download/v0.3.0/Umalytics.exe'
            self.redirects += 1
            dest = 'https://untrusted.invalid/update' if self.mode == 'unsafe' else CDN
            return Response(status=302, Location=dest)
        assert conn.host == 'release-assets.githubusercontent.com' and conn.path == '/test?temporary=yes'
        if not conn.requested:
            self.requests.append((0, len(DATA), conn, False))
            return Response(DATA, status=200)
        start, end = map(int, conn.requested[6:].split('-'))
        end += 1
        with self.lock:
            self.requests.append((start, end, conn, conn.timeout))
            index = len(self.requests)
        if self.mode in ('slow', 'parallel') and index <= 4:
            self.workers.wait()
        if self.mode == 'expired' and index == 1:
            return Response(status=403)
        if self.mode == 'ignored':
            return Response(DATA, status=200)
        if self.mode == 'timeout' and index == 1:
            raise TimeoutError
        if self.mode == 'bad-range':
            return Response(b'xyz', **{'Content-Range': 'bytes 0-2/3'})
        response = Response(DATA[start:end], **{'Content-Range': f'bytes {start}-{end-1}/{len(DATA)}'})
        if self.mode == 'slow' and start == 0:
            # Provide a single slow block. Faster peers finish out of order.
            time.sleep(.85)
        if self.mode == 'interrupted' and start < 3 * 1000:
            response.truncate(1000)
        if self.mode == 'corrupt' and start == 0:
            response.write(b'!')
            response.seek(0)
        return response


class ParallelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / 'old'
        self.source.write_bytes(DATA[6*MIB:10*MIB])
        self.staging = Path(temp.name) / 'partial'

    def transfer(self, plan, mode, failure=None, resume=False):
        if not resume:
            self.staging.unlink(missing_ok=True)
        site = Site(mode)
        reports = []
        transfer = Transfer(MANIFEST, URL, None, validated_url, threading.Event(),
                            lambda *s: reports.append(s), 10, time.monotonic() + 30)
        with patch.object(update_http, 'HTTPSConnection', site.connect):
            if failure:
                with self.assertRaisesRegex(ValueError, failure):
                    transfer.run(self.staging, self.source, plan)
            else:
                transfer.run(self.staging, self.source, plan)
                self.assertEqual(self.staging.read_bytes(), DATA)
                self.assertEqual(reports[-1][0], 'verifying')
                self.assertEqual(reports[-1][1], reports[-1][2])
        self.assertTrue(all(not c.sock for c in site.connections))
        self.assertIsNone(transfer.pool.destination)
        self.assertLessEqual(transfer.stats['peak'], 4)
        return site, transfer

    def test_four_connections_reuse_and_order(self):
        for plan in (FULL, DELTA):
            with self.subTest(delta=plan == DELTA):
                site, result = self.transfer(plan, 'parallel')
                self.assertEqual(result.stats['peak'], 4)
                self.assertEqual(site.redirects, 1)
                self.assertEqual(result.stats['connections'], 5)  # GitHub plus four workers
                self.assertGreater(result.stats['reused'], 0)
                self.assertEqual(sum(b-a for a, b, *_ in site.requests), result.progress.total)
                self.assertEqual(result.progress.reused, 4*MIB if plan == DELTA else 0)

    def test_slow_peer_uses_new_socket_and_keeps_bytes(self):
        for plan in (FULL, DELTA):
            with self.subTest(delta=plan == DELTA):
                site, result = self.transfer(plan, 'slow')
                self.assertEqual(result.stats['recoveries'], 1)
                first, next_part = sorted(site.requests, key=lambda row: row[0])[:2]
                self.assertEqual(next_part[0], MIB // 4)
                self.assertEqual(first[1], next_part[1])
                self.assertIsNot(first[2], next_part[2])
                self.assertEqual(result.progress.downloaded + result.progress.reused, len(DATA))

    def test_failed_worker_saves_only_contiguous_prefix(self):
        for plan in (FULL, DELTA):
            with self.subTest(delta=plan == DELTA):
                _, failed = self.transfer(plan, 'interrupted', 'Download interrupted')
                self.assertEqual(self.staging.read_bytes(), DATA[:3000])
                self.assertEqual(failed.progress.downloaded, 3000)
                site, fresh = self.transfer(plan, 'valid', resume=True)
                self.assertEqual(min(row[0] for row in site.requests), 3000)
                self.assertEqual(fresh.progress.resumed, 3000)

    def test_fallback_after_invalid_or_ignored_range(self):
        for mode in ('ignored', 'bad-range'):
            site, result = self.transfer(DELTA, mode)
            self.assertEqual(sum(not row[3] for row in site.requests), 1)
            self.assertEqual(result.progress.reused, 0)

    def test_timeout_retries_without_reusing_broken_connection(self):
        site, result = self.transfer(FULL, 'timeout')
        self.assertEqual(result.stats['retries'], 1)
        start, end, conn, _ = site.requests[0]
        retry = next(row for row in site.requests[1:] if row[:2] == (start, end))
        self.assertIsNot(conn, retry[2])
        self.assertGreater(retry[3], site.requests[0][3])

    def test_redirects_and_expiry(self):
        site, _ = self.transfer(FULL, 'unsafe', 'redirect host')
        self.assertFalse(site.requests)
        site, _ = self.transfer(FULL, 'expired')
        self.assertGreaterEqual(site.redirects, 2)

    def test_corrupt_parallel_transfer_rejected(self):
        for plan in (FULL, DELTA):
            self.transfer(plan, 'corrupt', 'verification failed')
            self.assertEqual(self.staging.stat().st_size, 0)

    def test_adaptation_and_bounded_recovery(self):
        policy = RangePolicy()
        self.assertEqual(policy.size(), 4*MIB)
        policy.completed(4*MIB, .1)
        self.assertEqual(policy.size(), 12*MIB)
        for _ in range(8):
            policy.completed(MIB, 2)
        self.assertEqual(policy.size(), MIB)
        self.assertFalse(policy.replace_slow(MIB, 2, 4*MIB))
        policy.completed(4*MIB, .1)
        self.assertFalse(policy.replace_slow(MIB, .1, 4*MIB))
        self.assertFalse(policy.replace_slow(MIB, 1, 1000))
        self.assertEqual(sum(policy.replace_slow(MIB, 1, 4*MIB) for _ in range(10)), 4)


if __name__ == '__main__':
    unittest.main()
