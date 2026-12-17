"""Build a verified executable in order, with a resumable on-disk prefix."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
from http.client import HTTPException
import os
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request

if __package__:
    from .update_http import AssetConnections
else:
    from update_http import AssetConnections

MIB = 1024 * 1024
RANGE_SIZE = 12 * MIB
BUFFER = MIB // 4
WORKERS = 4
PARALLEL_THRESHOLD = 4 * MIB


class RangePolicy:
    """Use recent throughput to bound request overhead and tail latency."""
    def __init__(self):
        self.rates = deque(maxlen=WORKERS * 2)
        self.lock = threading.Lock()
        self.recoveries = 0

    def completed(self, size, elapsed):
        # Tiny holes in a delta mostly measure latency.
        if size >= MIB and elapsed > 0:
            with self.lock:
                self.rates.append(size / elapsed)

    def size(self):
        with self.lock:
            # Target about half a second of payload on a typical connection.
            rates = sorted(self.rates)
            estimate = rates[len(rates) // 2] / 2 if rates else 4 * MIB
        return min(RANGE_SIZE, max(MIB, int(estimate / BUFFER) * BUFFER))

    def replace_slow(self, received, elapsed, remaining):
        if elapsed < .7 or remaining < BUFFER:
            return False
        speed = received / elapsed
        with self.lock:
            # A uniformly slow link should not churn through connections.
            # Switch only when a peer has shown a materially faster route.
            if (self.recoveries >= WORKERS or remaining < speed * .45
                    or max(self.rates, default=0) < max(4 * MIB, speed * 4)):
                return False
            self.recoveries += 1
            return True


class RangeUnsupported(Exception):
    pass


class Interrupted(Exception):
    pass


class SlowConnection(Exception):
    pass


class Progress:
    """Track only network bytes. Reused bytes and a saved prefix are not speed samples."""
    def __init__(self, report):
        self.report = report
        self.lock = threading.Lock()

    def reset(self, plan, resume, stage='transfer'):
        self.reused = sum(end - start for start, end, src in plan if src is not None)
        self.total = plan[-1][1] - self.reused
        self.downloaded = sum(max(0, min(end, resume) - start)
                              for start, end, src in plan if src is None)
        self.resumed = self.downloaded
        self.samples = deque()
        self.publish(stage)

    def publish(self, stage='transfer'):
        with self.lock:
            self._publish(stage)

    def _publish(self, stage):
        now = time.monotonic()
        while len(self.samples) > 1 and self.samples[1][0] < now - 5:
            self.samples.popleft()
        self.samples.append((now, self.downloaded))
        start, initial = self.samples[0]
        rate = (self.downloaded - initial) / (now - start) if now - start >= .25 else 0
        self.report(stage, self.downloaded, self.total, self.reused, self.resumed, rate)

    def received(self, size):
        with self.lock:
            self.downloaded += size
            if time.monotonic() - self.samples[-1][0] >= .1:
                self._publish('transfer')


class Transfer:
    def __init__(self, manifest, asset, opener, validate, closed, report, timeout, deadline):
        self.size = manifest['bytes']
        self.sha256 = manifest['sha256']
        self.asset = validate(asset)
        self.opener = opener
        self.validate = validate
        self.closed = closed
        self.progress = Progress(report)
        self.timeout = timeout
        self.deadline = deadline
        self.full = [(0, self.size, None)]
        self.pool = None if opener is not None else AssetConnections(self.asset, validate, timeout)
        self.policy = RangePolicy()
        self.stopped = threading.Event()
        self.stats = dict(requests=0, peak=0, retries=0, smallest=RANGE_SIZE, largest=0)
        self.active = 0
        self.lock = threading.Lock()

    def check(self):
        if self.closed.is_set() or self.stopped.is_set():
            raise ValueError('Update download was cancelled.')
        if time.monotonic() > self.deadline:
            raise ValueError('Release executable download timed out.')

    def open(self, start, end, watch):
        headers = {'User-Agent': 'Umalytics-release-client', 'Accept': 'application/octet-stream',
                   'Accept-Encoding': 'identity'}
        if start or end != self.size:
            headers['Range'] = f'bytes={start}-{end-1}'
        try:
            if self.pool:
                return self.pool.open(headers, watch)
            return self.opener.open(Request(self.asset, headers=headers), timeout=self.timeout)
        except HTTPError as error:
            error.close()
            if error.code == 416 and 'Range' in headers:
                raise RangeUnsupported from error
            if error.code in (408, 500, 502, 503, 504):
                raise Interrupted from error
            raise
        except (OSError, HTTPException) as error:
            raise Interrupted from error

    def fetch(self, target, base, end, parallel, watch):
        start = base + target.tell()
        with self.lock:
            self.stats['requests'] += 1
            self.stats['smallest'] = min(self.stats['smallest'], end - start)
            self.stats['largest'] = max(self.stats['largest'], end - start)
        begin = time.monotonic()
        with self.open(start, end, watch) as response:
            self.validate(response.geturl())
            status = getattr(response, 'status', 200)
            headers = response.headers
            if headers.get('Content-Encoding', 'identity') != 'identity':
                raise ValueError('Unexpected release encoding.')
            if status == 206:
                if headers.get('Content-Range') != f'bytes {start}-{end-1}/{self.size}':
                    raise RangeUnsupported
            elif status == 200 and 'Content-Range' not in headers:
                # A host ignoring Range sent a whole executable. Never append it.
                if parallel:
                    raise RangeUnsupported
                if start or end != self.size:
                    start, end = 0, self.size
                    self.restart(target)
            else:
                raise RangeUnsupported
            if headers.get('Content-Length', str(end - start)) != str(end - start):
                if status == 206:
                    raise RangeUnsupported
                raise ValueError('Release executable size does not match its signature.')
            read = getattr(response, 'read1', response.read)
            received = 0
            while True:
                self.check()
                remaining = end - base - target.tell()
                try:
                    block = read(min(BUFFER, remaining + 1))
                except (OSError, HTTPException) as error:
                    raise Interrupted from error
                if not block:
                    if remaining:
                        raise Interrupted
                    break
                if len(block) > remaining:
                    raise ValueError('Release executable exceeds its expected size.')
                target.write(block)
                self.progress.received(len(block))
                received += len(block)
                if watch and self.policy.replace_slow(received, time.monotonic() - begin, remaining - len(block)):
                    raise SlowConnection
            self.policy.completed(received, time.monotonic() - begin)

    def restart(self, target):
        target.seek(0)
        target.truncate()
        self.progress.reset(self.full, 0)

    def download(self, target, base, end, parallel):
        """Each worker owns its buffer and continues at its exact offset on retry."""
        retries = 0
        watch = parallel
        with self.lock:
            self.active += 1
            self.stats['peak'] = max(self.active, self.stats['peak'])
        try:
            while True:
                self.check()
                try:
                    self.fetch(target, base, end, parallel, watch)
                    return
                except SlowConnection:
                    # Keep bytes already read. The next request gets a fresh
                    # socket, and this segment cannot trigger another switch.
                    if self.pool:
                        self.pool.discard()
                    watch = False
                except Interrupted:
                    watch = False
                    if self.pool:
                        self.pool.discard()
                    with self.lock:
                        if retries >= 2 or self.stats['retries'] >= WORKERS * 2:
                            raise
                        retries += 1
                        self.stats['retries'] += 1
                    self.progress.publish('retrying')
                    self.stopped.wait(.25 * retries)
        finally:
            with self.lock:
                self.active -= 1

    def spans(self, plan, resume, use_ranges):
        # Leave work for all four workers even on a modest download.
        remaining = self.progress.total - self.progress.resumed
        limit = (remaining + WORKERS - 1) // WORKERS if remaining >= PARALLEL_THRESHOLD else RANGE_SIZE
        for start, end, offset in plan:
            pos = max(start, resume)
            while pos < end:
                if offset is not None:
                    yield pos, end, offset + pos - start
                    break
                stop = min(end, pos + min(limit, self.policy.size())) if use_ranges else end
                yield pos, stop, None
                pos = stop

    def copy(self, target, installed, offset, end):
        with installed.open('rb') as source:
            source.seek(offset)
            while target.tell() < end:
                self.check()
                block = source.read(min(BUFFER, end - target.tell()))
                if not block:
                    raise ValueError('Installed executable changed during the update.')
                target.write(block)

    def assemble(self, target, installed, plan, use_ranges):
        self.progress.reset(plan, target.tell())
        spans = self.spans(plan, target.tell(), use_ranges)
        if not use_ranges or self.progress.total - self.progress.resumed < PARALLEL_THRESHOLD:
            # Small transfers keep their original request pattern.
            for start, end, offset in spans:
                if offset is None:
                    self.download(target, 0, end, False)
                    if target.tell() == self.size:
                        break
                else:
                    self.copy(target, installed, offset, end)
            return

        # Bound the reorder buffer to four segments. Only the coordinator
        # touches the file, so its length is always a contiguous resume point.
        pending = deque()
        count = 0
        with ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix='update-range') as workers:
            try:
                while True:
                    while count < WORKERS:
                        span = next(spans, None)
                        if span is None:
                            break
                        start, end, offset = span
                        if offset is not None:
                            pending.append((end, offset, None, None))
                        else:
                            buffer = io.BytesIO()
                            future = workers.submit(self.download, buffer, start, end, True)
                            pending.append((end, None, buffer, future))
                            count += 1
                    if not pending:
                        break
                    end, offset, buffer, future = pending.popleft()
                    if offset is not None:
                        self.copy(target, installed, offset, end)
                    else:
                        count -= 1
                        try:
                            future.result()
                        except (Interrupted, ValueError) as error:
                            # The current contiguous prefix survives a shutdown
                            # even if subsequent segments finished first.
                            if self.closed.is_set() or isinstance(error, Interrupted):
                                target.write(buffer.getbuffer())
                            raise
                        target.write(buffer.getbuffer())
                        buffer.close()
            except BaseException:
                self.stopped.set()
                raise

    def run(self, partial, installed, plan):
        try:
            self._run(partial, installed, plan)
        finally:
            self.stats['recoveries'] = self.policy.recoveries
            if self.pool:
                self.pool.close()
                self.stats.update(connections=self.pool.opened, reused=self.pool.reused)

    def _run(self, partial, installed, plan):
        # The caller holds the staging lock and has checked the target hash
        # marker and rejected links. Only the verified file can leave staging.
        with partial.open('r+b' if partial.exists() else 'x+b') as target:
            if os.fstat(target.fileno()).st_nlink != 1:
                raise ValueError('Linked update file refused.')
            resume = target.seek(0, os.SEEK_END)
            if resume > self.size:
                self.restart(target)
                resume = 0
            ranges = True
            while True:
                try:
                    self.stopped.clear()
                    self.assemble(target, installed, plan, ranges)
                except RangeUnsupported:
                    if not ranges:
                        raise ValueError('Invalid release download response.') from None
                    if self.pool:
                        self.pool.close()
                    self.restart(target)
                    ranges, plan, resume = False, self.full, 0
                    continue
                except Interrupted:
                    self.progress.reset(plan, target.tell(), 'paused')
                    raise ValueError('Download interrupted. Retry to resume the update.') from None
                self.progress.publish('verifying')
                self.check()
                target.flush()
                os.fsync(target.fileno())
                target.seek(0)
                if (os.fstat(target.fileno()).st_size == self.size
                        and hashlib.file_digest(target, 'sha256').hexdigest() == self.sha256):
                    self.check()
                    return
                # A stale/corrupt prefix or changed installation gets exactly
                # one clean download, authenticated by the same signed digest.
                if self.pool:
                    self.pool.close()
                self.restart(target)
                if not resume and plan == self.full:
                    raise ValueError('Release executable verification failed. The current app is unchanged.')
                plan, resume = self.full, 0
