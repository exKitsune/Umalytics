"""Exercise the real signed updater with deterministic byte ranges and no live app."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'desktop'))
import update_blocks
import update_transfer
import updater

KEY = Ed25519PrivateKey.generate()
PUBLIC = KEY.public_key().public_bytes_raw()
OLD = random.Random(7).randbytes(3 * 1024 * 1024)
NEW = b'MZ new header' + OLD[:1520000] + b'insert' + OLD[1520150:] + b'footer'
BLOCKS = update_blocks.sign_map(NEW, KEY)
MANIFEST = dict(schemaVersion=1, version='0.3.0', buildNumber=1, commit='a' * 40,
                filename='Umalytics.exe', bytes=len(NEW), sha256=hashlib.sha256(NEW).hexdigest(),
                dataSha256='b' * 64, releaseUrl=updater.REPOSITORY + '/releases/tag/v0.3.0')


class Reply(io.BytesIO):
    def __init__(self, url, data, status=200):
        super().__init__(data)
        self.url, self.status = url, status
        self.headers = {'Content-Length': str(len(data))}

    def geturl(self):
        return self.url


class Release:
    def __init__(self):
        self.blocks, self.payload = BLOCKS, NEW
        self.mode = ''
        self.drops = 0
        self.requests = []

    def open(self, req, timeout):
        url = req.full_url
        raw = json.dumps(MANIFEST).encode()
        if url == updater.LATEST + 'release-manifest.json':
            return Reply(url, raw)
        if url == updater.LATEST + 'release-manifest.sig':
            return Reply(url, base64.b64encode(KEY.sign(raw)))
        base = updater.REPOSITORY + '/releases/download/v0.3.0/'
        if url == base + 'Umalytics.blocks':
            if self.blocks is None:
                raise HTTPError(url, 404, 'missing', {}, None)
            return Reply(url, self.blocks)
        assert url == base + 'Umalytics.exe'
        request = req.get_header('Range')
        self.requests.append(request)
        if request and self.mode == '416':
            raise HTTPError(url, 416, 'range refused', {}, None)
        if request and self.mode != 'ignore':
            start, end = map(int, request.removeprefix('bytes=').split('-'))
            assert 0 <= start <= end < len(self.payload)
            response = Reply(url, self.payload[start:end+1], 206)
            if self.mode == 'wrong':
                start += 1
            response.headers['Content-Range'] = f'bytes {start}-{end}/{len(self.payload)}'
        else:
            response = Reply(url, self.payload)
        if self.drops:
            self.drops -= 1
            response.truncate(1000)
        return response


class TransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.exe = self.root / 'Umalytics.exe'
        self.exe.write_bytes(OLD)
        self.folder = self.root / 'cache/update'
        self.partial = self.folder / 'Umalytics.exe.partial'
        self.marker = self.folder / 'download.sha256'
        self.stage = self.folder / 'Umalytics.exe'
        self.server = Release()

    def install(self, success=True):
        controller = updater.UpdateController(self.root, self.exe, ROOT, opener=self.server)
        # Pin the starting installation independently of the checkout version.
        controller.version, controller.build = '0.2.104', 104
        controller.public_key = PUBLIC
        launches = []
        controller._handoff = lambda *args: launches.append(args)
        controller._run(True)
        status = controller.status()
        self.assertEqual(len(launches), int(success), status)
        self.assertEqual(self.exe.read_bytes(), OLD)
        if success:
            self.assertEqual(self.stage.read_bytes(), NEW)
            self.assertFalse(self.partial.exists() or self.marker.exists())
        else:
            self.assertEqual(status['phase'], 'error')
            self.assertFalse(self.stage.exists())
        return status

    def save(self, data):
        self.folder.mkdir(parents=True)
        self.partial.write_bytes(data)
        self.marker.write_bytes(bytes.fromhex(MANIFEST['sha256']))

    def test_shifted_blocks_and_resume_inside_local_span(self):
        self.save(NEW[:600000])
        status = self.install()
        self.assertGreater(status['downloadReused'], len(NEW) * .75)
        self.assertLess(status['downloadResumed'], 600000)
        self.assertEqual(status['downloadTotal'], status['downloadBytes'])
        self.assertEqual(status['downloadTotal'] + status['downloadReused'], len(NEW))
        self.assertTrue(all(self.server.requests))

    def test_partial_saved_across_controller_restart(self):
        self.server.drops = 3
        failed = self.install(False)
        self.assertEqual(failed['downloadStage'], 'paused')
        self.assertTrue(failed['canResume'])
        self.assertEqual(self.partial.read_bytes(), NEW[:3000])
        status = self.install()
        self.assertTrue(self.server.requests[3].startswith('bytes=3000-'))
        self.assertEqual(status['downloadResumed'], 3000)

    def test_one_interruption_reconnects_at_correct_byte(self):
        self.server.drops = 1
        self.install()
        self.assertTrue(self.server.requests[1].startswith('bytes=1000-'))

    def test_prefix_from_another_release_is_discarded(self):
        self.save(b'stale')
        self.marker.write_bytes(b'!' * 32)
        self.server.blocks = None
        self.assertEqual(self.install()['downloadResumed'], 0)
        self.assertEqual(self.server.requests, [None])

    def test_corrupt_prefix_gets_one_clean_download(self):
        self.save(b'broken' + NEW[6:800000])
        self.assertEqual(self.install()['downloadReused'], 0)
        self.assertIsNone(self.server.requests[-1])

    def test_no_ranges_or_bad_content_range(self):
        for mode in ['ignore', '416', 'wrong']:
            with self.subTest(mode=mode):
                self.server.mode = mode
                self.server.requests.clear()
                self.assertEqual(self.install()['downloadReused'], 0)
                self.assertTrue(self.server.requests[0])
                self.assertEqual(self.server.requests[1:], [] if mode == 'ignore' else [None])

    def test_invalid_maps_fall_back_to_segmented_transfer(self):
        with patch.object(update_transfer, 'RANGE_SIZE', 1024 * 1024):
            for blocks in [None, BLOCKS[:-1] + bytes([BLOCKS[-1] ^ 1]),
                           update_blocks.sign_map(OLD, KEY), b'X' * 50000]:
                self.server.blocks = blocks
                self.server.requests.clear()
                self.assertEqual(self.install()['downloadReused'], 0)
                self.assertEqual(self.server.requests[0], 'bytes=0-1048575')
                self.assertEqual(self.server.requests[-1], f'bytes=2097152-{len(NEW)-1}')
                self.assertEqual(len(self.server.requests), 3)

    def test_wrong_executable_is_never_handed_off(self):
        self.server.payload = b'X' * len(NEW)
        self.install(False)
        self.assertFalse(self.partial.exists())
        self.assertEqual(self.server.requests.count(None), 1)

    def test_hardlinked_prefix_is_never_modified(self):
        self.save(NEW[:100])
        self.partial.unlink()
        os.link(self.exe, self.partial)
        self.install(False)
        self.assertFalse(self.server.requests)

    def test_progress_does_not_count_resume_or_copies_as_speed(self):
        samples = []
        progress = update_transfer.Progress(lambda *args: samples.append(args))
        with patch.object(update_transfer.time, 'monotonic', side_effect=[10, 11, 11]):
            progress.reset([(0, 4000, 0), (4000, 8000, None)], 5000)
            progress.received(2000)
        self.assertEqual(samples[-1], ('transfer', 3000, 4000, 4000, 1000, 2000))


if __name__ == '__main__':
    unittest.main()
