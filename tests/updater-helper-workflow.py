"""Signed replacement, process restart, rollback and crash recovery in disposable installs.

The Rust harness embeds the shipped helper unchanged and supplies a generated
test signing key and isolated loopback port. No production private key, game,
Windows certificate store or installed collector is accessed.
"""
import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop'))
from app_components import append_components, read_components

FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
OPENER = build_opener(ProxyHandler({}))
MARKER = b'UMALYTICS-WORKFLOW-VERSION='
TOKEN = '3' * 64
CSRF = 'workflow-csrf'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def request(port, path, body=None):
    base = f'http://127.0.0.1:{port}'
    headers = {'Content-Type': 'application/json', 'Origin': base, 'X-UmaTrace-CSRF': CSRF}
    req = Request(base + path, headers=headers, data=None if body is None else json.dumps(body).encode())
    with OPENER.open(req, timeout=3) as response:
        return json.load(response)


def wait_health(port, version=None):
    for _ in range(160):
        try:
            health = request(port, '/api/health')
            if version is None or health['version'] == version:
                return health
        except (OSError, ValueError):
            pass
        time.sleep(.05)
    raise AssertionError(f'Synthetic collector did not become ready: {version}')


def stop_service(install, port, path):
    receipt = request(port, path, {'onlyIfIdle': True})
    marker = install / f"service-stopped-{receipt['pid']}"
    deadline = time.monotonic() + 10
    while not marker.exists():
        if time.monotonic() >= deadline:
            raise AssertionError(f'Fixture did not confirm shutdown: {marker}')
        time.sleep(.05)


def remove_fixture_output(path):
    # A detached rollback process can briefly retain the redirected stream.
    # Retry only that Windows sharing violation after the owned-process waits.
    deadline = time.monotonic() + 3
    while True:
        try:
            path.unlink()
            return
        except PermissionError as error:
            if getattr(error, 'winerror', None) != 32:
                raise
            if time.monotonic() >= deadline:
                receipts = sorted(p.name for p in (path.parent / 'fixture-processes').glob('*'))
                raise AssertionError(f'{path} still locked after shutdown. Fixture PIDs: {receipts}') from error
            time.sleep(.05)


def stop_fixture_desktops(install):
    """Wait for all relaunched native fixtures, including detached rollback apps."""
    (install / 'fixture-stop').touch()
    if os.name != 'nt':
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    for receipt in (install / 'fixture-processes').glob('*'):
        pid = int(receipt.name)
        handle = kernel.OpenProcess(0x1000 | 0x100000 | 0x0001, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:  # Already exited.
                continue
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if kernel.WaitForSingleObject(handle, 0) == 0:
                continue
            image, length = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
            if not kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(length)):
                raise ctypes.WinError(ctypes.get_last_error())
            # A recycled PID must never authorize terminating another app.
            if Path(image.value).resolve().parent != install.resolve():
                continue
            result = kernel.WaitForSingleObject(handle, 5000)
            if result == 258:
                if not kernel.TerminateProcess(handle, 1):
                    raise ctypes.WinError(ctypes.get_last_error())
                result = kernel.WaitForSingleObject(handle, 5000)
            assert result == 0, 'Owned fixture did not exit before temporary cleanup.'
        finally:
            kernel.CloseHandle(handle)


def delayed_exit_cleanup(harness, root):
    """A child retaining stdout beyond the former fixed sleep must be reaped."""
    install = root / 'delayed-exit-cleanup'
    install.mkdir()
    executable = install / 'Umalytics.exe'
    shutil.copyfile(harness, executable)
    output_path = install / 'helper-output.txt'
    with output_path.open('w') as output:
        child = subprocess.Popen([str(executable), '--delayed-exit-fixture'],
            env={**os.environ, 'UMALYTICS_WORKFLOW_INSTALL': str(install)},
            creationflags=FLAGS, stdout=output, stderr=output)
        try:
            deadline = time.monotonic() + 10
            while not (install / 'delayed-ready').exists():
                assert child.poll() is None and time.monotonic() < deadline
                time.sleep(.025)
            started = time.monotonic()
            stop_fixture_desktops(install)
            assert child.wait(timeout=1) == 0
            assert time.monotonic() - started >= 1, 'Cleanup did not await delayed fixture exit.'
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
    output_path.unlink()  # Windows rejects this while any inherited handle remains.


def owned_service(payload, install, port):
    payload = json.loads(payload)
    install = Path(install)
    data = Path(os.environ.get('UMALYTICS_WORKFLOW_DATA', install / 'Umalytics-data'))
    reference = ('synthetic-reference:' + payload['version']).encode()
    runtime = ('synthetic-collector:' + payload['version']).encode()
    (data / 'data').mkdir(parents=True, exist_ok=True)
    (data / 'runtime').mkdir(parents=True, exist_ok=True)
    (data / 'data/metadata.json').write_bytes(reference)
    (data / 'data/update-manifest.json').write_bytes(reference)
    (data / 'data/active.json').write_text(json.dumps({'manifestSha256': sha(reference)}))
    runtime_path = data / 'runtime/UmalyticsCollector.exe'
    runtime_path.write_bytes(runtime)
    started = time.monotonic()
    state = {'phase': 'waiting-for-game'}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def send_json(self, value, status=200):
            raw = json.dumps(value).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == '/api/health':
                if state['phase'] == 'stopping':
                    self.send_json({'error': 'Stopping'}, 503)
                    return
                reported_version = payload['version']
                if payload.get('hot'):
                    parts = read_components(install / 'Umalytics.exe')
                    reported_version = parts['appVersion'] if parts else reported_version
                    if reported_version != payload['version']:
                        state['phase'] = 'idle'
                self.send_json({'ok': True, 'app': 'UmaTrace', 'mode': 'desktop', 'csrfToken': CSRF,
                                'staticReady': time.monotonic() - started >= payload.get('staticDelay', 0),
                                'dataDirectory': str(data), 'version': reported_version,
                                'dataSha256': '0' * 64 if payload.get('badData') else sha(reference),
                                'runtimeBuildSha256': '0' * 64 if payload.get('badRuntime') else sha(runtime),
                                'runtimeExecutable': str(runtime_path), 'update': state,
                                'pyinstallerResetEnvironment': os.environ.get('PYINSTALLER_RESET_ENVIRONMENT'),
                                'proxy': {'running': False, 'listening': False,
                                          'activeGameConnections': 1 if payload.get('gameActive') else 0,
                                          'gameConnected': bool(payload.get('gameActive'))}})
            elif self.path == '/api/data/status':
                self.send_json({'manifestSha256': sha(reference)})
            elif self.path == '/api/settings':
                self.send_json({'collectionEnabled': False})
            else:
                self.send_json({'error': 'Unknown path'}, 404)

        def do_POST(self):
            if self.headers.get('X-UmaTrace-CSRF') != CSRF:
                self.send_json({'error': 'CSRF'}, 403)
                return
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if self.path in ('/api/update/restart', '/api/update/abort'):
                if body.get('token') != TOKEN:
                    self.send_json({'error': 'Invalid helper'}, 400)
                    return
                state['phase'] = 'restarting' if self.path.endswith('/restart') else 'error'
                with (install / 'events.txt').open('a') as output:
                    output.write(self.path + '\n')
                self.send_json(state)
            elif self.path in ('/api/app/exit', '/fixture/exit'):
                if self.path == '/api/app/exit' and (not body.get('onlyIfIdle') or payload.get('gameActive') or payload.get('refuseStop')):
                    self.send_json({'error': 'Busy'}, 409)
                    return
                with (install / 'events.txt').open('a') as output:
                    output.write(self.path + '\n')
                state['phase'] = 'stopping'
                self.send_json({'ok': True, 'pid': os.getpid()})
                if payload.get('slowShutdown'):
                    # The real service sends its reply before draining workers.
                    # Its HTTP port remains reserved throughout the drain.
                    time.sleep(3)
                    update = data / 'cache/update'
                    if (update / 'Umalytics.exe').is_file() and not (update / 'backup').exists():
                        (install / 'drained-before-swap').touch()
                threading.Thread(target=server.shutdown, daemon=True).start()
            else:
                self.send_json({'error': 'Unknown path'}, 404)

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.serve_forever(poll_interval=.05)
    server.server_close()
    if state['phase'] == 'stopping':
        (install / f'service-stopped-{os.getpid()}').touch()


def main(harness, cross_drive_root=None, startup_only=False):
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    original = harness.read_bytes()
    cases = 0
    with tempfile.TemporaryDirectory(prefix='umalytics-updater-workflow-') as temporary:
        root = Path(temporary).resolve()
        assert root.parent == Path(tempfile.gettempdir()).resolve()
        if os.name == 'nt':
            delayed_exit_cleanup(harness, root)

        # An installed older helper may replace the file before the old window
        # exits. The new app must wait before acquiring its single-instance lock.
        if os.name == 'nt':
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'desktop'))
            from updater import staging_lock
            install = root / 'older-helper-startup'
            update = install / 'cache/update'
            (update / 'backup').mkdir(parents=True)
            executable = install / 'Umalytics.exe'
            executable.write_bytes(original)
            (update / 'transaction.json').write_text(json.dumps({'expectedOldExeSha256': sha(original)}))
            old = subprocess.Popen([str(executable), '--hold-desktop-fixture', str(install)], creationflags=FLAGS)
            replacement = None
            try:
                for _ in range(100):
                    if (install / 'old-ready').exists():
                        break
                    time.sleep(.025)
                assert (install / 'old-ready').exists()
                import ctypes
                kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                kernel.ReplaceFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_wchar_p,
                                               ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
                staged = install / 'replacement.exe'
                staged.write_bytes(original)
                assert kernel.ReplaceFileW(str(executable), str(staged), None, 2, None, None), ctypes.get_last_error()
                with staging_lock(update):
                    replacement = subprocess.Popen([str(executable), '--replacement-wait-fixture', str(install)], creationflags=FLAGS)
                    time.sleep(.5)
                    assert replacement.poll() is None and not (install / 'replacement-ready').exists(), 'Replacement raced the old desktop'
                    (install / 'old-exit').touch()
                    old.wait(timeout=5)
                    replacement.wait(timeout=5)
                    assert replacement.returncode == 0 and (install / 'replacement-ready').exists()
                    assert not list(install.glob('Umalytics.exe~RF*.TMP')), 'Renamed old executable was left behind'
                cases += 1
                print('Updater workflow: older-helper-startup passed', file=sys.stderr, flush=True)
            finally:
                for process in (replacement, old):
                    if process and process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
            if startup_only:
                print(json.dumps({'olderHelperStartup': 'passed'}))
                return

        def scenario(name, payload=None, alter=None, expected=True, recovery=False, appdata=False, install_root=None,
                     target_version='0.2.1'):
            nonlocal cases
            print('Updater workflow: ' + name, file=sys.stderr, flush=True)
            install = (install_root or root) / name
            local = root / (name + '-local')
            data = local / 'Umalytics' if appdata else install / 'Umalytics-data'
            install.mkdir(parents=True, exist_ok=True)
            update = data / 'cache/update'
            update.mkdir(parents=True)
            prompt = data / 'cache/collector-reopen.json'
            prompt.write_text('{"schemaVersion":1}')
            protected = {'races/one.json': b'synthetic saved race', 'settings.json': b'important preferences',
                         'capture/mitmproxy-ca.pem': b'synthetic private certificate bytes',
                         'cache/webview/profile.txt': b'existing browser data',
                         'data/user-notes.txt': b'unknown user reference notes',
                         'data/' + 'a' * 64 + '/invalid-snapshot.bin': b'unknown snapshot preserved',
                         'runtime/user-notes.txt': b'unknown runtime file preserved'}
            for relative, raw in protected.items():
                target = data / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            env = {**os.environ, 'UMALYTICS_WORKFLOW_PYTHON': sys.executable,
                   'LOCALAPPDATA': str(local), 'UMALYTICS_WORKFLOW_DATA': str(data),
                   'UMALYTICS_WORKFLOW_SCRIPT': str(Path(__file__).resolve()),
                   'UMALYTICS_WORKFLOW_INSTALL': str(install), 'UMALYTICS_WORKFLOW_PORT': str(port),
                   # Simulate the inherited bootloader state of the old frozen
                   # service. Only the production native launch path may request
                   # a fresh unpack; the synthetic app reports its real child env.
                   'PYINSTALLER_RESET_ENVIRONMENT': '0',
                   '_PYI_ARCHIVE_FILE': str(data / 'runtime/UmalyticsCollector.exe'),
                   '_PYI_APPLICATION_HOME_DIR': str(install / 'deleted-old-extraction'),
                   '_PYI_PARENT_PROCESS_LEVEL': '1'}
            old_bytes = original + MARKER + b'{"version":"0.2.0"}\n'
            new_payload = {'version': target_version, **(payload or {})}
            new_bytes = original + MARKER + json.dumps(new_payload).encode() + b'\n'
            exe = install / 'Umalytics.exe'
            exe.write_bytes(old_bytes)
            helper = update / 'helper.exe'
            helper.write_bytes(old_bytes)
            staged = update / 'Umalytics.exe'
            staged.write_bytes(new_bytes)
            manifest = {'schemaVersion': 1, 'version': target_version, 'buildNumber': 1, 'commit': '1' * 40,
                        'filename': 'Umalytics.exe', 'bytes': len(new_bytes), 'sha256': sha(new_bytes),
                        'dataSha256': sha(('synthetic-reference:' + target_version).encode()),
                        'releaseUrl': f'https://github.com/exKitsune/Umalytics/releases/tag/v{target_version}'}
            tx = {'schemaVersion': 1, 'installationDir': str(install), 'executablePath': str(exe),
                  'dataDirectory': str(data), 'stagedExecutable': str(staged),
                  'manifestPath': str(update / 'release-manifest.json'),
                  'signaturePath': str(update / 'release-manifest.sig'), 'previousVersion': '0.2.0',
                  'version': target_version, 'expectedOldExeSha256': sha(old_bytes), 'token': TOKEN}
            hot = name.startswith('hot-')
            if hot:
                collector_hash = sha(b'synthetic-collector:0.2.0')
                for path, number in ((exe, 0), (helper, 0), (staged, 1)):
                    append_components(path, collector_hash, {'version': target_version if number else '0.2.0', 'buildNumber': number})
                old_bytes, new_bytes = exe.read_bytes(), staged.read_bytes()
                tx['expectedOldExeSha256'] = sha(old_bytes)
                manifest.update(bytes=len(new_bytes), sha256=sha(new_bytes), dataSha256=sha(b'synthetic-reference:0.2.0'))
            initial_payload = {'version': '0.2.0', **({'hot': True, 'gameActive': True} if hot else {})}
            if name == 'active-game':
                initial_payload['gameActive'] = True
            if name == 'refused-stop':
                initial_payload['refuseStop'] = True
            if name == 'slow-collector-shutdown':
                initial_payload['slowShutdown'] = True
            initial = subprocess.Popen([sys.executable, __file__, '--owned-service', json.dumps(initial_payload),
                                        str(install), str(port)], creationflags=FLAGS,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            helper_process = None
            wrapper = None
            old_desktop = None
            cleanup_handle = None
            outputs = []
            try:
                wait_health(port, '0.2.0')
                if hot:
                    wrapper = subprocess.Popen([str(exe), '--hold-desktop-fixture', str(install)], env=env,
                                              creationflags=FLAGS, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if name == 'old-desktop-still-running' or hot:
                    old_desktop = subprocess.Popen([str(exe), '--old-desktop-fixture'], env=env,
                                                   creationflags=FLAGS, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    for _ in range(100):
                        if (install / 'old-desktop-ready.txt').exists():
                            break
                        time.sleep(.05)
                    assert (install / 'old-desktop-ready.txt').exists()
                if alter:
                    alter(manifest, tx, update)
                raw = json.dumps(manifest, separators=(',', ':')).encode()
                (update / 'release-manifest.json').write_bytes(raw)
                (update / 'release-manifest.sig').write_bytes(base64.b64encode(private.sign(raw)))
                if name == 'bad-signature':
                    (update / 'release-manifest.sig').write_bytes(base64.b64encode(b'0' * 64))
                transaction = update / 'transaction.json'
                transaction.write_text(json.dumps(tx))
                started = time.monotonic()
                output_path=install / 'helper-output.txt'
                output=output_path.open('w');outputs.append(output)
                helper_process = subprocess.Popen([str(helper), '--apply-update', str(transaction), public, str(port)],
                                                  env=env, creationflags=FLAGS, stdout=output, stderr=output)
                if name == 'locked-completed-backup':
                    wait_health(port, target_version)
                    # Allow reads, but deny deletion of the old collector while
                    # the real helper commits the healthy replacement.
                    import ctypes
                    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                    kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                                  ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
                    kernel.CreateFileW.restype = ctypes.c_void_p
                    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                    cleanup_handle = kernel.CreateFileW(str(update / 'backup/runtime/UmalyticsCollector.exe'),
                                                        0x80000000, 3, None, 3, 0x80, None)
                    assert cleanup_handle != ctypes.c_void_p(-1).value, ctypes.get_last_error()
                if recovery:
                    wait_health(port, target_version)
                    assert (update / 'backup/journal.json').exists()
                    helper_process.kill()
                    helper_process.wait(timeout=5)
                    stop_service(install, port, '/api/app/exit')
                    output_path=install / 'recovery-output.txt'
                    output=output_path.open('w');outputs.append(output)
                    helper_process = subprocess.Popen([str(helper), '--rollback-update', str(transaction), public, str(port)],
                                                      env=env, creationflags=FLAGS, stdout=output, stderr=output)
                helper_process.wait(timeout=90)
                stdout=output_path.read_text()
                assert helper_process.returncode == 0, stdout
                report = json.loads(stdout.strip())
                if hot:
                    assert wrapper.poll() is None, 'Game wrapper was interrupted'
                    assert initial.poll() is None, 'Collector was restarted'
                    assert '/api/app/exit' not in (install / 'events.txt').read_text(), 'Collector shutdown was requested'
                    (install / 'old-exit').touch()
                    wrapper.wait(timeout=5)
                assert report['ok'] == expected, (name, report)
                if name == 'slow-collector-shutdown':
                    assert (install / 'drained-before-swap').is_file(), 'Update began replacing files during shutdown'
                if expected or recovery:
                    assert not prompt.exists(), 'Verified completion left the collector prompt behind'
                expected_version = '0.2.0' if recovery or not expected else target_version
                health = wait_health(port, expected_version)
                assert sha(exe.read_bytes()) == sha(old_bytes if recovery or not expected else new_bytes)
                for relative, raw in protected.items():
                    assert (data / relative).read_bytes() == raw, (name, relative)
                if name == 'locked-completed-backup':
                    assert (update / 'success.json').exists()
                    assert (update / 'backup/journal.json').exists(), 'Cleanup must preserve the recovery journal'
                    assert not (update / 'helper-error.txt').exists(), 'Successful replacement reported as failed'
                    events = (install / 'events.txt').read_bytes()

                    def invoke(mode):
                        result = subprocess.run([str(exe), mode, str(data)], env=env, capture_output=True,
                                                text=True, creationflags=FLAGS, check=True, timeout=10)
                        return json.loads(result.stdout)

                    for legacy in (False, True):
                        if legacy:
                            (update / 'backup/journal.json').unlink()
                        pending = invoke('--recover-pending')
                        assert pending['ok'] and pending['recovery'] is False, pending
                        pending = invoke('--cleanup')
                        assert not pending['ok'] and 'cleanup is pending' in pending['error'], pending
                        assert (update / 'success.json').exists() and transaction.exists()
                        assert (install / 'events.txt').read_bytes() == events, 'Cleanup restarted a healthy application'
                    kernel.CloseHandle(cleanup_handle)
                    cleanup_handle = None
                    # Inventory and receipts must still be checked even when a
                    # legacy helper has already removed its rollback journal.
                    unknown = update / 'backup/keep.txt'
                    unknown.write_text('preserve')
                    pending = invoke('--cleanup')
                    assert not pending['ok'] and unknown.read_text() == 'preserve'
                    assert (update / 'backup/runtime/UmalyticsCollector.exe').exists()
                    unknown.unlink()
                    receipt = update / 'success.json'
                    saved = receipt.read_bytes()
                    altered = json.loads(saved)
                    altered['sha256'] = '0' * 64
                    receipt.write_text(json.dumps(altered))
                    assert not invoke('--cleanup')['ok']
                    assert not invoke('--recover-pending')['ok']
                    assert (update / 'backup/runtime/UmalyticsCollector.exe').exists()
                    receipt.write_bytes(saved)
                    assert invoke('--cleanup')['ok']
                    assert not (update / 'backup').exists()
                if expected or recovery or name in ('bad-data-rollback', 'bad-runtime-rollback', 'bad-exe-rollback'):
                    assert hot or not (update / 'backup').exists(), name
                    assert hot or health['pyinstallerResetEnvironment'] == '1', (name, 'Restart reused the previous frozen environment')
                if name == 'refused-stop':
                    assert health['update']['phase'] == 'error'
                    assert '/api/update/abort' in (install / 'events.txt').read_text()
                    for _ in range(100):
                        if (install / 'app-attached.txt').exists():
                            break
                        time.sleep(.05)
                    assert (install / 'app-attached.txt').exists(), 'Relaunched app did not reuse the owned collector'
                if name == 'static-ready-wait':
                    assert time.monotonic() - started >= 1.5
                if name == 'desktop-ready-wait':
                    assert time.monotonic() - started >= 3.5, 'Collector health must not stand in for desktop readiness'
                if name == 'old-desktop-still-running':
                    events = (install / 'events.txt').read_text().splitlines()
                    assert events.index('old-desktop-exited') < events.index('/api/app/exit'), events
                if name == 'desktop-exited-rollback':
                    assert 'desktop exited' in report['error'], report
                if expected or recovery:
                    stop_service(install, port, '/fixture/exit' if hot else '/api/app/exit')
                    clean = subprocess.run([str(exe), '--cleanup', str(data)], env=env, capture_output=True,
                                           text=True, creationflags=FLAGS, check=True, timeout=10)
                    assert json.loads(clean.stdout)['ok']
                    assert not (update / 'success.json').exists()
                    assert not helper.exists()
                cases += 1
            finally:
                if cleanup_handle is not None:
                    kernel.CloseHandle(cleanup_handle)
                try:
                    # This fixture-only endpoint also stops intentional busy
                    # refusal cases, without killing a venv redirector parent.
                    request(port, '/fixture/exit', {})
                except (OSError, ValueError):
                    pass
                if helper_process and helper_process.poll() is None:
                    helper_process.kill()
                    helper_process.wait(timeout=5)
                if old_desktop and old_desktop.poll() is None:
                    old_desktop.kill()
                    old_desktop.wait(timeout=5)
                if wrapper and wrapper.poll() is None:
                    wrapper.kill()
                    wrapper.wait(timeout=5)
                if initial.poll() is None:
                    try:
                        initial.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        initial.terminate()
                        initial.wait(timeout=3)
                try:
                    stop_fixture_desktops(install)
                finally:
                    for output in outputs:
                        output.close()
                for output in outputs:
                    remove_fixture_output(Path(output.name))

        scenario('slow-collector-shutdown')
        scenario('success')
        scenario('minor-version-transition', target_version='0.3.0')
        scenario('same-version', target_version='0.2.0', expected=False)
        scenario('lower-version', target_version='0.1.99', expected=False)
        scenario('hot-active-game', target_version='1.0.0')
        scenario('hot-desktop-exited-rollback', {'desktopExit': True}, expected=False)
        scenario('static-ready-wait', {'staticDelay': 1.5})
        scenario('desktop-ready-wait', {'desktopDelay': 1.5})
        scenario('desktop-exited-rollback', {'desktopExit': True}, expected=False)
        if os.name == 'nt':
            scenario('old-desktop-still-running')
            scenario('locked-completed-backup')
        scenario('bad-signature', expected=False)
        scenario('tampered-executable', alter=lambda m, t, u: (u / 'Umalytics.exe').write_bytes(b'tampered'), expected=False)
        scenario('outside-install', alter=lambda m, t, u: t.update(dataDirectory=str(root)), expected=False)
        scenario('foreign-release-url', alter=lambda m, t, u: m.update(releaseUrl='https://attacker.invalid/release'), expected=False)
        scenario('active-game', expected=False)
        scenario('refused-stop', expected=False)
        scenario('bad-data-rollback', {'badData': True}, expected=False)
        scenario('bad-runtime-rollback', {'badRuntime': True}, expected=False)

        def bad_executable(manifest, transaction, update):
            raw = b'Not a Windows executable'
            (update / 'Umalytics.exe').write_bytes(raw)
            manifest.update(bytes=len(raw), sha256=sha(raw))

        scenario('bad-exe-rollback', alter=bad_executable, expected=False)
        scenario('interrupted-helper-recovery', {'staticDelay': 20}, recovery=True)
        scenario('appdata-success', appdata=True)
        scenario('appdata-rollback', {'badData': True}, expected=False, appdata=True)
        scenario('appdata-recovery', {'staticDelay': 20}, recovery=True, appdata=True)
        if cross_drive_root:
            with tempfile.TemporaryDirectory(prefix='umalytics-update-test-', dir=cross_drive_root) as other:
                assert Path(other).drive.lower() != root.drive.lower(), 'Cross-drive fixture needs a different drive.'
                scenario('cross-drive-success', appdata=True, install_root=Path(other))
                scenario('cross-drive-rollback', {'badData': True}, expected=False, appdata=True, install_root=Path(other))
    print(json.dumps({'cases': cases, 'signedReplacement': 'passed', 'rollback': 'passed',
                      'crashRecovery': 'passed', 'unknownFiles': 'unchanged', 'userData': 'unchanged',
                      'restartAbort': 'passed', 'temporaryCleanup': 'passed',
                      'delayedExitCleanup': 'passed' if os.name == 'nt' else 'not-applicable',
                      'independentRestartEnvironment': 'passed'}))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--owned-service':
        owned_service(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('--harness', type=Path, required=True)
        parser.add_argument('--cross-drive-root', type=Path)
        parser.add_argument('--startup-only', action='store_true')
        args = parser.parse_args()
        main(args.harness.resolve(), args.cross_drive_root, args.startup_only)
