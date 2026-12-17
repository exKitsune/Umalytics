"""UmaTrace per-user background service and bundled collector entry point.

Only sanitized observer exports are served. Never log HTTP bodies, game arguments,
or upstream traffic. Certificate installation is reachable only by explicit UI consent.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit
from storage import atomic_json, default_data_directory, prepare_storage, cleanup_legacy_notices
from simulation_service import SimulationService, StaleAnalysis, QueueFull
import diagnostics
from veterans import VeteranStore

PORT = 4317
PROXY_PORT = 4327
MAX_RACE = 16 * 1024 * 1024
MAX_LIST = 32 * 1024 * 1024
CATEGORIES = ('career', 'team-trials', 'practice', 'champions-meeting', 'league-of-heroes', 'other')
RESOURCE_ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
COLLECTOR_HEARTBEAT_TIMEOUT = 5
COLLECTOR_START_TIMEOUT = 30


def reserved_race_name(name):
    if os.name != 'nt':
        return False
    # Python 3.13 added isreserved. Python 3.15 removed Path.is_reserved.
    if hasattr(os.path, 'isreserved'):
        return os.path.isreserved(name)
    return Path(name).is_reserved()


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def handle_error(self, request, client_address):
        # The default handler prints exception messages and request context.
        error = sys.exception()
        if error:
            diagnostics.report_exception('http_thread_exception', error)

    def server_bind(self):
        # Windows SO_REUSEADDR permits another server to steal traffic. An exclusive
        # bind is also our per-user single-instance guard.
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def settings_default():
    return {'schemaVersion': 1, 'collectionEnabled': True, 'anonymizeExports': True,
            'openAdvisor': True, 'focusOnCareerEnd': False,
            'categories': {category: category not in ('career', 'team-trials') for category in CATEGORIES},
            'preferences': {'theme': 'dark', 'fontScale': 100, 'courseAssignments': {}, 'browserMigrationComplete': False}}


def anonymize_trainers(document):
    """Keep ID equality within a race while removing the original trainer identity."""
    names, ids = {}, {}
    name_keys = {'trainername', 'ownertrainername', 'trainer', 'ownertrainer'}
    id_keys = {'viewerid', 'ownerviewerid', 'trainerid', 'ownertrainerid'}

    def copy(value):
        if isinstance(value, list):
            return [copy(item) for item in value]
        if not isinstance(value, dict):
            return value
        result = {}
        for key, item in value.items():
            normalized = key.replace('_', '').replace('<', '').replace('>kBackingField', '').lower()
            if normalized in name_keys and isinstance(item, str) and item:
                result[key] = names.setdefault(item, f'Trainer {len(names) + 1}')
            elif normalized in id_keys and isinstance(item, (int, str)) and not isinstance(item, bool) and item not in (0, '', '0'):
                alias = ids.setdefault(str(item), len(ids) + 1)
                result[key] = str(alias) if isinstance(item, str) else alias
            else:
                result[key] = copy(item)
        return result

    return copy(document)


def default_downloads():
    if os.name == 'nt':
        class GUID(ctypes.Structure):
            _fields_ = [('Data1', ctypes.c_uint32), ('Data2', ctypes.c_uint16),
                        ('Data3', ctypes.c_uint16), ('Data4', ctypes.c_ubyte * 8)]
        folderid = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
        path, shell, ole = ctypes.c_wchar_p(), ctypes.WinDLL('shell32'), ctypes.WinDLL('ole32')
        shell.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
        ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        if shell.SHGetKnownFolderPath(ctypes.byref(folderid), 0, None, ctypes.byref(path)) == 0:
            try:
                if path.value:
                    return Path(path.value)
            finally:
                ole.CoTaskMemFree(path)
    return Path.home() / 'Downloads'


def reveal_folder(path):
    if os.name != 'nt':
        return False
    try:
        os.startfile(path)
        return True
    except OSError:
        return False


def reveal_file(path):
    """Select an app-owned exported file using the native Explorer shell API."""
    if os.name != 'nt':
        return False
    ole = ctypes.WinDLL('ole32')
    shell = ctypes.WinDLL('shell32')
    ole.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole.CoInitializeEx.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    shell.SHParseDisplayName.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32, ctypes.c_void_p]
    shell.SHParseDisplayName.restype = ctypes.c_long
    shell.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
    shell.SHOpenFolderAndSelectItems.restype = ctypes.c_long
    initialized = ole.CoInitializeEx(None, 2)
    item = ctypes.c_void_p()
    try:
        if shell.SHParseDisplayName(str(path.resolve()), None, ctypes.byref(item), 0, None) < 0:
            return False
        return shell.SHOpenFolderAndSelectItems(item, 0, None, 0) >= 0
    finally:
        if item:
            ole.CoTaskMemFree(item)
        if initialized >= 0:
            ole.CoUninitialize()


def command(*args):
    return [sys.executable, *args] if getattr(sys, 'frozen', False) else [sys.executable, str(Path(__file__).resolve()), *args]


def steam_launch_option(service):
    if service.desktop_exe:
        return f'"{service.desktop_exe}" --launch-game -- %command%'
    if os.name == 'nt' and not getattr(sys, 'frozen', False):
        python = Path(sys.executable).with_name('pythonw.exe')
        if python.is_file():
            args = [str(python), str(Path(__file__).resolve()), '--launch-game',
                    '--port', str(service.server.server_port), '--proxy-port', str(service.proxy_port),
                    '--data-dir', str(service.data_dir), '--']
            return subprocess.list2cmdline(args) + ' %command%'
    return None


def current_user_trust(der, install=False, uninstall=False):
    from certificate_trust import current_user_trust as trust
    return trust(der, install=install, uninstall=uninstall)


def initialize_request_tracking(service):
    """Shared HTTP lifecycle state for the app and isolated route fixtures."""
    service.maintenance = False
    service.operations = threading.Condition()
    service.active_operations = 0


class Service:
    def __init__(self, data_dir, no_proxy=False, desktop_exe=None, proxy_port=PROXY_PORT):
        self.diagnostics = diagnostics.initialize(data_dir, 'service', diagnostic_version())
        self.data_dir = data_dir = prepare_storage(data_dir)
        from debug_capture import DebugCapture
        self.debug_capture = DebugCapture(data_dir)
        self.inbox = data_dir / 'races'
        self.ca_dir = data_dir / 'capture'
        self.status_path = data_dir / 'cache' / 'collector-status.json'
        self.stop_path = data_dir / 'cache' / 'collector.stop'
        self.settings_path = data_dir / 'settings.json'
        self.desktop_exe = desktop_exe
        self.proxy_port = proxy_port
        for folder in (data_dir, self.inbox, self.ca_dir):
            folder.mkdir(parents=True, exist_ok=True)
        notices = RESOURCE_ROOT / 'THIRD-PARTY-NOTICES.txt'
        if not getattr(sys, 'frozen', False):
            notices = RESOURCE_ROOT / '.cache' / 'desktop-licenses' / notices.name
        self.notices = notices.read_bytes() if notices.is_file() and not notices.is_symlink() else b'Umalytics dependency notices are unavailable in this development build. Build the desktop notice bundle to include complete offline licenses.\n'
        self.storage_notices = cleanup_legacy_notices(data_dir, self.notices)
        self.csrf = secrets.token_urlsafe(32)
        self.settings = settings_default()
        try:
            saved = json.loads(self.settings_path.read_text(encoding='utf-8'))
            for retired in ('startAtLogin', 'responseArchive', 'autoAdvisor'):
                saved.pop(retired, None)
            self.update_settings(saved, persist=False)
        except (OSError, ValueError, TypeError):
            pass
        self.remove_login_startup()
        atomic_json(self.settings_path, self.settings)
        initialize_request_tracking(self)
        self.no_proxy = no_proxy
        self.proxy = None
        self.proxy_state = 'disabled' if no_proxy else 'starting'
        self.closed = threading.Event()
        self.lock = threading.RLock()
        from analysis_events import AnalysisEvents
        self.events = AnalysisEvents()
        self.server = None
        self.install_lock = threading.Lock()
        self.update_lock = threading.Lock()
        self.export_lock = threading.Lock()
        self.status_lock = threading.Lock()
        self.collector_status = {}
        self.collector_status_at = self.collector_started_at = 0.0
        self.certificate_retry = threading.Event()
        self.certificate_retry.set()
        self.status_token = secrets.token_urlsafe(32)
        self.status_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.status_socket.bind(('127.0.0.1', 0))
        self.status_socket.settimeout(.5)
        threading.Thread(target=self.receive_status, daemon=True).start()
        self._cert_cache = (0, {'exists': False, 'trusted': False})
        self._race_metadata = {}
        self._summary_reference_key = None
        self._summary_reference = ({}, {})
        self.launcher_pids = {}
        self.launcher_lock = threading.RLock()
        self.assets = {}
        from frontend import DesktopFrontend
        self.frontend = DesktopFrontend(data_dir)
        dist = RESOURCE_ROOT / 'dist'
        if dist.exists():
            for path in dist.rglob('*'):
                if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_LIST:
                    self.assets['/' + path.relative_to(dist).as_posix()] = (path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
            if '/index.html' in self.assets:
                self.assets['/'] = self.assets['/index.html']
        from reference_data import ReferenceData
        self.reference_data = ReferenceData(data_dir / 'data', self.assets)
        from game_race_data import GameRaceData
        self.game_race_data = GameRaceData()
        from catalog_data import CatalogData
        catalog_base = self.race_metadata()
        try:
            catalog_base = json.loads(catalog_base)
        except (ValueError, TypeError):
            catalog_base = {}
        for field in ('characters', 'outfits', 'skillNames', 'skills'):
            catalog_base.setdefault(field, {})
        self.catalog = CatalogData(data_dir / 'cache' / 'catalog', catalog_base, closed=self.closed, installed=self.game_race_data.read)
        from updater import UpdateController
        self.updater = UpdateController(data_dir, desktop_exe, RESOURCE_ROOT, game_active=self.game_active,
                                        collector_ready=lambda: capture_ready({'proxy': self.proxy_status()}))
        self.runtime_build_sha256 = hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest() if getattr(sys, 'frozen', False) else None
        self.updater.collector_sha256 = self.runtime_build_sha256
        manifest = self.assets.get('/data/update-manifest.json')
        self.bundled_data_sha256 = hashlib.sha256(manifest[0]).hexdigest() if manifest else None
        self.simulation = SimulationService(self, RESOURCE_ROOT)
        from background_analysis import BackgroundAnalysis
        self.analysis_service = BackgroundAnalysis(self, RESOURCE_ROOT)
        from sandbox_service import SandboxService
        self.sandbox = SandboxService(self)
        self.veterans = VeteranStore(self.data_dir)
        from career_advisor import Advisor
        self.advisor = Advisor(self)
        from response_archive import Archive
        self.archive = Archive(self)
        self.sandbox.auto_skills.start()
        from analysis_events import watch_directory
        self.library_watcher = watch_directory(self.inbox, self.closed, self.library_changed)
        from storage_optimizer import StorageOptimizer
        self.storage_optimizer = StorageOptimizer(self, diagnostic_version())
        self.storage_optimizer.start()
        self.diagnostics.event('service_initialized')

    def library_changed(self):
        if getattr(self, 'analysis_service', None):
            self.analysis_service.library_changed()
        if getattr(self, 'events', None):
            self.events.publish('library')

    def game_active(self):
        proxy = self.proxy_status()
        if proxy['activeGameConnections'] > 0 or proxy['running'] and not proxy['listening']:
            return True
        from processes import process_identity
        with self.launcher_lock:
            for pid, created in list(self.launcher_pids.items()):
                try:
                    if process_identity(pid)[1] == created:
                        return True
                except OSError:
                    pass
                self.launcher_pids.pop(pid, None)
        return self.game_process_running() is not False  # Defer updates on unknown process state.

    @staticmethod
    def game_process_running():
        from processes import process_names
        try:
            return any(name.lower() in ('\x75mamusume.exe', '\x75mamusume\x70rettyderby.exe') for name in process_names())
        except OSError:
            return None

    def collector_health(self):
        status = self.proxy_status()
        # An idle game's HTTP connections can all close. Never use the UI
        # sample for restart authorization, where a fresh check is essential.
        if status['listening'] and not status['gameConnected']:
            now = time.monotonic()
            previous, running = getattr(self, '_display_process', (-float('inf'), None))
            if now - previous >= 3:
                running = self.game_process_running()
                self._display_process = now, running
            status['gameRunning'] = running
        return status

    def launcher_state(self, body):
        from processes import process_identity
        pid, active = body.get('pid'), body.get('active')
        if set(body) != {'pid', 'active'} or type(pid) is not int or pid <= 0 or type(active) is not bool:
            raise ValueError('Invalid launcher state.')
        # Restart authorization and launch registration share the controller lock
        # so an idle check cannot race the interval before the game is spawned.
        with self.updater.lock:
            if active and self.updater.status()['phase'] == 'restarting':
                raise ValueError('Umalytics is restarting for an update.')
            with self.launcher_lock:
                if active:
                    try:
                        executable, created = process_identity(pid)
                        allowed = {Path(process_identity(os.getpid())[0]).resolve()}
                        if getattr(self, 'desktop_exe', None):
                            allowed.add(Path(self.desktop_exe).resolve())
                        if Path(executable).resolve() not in allowed:
                            raise ValueError('Launcher must use this installation runtime.')
                        self.launcher_pids[pid] = created
                    except OSError as error:
                        raise ValueError('Launcher process is unavailable.') from error
                else:
                    self.launcher_pids.pop(pid, None)
        return {'ok': True}

    def remove_login_startup(self):
        # Retire only this installation's exact startup command, never another app.
        if os.name != 'nt' or not self.desktop_exe:
            return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run', 0,
                                winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
                value, kind = winreg.QueryValueEx(key, 'Umalytics')
                if kind == winreg.REG_SZ and value == f'"{self.desktop_exe}" --background':
                    winreg.DeleteValue(key, 'Umalytics')
        except FileNotFoundError:
            pass

    def update_settings(self, patch, persist=True):
        if not isinstance(patch, dict) or set(patch) - {'schemaVersion', 'collectionEnabled', 'categories', 'preferences', 'exportDirectory', 'anonymizeExports',
                                                      'openAdvisor', 'focusOnCareerEnd'}:
            raise ValueError('Unknown setting.')
        if 'schemaVersion' in patch and patch['schemaVersion'] != 1:
            raise ValueError('Unsupported settings version.')
        if 'collectionEnabled' in patch:
            if not isinstance(patch['collectionEnabled'], bool):
                raise ValueError('Collection enabled must be boolean.')
        if 'anonymizeExports' in patch and not isinstance(patch['anonymizeExports'], bool):
            raise ValueError('Export anonymization must be boolean.')
        categories = patch.get('categories', {})
        if not isinstance(categories, dict) or set(categories) - set(CATEGORIES) or any(not isinstance(v, bool) for v in categories.values()):
            raise ValueError('Invalid collection categories.')
        preferences = self.validate_preferences(patch.get('preferences', {}))
        candidate = deepcopy(self.settings)
        if 'collectionEnabled' in patch:
            candidate['collectionEnabled'] = patch['collectionEnabled']
        for key in ('openAdvisor', 'focusOnCareerEnd'):
            if key in patch:
                if type(patch[key]) is not bool:
                    raise ValueError('Career-end options must be boolean.')
                candidate[key] = patch[key]
        if 'anonymizeExports' in patch:
            candidate['anonymizeExports'] = patch['anonymizeExports']
        candidate['categories'].update(categories)
        candidate['preferences'].update(preferences)
        if 'exportDirectory' in patch:
            candidate.pop('exportDirectory', None)
            if patch['exportDirectory'] not in (None, ''):
                candidate['exportDirectory'] = str(self.validate_export_directory(patch['exportDirectory']))
        if persist:
            atomic_json(self.settings_path, candidate)
        self.settings = candidate
        return self.public_settings()

    def career_notification(self):
        # Deliver the preferences with the signal, even on the first poll
        # before the webview loads settings. Never modify the cached signal.
        settings = self.settings
        signal = self.advisor.signal() if settings['collectionEnabled'] else None
        if signal:
            return dict(signal, openAdvisor=settings['openAdvisor'], focus=settings['focusOnCareerEnd'])

    def public_settings(self):
        return dict(self.settings, categories=dict(self.settings['categories']),
                    exportDirectory=str(self.export_directory()), downloadsDirectory=str(default_downloads()))

    def validate_export_directory(self, value):
        if not isinstance(value, str) or not value.strip() or len(value) > 240:
            raise ValueError('Export folder path is invalid.')
        folder = Path(value)
        if not folder.is_absolute() or '..' in folder.parts:
            raise ValueError('Export folder must be an absolute path.')
        try:
            resolved, capture = folder.resolve(), self.ca_dir.resolve()
            if resolved == capture or capture in resolved.parents:
                raise ValueError('Export folder cannot be the capture certificate folder.')
        except OSError as error:
            raise ValueError('Export folder path is invalid.') from error
        return folder

    def export_directory(self):
        configured = self.settings.get('exportDirectory')
        try:
            return self.validate_export_directory(configured) if configured else default_downloads()
        except ValueError:
            return default_downloads()

    def prepared_export_directory(self):
        folder = self.export_directory().resolve()
        capture = self.ca_dir.resolve()
        if folder == capture or capture in folder.parents:
            raise ValueError('Export folder cannot be the capture certificate folder.')
        if folder.exists() and (folder.is_symlink() or not folder.is_dir()):
            raise ValueError('Export folder must be a regular directory.')
        folder.mkdir(parents=True, exist_ok=True)
        if folder.is_symlink():
            raise ValueError('Export folder must belong to this user.')
        return folder

    def validate_preferences(self, patch):
        if not isinstance(patch, dict) or set(patch) - {'theme', 'fontScale', 'courseAssignments', 'browserMigrationComplete', 'raceTags'}:
            raise ValueError('Unknown preference.')
        if 'theme' in patch and patch['theme'] not in ('dark', 'light'):
            raise ValueError('Invalid theme.')
        if 'fontScale' in patch and (type(patch['fontScale']) is not int or not 75 <= patch['fontScale'] <= 200 or patch['fontScale'] % 5):
            raise ValueError('Text size must be 75–200%, in steps of 5%.')
        if 'browserMigrationComplete' in patch and type(patch['browserMigrationComplete']) is not bool:
            raise ValueError('Migration status must be boolean.')
        if 'courseAssignments' in patch:
            assignments = patch['courseAssignments']
            if (not isinstance(assignments, dict) or len(assignments) > 10000
                    or any(not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_.~-]{1,240}', key)
                           or '..' in key or type(value) is not int or not 0 < value <= 9007199254740991
                           for key, value in assignments.items())):
                raise ValueError('Invalid course assignments.')
        if 'raceTags' in patch:
            tags = patch['raceTags']
            if (not isinstance(tags, dict) or len(tags) > 10000
                    or any(not isinstance(key, str) or len(key) > 300 or not isinstance(values, list) or len(values) > 20
                           or any(not isinstance(value, str) or not 1 <= len(value) <= 40 for value in values)
                           for key, values in tags.items())):
                raise ValueError('Invalid race tags.')
        return patch

    def update_preferences(self, patch):
        clean = self.validate_preferences(patch)
        candidate = deepcopy(self.settings)
        candidate['preferences'].update(clean)
        atomic_json(self.settings_path, candidate)
        self.settings = candidate
        return dict(self.settings['preferences'])

    def import_race(self, body):
        race_id, race = body.get('id'), body.get('race')
        if set(body) != {'id', 'race'} or not isinstance(race_id, str) or not re.fullmatch(r'local-[0-9a-f]{64}', race_id):
            raise ValueError('A deterministic local race ID is required.')
        if (not isinstance(race, dict) or race.get('schemaVersion') != 1
                or not isinstance(race.get('runners'), list) or not 1 <= len(race['runners']) <= 64
                or not isinstance(race.get('frames'), list) or len(race['frames']) > 100000
                or not isinstance(race.get('events'), list) or len(race['events']) > 100000
                or any(not isinstance(item, dict) for name in ('runners', 'frames', 'events') for item in race[name])):
            raise ValueError('A portable race document is required.')
        allowed = {'schemaVersion', 'id', 'title', 'synthetic', 'distance', 'courseId', 'conditions', 'laneDistanceMax',
                   'runners', 'frames', 'events', 'warnings', 'category', 'capturedAt', 'racedAt', 'racedAtSource', 'savedReplay', 'raceMode', 'raceDesignation', 'courseIdentity', 'distanceEvidence',
                   'grade', 'conditionEvidence', 'capture', 'randomSeed', 'simDataBase64', 'raceHorse', 'raceCourseSet',
                   'weather', 'groundCondition', 'season', 'raceType', 'raceGrade', 'startTimeType', 'raceInstanceId', 'raceProgramId',
                   'horseACT_version', 'trainedCharaArray', 'raceDistance', 'raceCourseAliases', 'raceDistanceAliases', 'originalRace'}
        if set(race) - allowed:
            raise ValueError('Unsupported portable race fields.')
        # Bound nested content before JSON serialization or recursive consumers.
        pending, nodes = [(race, 0, '')], 0
        while pending:
            value, depth, key = pending.pop()
            nodes += 1
            if depth > 24 or nodes > 1500000:
                raise ValueError('Race structure exceeds supported limits.')
            if isinstance(value, dict):
                if any(not isinstance(child, str) or len(child) > 256 or child in ('__proto__', 'prototype', 'constructor') for child in value):
                    raise ValueError('Invalid race field.')
                pending.extend((item, depth + 1, child) for child, item in value.items())
            elif isinstance(value, list):
                pending.extend((item, depth + 1, key) for item in value)
            elif isinstance(value, str):
                if len(value) > (MAX_RACE if key in ('simDataBase64', 'race_scenario') else 65536):
                    raise ValueError('Race text exceeds supported limits.')
            elif value is not None and type(value) not in (bool, int, float):
                raise ValueError('Invalid race value.')
        raw = json.dumps(race, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_RACE:
            raise ValueError('Race exceeds the file size limit.')
        target = self.inbox / (race_id + '.json')
        if target.is_symlink() or target.exists() and target.read_bytes() != raw:
            raise ValueError('This local race ID already belongs to a different document.')
        from storage import atomic_bytes
        atomic_bytes(target, raw)
        self._race_metadata.pop(target.name, None)
        self.library_changed()
        return self.races(1, race_id, summary=True)['races'][0]

    def ensure_certificate(self):
        if self.no_proxy or (self.ca_dir / 'disabled').exists():
            return
        from capture_store import load_store
        load_store(self.ca_dir)

    def certificate(self, force=False):
        if not force and time.monotonic() - self._cert_cache[0] < 3:
            return self._cert_cache[1]
        status = {'exists': False, 'trusted': False, 'store': 'CurrentUser\\Root'}
        try:
            raw = (self.ca_dir / 'umalytics-ca-cert.pem').read_bytes()
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization
            certificate = x509.load_pem_x509_certificate(raw)
            der = certificate.public_bytes(serialization.Encoding.DER)
            status.update(exists=True, trusted=current_user_trust(der),
                          sha256=hashlib.sha256(der).hexdigest().upper(),
                          sha1=hashlib.sha1(der).hexdigest().upper(),
                          subject=certificate.subject.rfc4514_string(),
                          replacedLegacy=(self.ca_dir / 'retired-roots.pem').is_file(),
                          identityMode='hostname-only' if (self.ca_dir / 'identity-v3.json').is_file() and (self.ca_dir / 'umalytics-api-key.dpapi').is_file() and not (self.ca_dir / 'umalytics-ca.pem').exists() and not (self.ca_dir / 'umalytics-ca.p12').exists() else 'legacy',
                          keyProtection='Windows user encryption' if (self.ca_dir / 'umalytics-api-key.dpapi').is_file() else None,
                          expiresAt=certificate.not_valid_after_utc.isoformat())
        except (OSError, ValueError):
            pass
        self._cert_cache = (time.monotonic(), status)
        return status

    def install_certificate(self, expected_hash):
        with self.install_lock:
            status = self.certificate(force=True)
            if not status['exists'] or not secrets.compare_digest(str(expected_hash), status['sha256']):
                raise ValueError('Certificate changed. Review its current fingerprint first.')
            if status.get('identityMode') != 'hostname-only':
                raise ValueError('Restart Umalytics to finish retiring the old capture certificate.')
            if status['trusted']:
                self.certificate_retry.set()
                return status
            if os.name != 'nt':
                raise ValueError('Windows CurrentUser certificate store is required.')
            # The fingerprint-bearing settings button is explicit consent. Windows
            # manages the CurrentUser Root security confirmation; do not add a second
            # application confirmation in front of it.
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization
            der = x509.load_pem_x509_certificate((self.ca_dir / 'umalytics-ca-cert.pem').read_bytes()).public_bytes(serialization.Encoding.DER)
            if hashlib.sha256(der).hexdigest().upper() != expected_hash or not current_user_trust(der, install=True):
                raise ValueError('Windows could not install the reviewed certificate.')
            self.certificate_retry.set()
            return self.certificate(force=True)

    def prepare_certificate(self):
        with self.lock, self.install_lock:
            from capture_store import load_store
            load_store(self.ca_dir)
            (self.ca_dir / 'disabled').unlink(missing_ok=True)
            self.certificate_retry.set()
            return self.certificate(force=True)

    def uninstall_certificate(self, expected_hash):
        with self.lock, self.install_lock:
            status = self.certificate(force=True)
            if not status['exists'] or not secrets.compare_digest(str(expected_hash), status['sha256']):
                raise ValueError('Certificate changed. Review its current fingerprint first.')
            self.stop_proxy()
            from capture_identity import remove_identity
            remove_identity(self.ca_dir)
            self.proxy_state = 'certificate_removed'
            return self.certificate(force=True)

    def delete_saved_data(self):
        from saved_data import saved_paths, delete_paths
        saved_paths(self.data_dir)  # Validate the whole tree before changing it.
        if self.updater.busy or self.updater.phase == 'restarting':
            raise ValueError('Wait for the app update to finish before deleting saved data.')
        if self.game_active():
            raise ValueError('Close the game before deleting saved data.')
        with self.operations:
            self.maintenance = True
            deadline = time.monotonic() + 30
            while self.active_operations > 1:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self.maintenance = False
                    raise ValueError('An operation is still running. Try again shortly.')
                self.operations.wait(remaining)
        try:
            with self.lock, self.install_lock:
                self.stop_proxy()
                from capture_identity import remove_identity
                remove_identity(self.ca_dir)
            self.debug_capture.disable()
            self.shutdown(stop_server=False)
            # close() cancels queues; wait for in-flight writers before deleting.
            for executor in (self.sandbox.executor, self.sandbox.render_executor,
                             self.sandbox.impact_executor, self.sandbox.batch_executor,
                             self.simulation.executor):
                executor.shutdown(wait=True, cancel_futures=True)
            for thread in (self.catalog.thread, self.updater.thread,
                           getattr(self.updater, 'worker', None), self.sandbox.auto_skills.thread, self.analysis_service.thread,
                           self.storage_optimizer.thread, self.library_watcher):
                if thread and thread is not threading.current_thread():
                    thread.join()
            with self.diagnostics.lock:
                self.diagnostics.suppressed = True
            # Include files created during shutdown, and revalidate links.
            delete_paths(self.data_dir, saved_paths(self.data_dir))
            return {'ok': True}
        except Exception:
            # Keep collection and requests paused on partial failure; never resume
            # with a half-deleted identity or library.
            raise

    def reveal_target(self, body):
        target = body.get('target')
        if set(body) != {'target'} or target not in ('data', 'exports', 'diagnostics'):
            raise ValueError('Reveal target is invalid.')
        folder = (diagnostics.log_directory(self.data_dir) if target == 'diagnostics'
                  else self.data_dir if target == 'data' else self.prepared_export_directory())
        if not folder.is_dir() or folder.is_symlink():
            raise ValueError('That folder is unavailable.')
        return {'path': str(folder), 'revealed': reveal_folder(folder)}

    def receive_status(self):
        # Shutdown still needs authenticated drain heartbeats until the owned
        # collector has finished saving and exited.
        while not self.closed.is_set() or self.proxy is not None:
            try:
                raw, address = self.status_socket.recvfrom(16384)
                if address[0] != '127.0.0.1':
                    continue
                message = json.loads(raw)
                if not isinstance(message, dict) or not secrets.compare_digest(str(message.get('token', '')), self.status_token):
                    continue
                status = message.get('status')
                if not isinstance(status, dict):
                    continue
                # Only aggregate counters and finite status markers cross IPC.
                clean = {key: value for key, value in status.items()
                         if isinstance(key, str) and len(key) < 64
                         and (type(value) is int and 0 <= value <= 2**63
                              or key == 'state' and value in ('starting', 'running', 'draining', 'stopped')
                              or key == 'stage' and value in ('probe', 'inspect')
                              or key == 'lastGameTrafficAt' and (value is None or isinstance(value, str) and len(value) < 64))}
                with self.status_lock:
                    if not secrets.compare_digest(str(message.get('token', '')), self.status_token):
                        continue
                    self.collector_status_at = time.monotonic()
                    captured = clean.get('races_written', 0) != self.collector_status.get('races_written', 0)
                    self.collector_status = clean
                if captured and hasattr(self, 'analysis_service'):
                    self.library_changed()
            except socket.timeout:
                pass
            except (OSError, ValueError, TypeError):
                if self.closed.is_set() and self.proxy is None:
                    return

    def proxy_status(self):
        status = {'state': self.proxy_state, 'port': self.proxy_port, 'running': bool(self.proxy and self.proxy.poll() is None),
                  'collectionEnabled': self.settings['collectionEnabled'], 'stage': getattr(self, 'proxy_stage', 'probe')}
        if self.proxy and self.proxy.poll() is not None:
            status['state'] = 'crashed'
        if status['running']:
            with self.status_lock:
                status.update(self.collector_status)
                status['state'] = self.collector_status.get('state', 'starting')
                last = self.collector_status_at
                age = time.monotonic() - (last or self.collector_started_at)
                timeout = COLLECTOR_HEARTBEAT_TIMEOUT if last else COLLECTOR_START_TIMEOUT
                if age > timeout:
                    status['state'] = 'stalled'
        status['listening'] = status['running'] and status['state'] == 'running'
        status['activeGameConnections'] = status.get('activeGameConnections', 0) if status['listening'] else 0
        status['gameConnected'] = status['activeGameConnections'] > 0
        status.setdefault('lastGameTrafficAt', None)
        return status

    def export_json(self, body):
        filename, content = body.get('filename'), body.get('content')
        reveal = body.get('reveal', True)
        if (set(body) - {'filename', 'content', 'reveal'} or type(reveal) is not bool or not isinstance(filename, str)
                or not re.fullmatch(r'[^<>:"/\\|?*\x00-\x1f]{1,120}\.json', filename)
                or filename.startswith('.') or filename.endswith(' .json')
                or filename.split('.')[0].rstrip(' ').upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
                or not isinstance(content, str)):
            raise ValueError('A safe JSON filename and JSON content are required.')
        raw = content.encode('utf-8')
        if not 0 < len(raw) <= MAX_RACE:
            raise ValueError('Export exceeds the file size limit.')
        from reference_data import strict_json
        document = strict_json(raw)
        if not isinstance(document, (dict, list)):
            raise ValueError('Export must contain a JSON object or array.')
        if self.settings.get('anonymizeExports', True):
            anonymous = anonymize_trainers(document)
            if anonymous != document:
                raw = json.dumps(anonymous, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
        with self.export_lock:
            folder = self.prepared_export_directory()
            target = folder / filename
            index = 1
            while target.exists():
                target = folder / f'{Path(filename).stem} ({index}).json'
                index += 1
            temporary = target.with_suffix('.partial')
            try:
                with temporary.open('xb') as stream:
                    stream.write(raw)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        return {'filename': target.name, 'path': str(target), 'revealed': reveal_file(target) if reveal else False}

    def stop_proxy(self):
        if self.proxy and self.proxy.poll() is None:
            self.diagnostics.event('collector_stop_requested', child_pid=self.proxy.pid)
            self.stop_path.touch()
            try:
                while True:
                    try:
                        self.proxy.wait(timeout=8)
                        break
                    except subprocess.TimeoutExpired:
                        # Fresh drain heartbeats mean accepted responses are
                        # still saving. Do not kill their writer on a timer.
                        if self.proxy_status()['state'] != 'draining':
                            raise
            except subprocess.TimeoutExpired:
                self.diagnostics.event('collector_stop_timeout', child_pid=self.proxy.pid)
                if os.name == 'nt':
                    # A frozen collector has a bootloader parent. Stop only the
                    # tree rooted at our retained Popen child, never by name or
                    # by a listener discovered elsewhere on the machine.
                    try:
                        subprocess.run(['taskkill', '/PID', str(self.proxy.pid), '/T', '/F'],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=5)
                    except (OSError, subprocess.TimeoutExpired) as error:
                        self.diagnostics.exception('collector_tree_stop_failed', error)
                if self.proxy.poll() is None:
                    self.proxy.terminate()
                self.proxy.wait(timeout=5)
        if self.proxy:
            self.diagnostics.event('collector_stopped', child_pid=self.proxy.pid, code=self.proxy.poll())
        self.proxy = None

    def supervise(self):
        identity_ready = False
        retry_after = 0
        first = True
        while not self.closed.wait(0 if first else 1):
            first = False
            with self.lock:
                if not identity_ready:
                    if not self.certificate_retry.is_set():
                        continue
                    self.certificate_retry.clear()
                    try:
                        self.ensure_certificate()
                        identity_ready = True
                    except Exception as error:
                        self.diagnostics.exception('certificate_setup_failed', error)
                        self.proxy_state = 'certificate_error'
                        # Retry after explicit repair, without repeating trust
                        # prompts or ending supervision permanently.
                        continue
                if (self.ca_dir / 'disabled').exists():
                    self.stop_proxy()
                    self.proxy_state = 'certificate_removed'
                    continue
                trusted = self.certificate()['trusted']
                if self.no_proxy:
                    self.stop_proxy()
                    self.proxy_state = 'disabled'
                    continue
                desired_stage = 'inspect' if trusted else 'probe'
                if self.proxy and self.proxy.poll() is None:
                    if getattr(self, 'proxy_stage', None) != desired_stage or self.proxy_status()['state'] == 'stalled':
                        self.stop_proxy()
                        retry_after = 0
                    else:
                        self.proxy_state = 'running'
                        continue
                if self.proxy and self.proxy.poll() is not None:
                    self.diagnostics.event('collector_exited', child_pid=self.proxy.pid, code=self.proxy.returncode)
                    self.proxy = None
                if time.monotonic() < retry_after:
                    continue
                self.stop_path.unlink(missing_ok=True)
                self.status_path.unlink(missing_ok=True)
                with self.status_lock:
                    self.collector_status = {}
                    self.collector_status_at = 0.0
                    self.collector_started_at = time.monotonic()
                    self.status_token = secrets.token_urlsafe(32)
                env = dict(os.environ, UMATRACE_STATUS_TOKEN=self.status_token)
                try:
                    self.proxy = subprocess.Popen(command('--collector', '--stage', desired_stage, '--proxy-port', str(self.proxy_port), '--data-dir', str(self.data_dir), '--status-port', str(self.status_socket.getsockname()[1])),
                                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, env=env)
                    self.proxy_stage = desired_stage
                    self.proxy_state = 'starting'
                    self.diagnostics.event('collector_started', child_pid=self.proxy.pid)
                except OSError as error:
                    self.diagnostics.exception('collector_start_failed', error)
                    self.proxy = None
                    self.proxy_state = 'start_failed'
                retry_after = time.monotonic() + 15
        with self.lock:
            self.stop_proxy()

    def summary_reference(self):
        raw = self.race_metadata()
        manifest = self.reference_data.status.get('manifestSha256')
        previous = getattr(self, '_summary_digest', None)
        digest = previous[1] if previous and previous[0] is raw else hashlib.sha256(raw).hexdigest()
        self._summary_digest = (raw, digest)
        key = (manifest, digest)
        if key != self._summary_reference_key:
            try:
                courses = json.loads(self.reference_data.assets.get('courses.json', b'{}'))
                metadata = json.loads(raw)
                instances = metadata.get('raceInstances', {}) if isinstance(metadata, dict) else {}
                self._summary_programs = metadata.get('racePrograms', {}) if isinstance(metadata, dict) else {}
                self._summary_reference = (courses if isinstance(courses, dict) else {},
                                           instances if isinstance(instances, dict) else {})
            except (ValueError, TypeError):
                self._summary_reference = ({}, {})
            self._summary_reference_key = key
        return self._summary_reference

    def race_metadata(self):
        raw = self.reference_data.assets.get('metadata.json', b'{}')
        return self.game_race_data.metadata(raw)

    def summary_course(self, entry, reference):
        # Read only finite public race metadata. Never parse scenarios or runner
        # telemetry just to populate a history row.
        records = [entry] + [entry[key] for key in ('race_start_info', 'room_info') if isinstance(entry.get(key), dict)]
        def number(value, limit=9007199254740991):
            if isinstance(value, str) and re.fullmatch(r'\d{1,16}', value):
                value = int(value)
            return int(value) if type(value) in (int, float) and 0 < value <= limit and value == int(value) else None
        def first_number(aliases, sources=records, limit=9007199254740991):
            return next((valid for source in sources for key in aliases if (valid := number(source.get(key), limit)) is not None), None)
        course_records = []
        course_value = None
        for record in records:
            for key in ('race_course_set', 'raceCourseSet', 'RaceCourseSet', '<RaceCourseSet>k__BackingField'):
                value = record.get(key)
                if isinstance(value, dict):
                    course_records.append(value)
                elif course_value is None:
                    course_value = number(value)
        course = first_number(('id', 'Id', 'course_id', 'courseId', '<Id>k__BackingField'), course_records)
        course = course or first_number(('race_course_id', 'raceCourseId', 'course_id', 'courseId', 'CourseId')) or course_value
        identity = entry.get('courseIdentity') if isinstance(entry.get('courseIdentity'), dict) else {}
        instance = first_number(('race_instance_id', 'raceInstanceId', 'RaceInstanceId')) or number(identity.get('raceInstanceId'))
        if instance is None and entry.get('race_category',entry.get('category')) == 'career':
            program = first_number(('race_program_id','raceProgramId'))
            instance = number(getattr(self,'_summary_programs',{}).get(str(program)))
        courses, instances = reference
        from_instance = False
        if course is None and instance is not None:
            course = number(instances.get(str(instance)))
            from_instance = course is not None
        distance = first_number(('distance', 'race_distance', 'raceDistance', 'Distance', '<Distance>k__BackingField'), records + course_records, 10000)
        if distance is None and course is not None:
            reference_course = courses.get(str(course), {})
            if isinstance(reference_course, dict):
                distance = number(reference_course.get('distance'), 10000)
        conditions = entry.get('conditions') if isinstance(entry.get('conditions'), dict) else {}
        def condition(aliases, normalized):
            for value in [conditions.get(normalized)] + [record.get(key) for record in records for key in aliases]:
                if type(value) in (int, float) and -1000 <= value <= 1000:
                    return str(value)
                if isinstance(value, str) and 0 < len(value.strip()) <= 32 and not any(ord(char) < 32 or ord(char) == 127 for char in value):
                    return value.strip()
            return None
        result = {'courseId': course, 'distance': distance,
                  'conditions': {'weather': condition(('weather', 'Weather', '<Weather>k__BackingField'), 'weather'),
                                 'ground': condition(('ground_condition', 'groundCondition', 'GroundCondition', '<GroundCondition>k__BackingField'), 'ground'),
                                 'season': condition(('season', 'Season', '<Season>k__BackingField'), 'season')}}
        if instance is not None:
            result['raceInstanceId'] = instance
        source = identity.get('source')
        allowed_sources = ('recorded', 'race-instance', 'filename-race-instance', 'manual', 'skill-conditions', 'unknown')
        if source not in allowed_sources or source == 'unknown' and course is not None:
            source = 'race-instance' if from_instance else 'recorded' if course is not None else 'unknown'
        result['courseIdentity'] = {'source': source, **({'raceInstanceId': instance} if instance is not None else {})}
        return result

    def archived_career_program(self, entry):
        # The collector archives the response and writes the replay separately.
        # Capture time narrows the search. Only identical scenario bytes establish identity.
        if entry.get('race_category') != 'other' or not isinstance(entry.get('race_scenario'), str):
            return None
        captured = entry.get('captured_at')
        if not isinstance(captured, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?\+00:00', captured):
            return None
        prefix = captured[:19].replace('-', '').replace(':', '')
        folder = self.inbox.parent / 'cache' / 'responses'
        if any(p.is_symlink() or getattr(p, 'is_junction', lambda: False)() for p in (folder, folder.parent)):
            return None
        programs = set()
        for index, path in enumerate(folder.glob(prefix + '-????????.json')):
            if index >= 16:
                return None
            try:
                if path.is_symlink() or path.stat().st_size > MAX_RACE:
                    continue
                archive = json.loads(path.read_bytes())
                if not isinstance(archive, dict) or archive.get('status') != 200:
                    continue
                route = archive.get('route')
                from career_shops import VENUS
                if route not in (VENUS+'race_start', VENUS+'venus_race_start'):
                    continue
                data = archive['body']['data']
                if route.endswith('/venus_race_start'):
                    data = data['venus_data_set']
                if data['race_scenario'] == entry['race_scenario']:
                    program = data['race_start_info']['program_id']
                    if type(program) is int and 0 < program <= 2**31-1:
                        programs.add(program)
            except (KeyError, OSError, TypeError, ValueError):
                continue
        return next(iter(programs)) if len(programs) == 1 else None

    def recovered_program(self, entry, digest):
        if entry.get('race_category') != 'other':
            return None
        from storage import linked
        folder = self.inbox.parent / 'cache' / 'race-programs'
        path = folder / (digest + '.json')
        if any(linked(p) for p in (path, folder, folder.parent)):
            return None
        try:
            if path.exists() and path.stat().st_size < 256:
                stored = json.loads(path.read_bytes())
                if type(stored) is int and 0 < stored <= 2**31-1:
                    return stored
        except (OSError, ValueError):
            pass
        program = self.archived_career_program(entry)
        if program is not None:
            try:
                folder.mkdir(exist_ok=True, parents=True)
                atomic_json(path, program)
            except OSError:
                pass
        return program

    def races(self, limit=200, wanted=None, summary=False, offset=0):
        results = []
        total = 0
        wanted_file = wanted
        wanted_index = None
        reference = self.summary_reference()
        reference_key = self._summary_reference_key
        if wanted and '~' in wanted:
            base, _, suffix = wanted.rpartition('~')
            if suffix.isdigit():
                wanted_file, wanted_index = base, int(suffix)
        if wanted_file:
            # A click or lease check needs only its own capture. Keep the
            # containment and symlink checks used by the full library scan.
            paths = []
            if not any(c in wanted_file for c in '/\\:\x00') and not reserved_race_name(wanted_file):
                candidate = self.inbox / (wanted_file+'.json')
                if candidate.is_file() and not candidate.is_symlink():
                    paths = [candidate]
        else:
            paths = sorted((p for p in self.inbox.glob('*.json') if not p.is_symlink()), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in paths:
            if wanted_file and path.stem != wanted_file:
                continue
            try:
                stat = path.stat()
                if stat.st_size > MAX_RACE or path.resolve().parent != self.inbox.resolve():
                    continue
                cached = self._race_metadata.get(path.name)
                cache_key = (stat.st_mtime_ns, stat.st_size, reference_key)
                if summary and cached and cached[0] == cache_key:
                    results.extend(dict(item) for item in cached[1])
                    continue
                with path.open('rb') as stream:
                    raw = stream.read(MAX_RACE + 1)
                if len(raw) > MAX_RACE or len(raw) != stat.st_size or path.stat().st_mtime_ns != stat.st_mtime_ns:
                    continue
                data = json.loads(raw.decode('utf-8-sig'))
                if not isinstance(data, (dict, list)):
                    continue
                if not summary and total + len(raw) > MAX_LIST:
                    break
                total += len(raw)
                common = {'filename': path.name,
                          'receivedAt': datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()}
                entries = data if isinstance(data, list) else [data]
                metadata = []
                for index, entry in enumerate(entries):
                    if not isinstance(entry, dict):
                        continue
                    race_raw = raw if len(entries) == 1 else json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
                    item = dict(common, id=path.stem if path.stem.startswith('local-') and len(entries) == 1 else f'{path.stem}~{index}', sha256=hashlib.sha256(race_raw).hexdigest())
                    original = entry.get('originalRace', entry.get('original_race'))
                    if isinstance(original, dict):
                        # Catalog identity only; full provenance remains on the
                        # selected document. Never infer eligibility from labels.
                        item['originalRaceEvidenceSha256'] = hashlib.sha256(json.dumps(original,
                            sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()).hexdigest()
                    if isinstance(entry.get('synthetic'), bool):
                        item['synthetic'] = entry['synthetic']
                    if isinstance(entry.get('title'), str):
                        item['title'] = entry['title'][:200]
                    if path.name.startswith('observed-') and entry.get('race_category') == 'other':
                        program = Service.recovered_program(self, entry, item['sha256'])
                        if program is not None:
                            item['recoveredProgram'] = program
                            entry = {**entry, 'race_category': 'career', 'race_program_id': program}
                    category = entry.get('race_category', entry.get('category'))
                    if isinstance(category, str):
                        item['category'] = category[:200]
                    item.update(self.summary_course(entry, reference))
                    raced_at = entry.get('raced_at', entry.get('racedAt'))
                    if isinstance(raced_at, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?', raced_at):
                        item['racedAt'] = raced_at
                    mode = entry.get('race_mode', entry.get('raceMode'))
                    if mode in ('practice', 'room'):
                        item['raceMode'] = mode
                    if entry.get('saved_replay') is True or entry.get('savedReplay') is True:
                        item['savedReplay'] = True
                    elif entry.get('saved_replay') is False or entry.get('savedReplay') is False:
                        item['savedReplay'] = False
                    designation = entry.get('race_designation', entry.get('raceDesignation'))
                    if designation in ('practice-live', 'practice-saved', 'room-live', 'room-saved'):
                        item['raceDesignation'] = designation
                    metadata.append(item)
                self._race_metadata[path.name] = (cache_key, metadata)
                if summary:
                    results.extend(metadata)
                elif wanted_index is not None:
                    selected = next((item for item in metadata if item['id'] == wanted), None)
                    if selected:
                        results.append(dict(selected, data=[entries[wanted_index]]))
                else:
                    item = dict(common, id=path.stem, sha256=hashlib.sha256(raw).hexdigest(), data=data)
                    if metadata:
                        for key in ('title', 'category', 'courseId', 'distance', 'conditions', 'raceInstanceId', 'courseIdentity', 'originalRaceEvidenceSha256', 'recoveredProgram'):
                            if key in metadata[0]:
                                item[key] = metadata[0][key]
                    results.append(item)
                if not summary and len(results) >= limit + offset:
                    break
            except (OSError, ValueError, UnicodeError):
                continue
        if summary:
            page = results[offset:offset + limit]
            return {'races': page, 'total': len(results), 'nextOffset': offset + len(page) if offset + len(page) < len(results) else None}
        return results[offset:offset + limit]

    def race_source(self, race_id, expected_sha256=None):
        """Export the saved document without passing it through the analysis schema."""
        if not isinstance(race_id, str) or not 1 <= len(race_id) <= 240 or any(part in race_id for part in ('/', '\\', '..')):
            raise ValueError('Invalid race.')
        stem, sep, suffix = race_id.rpartition('~')
        index = int(suffix) if sep and suffix.isdigit() else None
        path = self.inbox / f'{stem if index is not None else race_id}.json'
        if path.is_symlink() or not path.is_file() or path.resolve().parent != self.inbox.resolve():
            raise ValueError('Race not found.')
        with path.open('rb') as stream:
            raw = stream.read(MAX_RACE + 1)
        if len(raw) > MAX_RACE:
            raise ValueError('Race is too large.')
        data = json.loads(raw.decode('utf-8-sig'))
        entries = data if isinstance(data, list) else [data]
        if index is None:
            if len(entries) != 1:
                raise ValueError('Select one saved race to export.')
            index = 0
        if index >= len(entries) or not isinstance(entries[index], dict):
            raise ValueError('Race not found.')
        selected = json.dumps(entries[index], ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
        digest = hashlib.sha256(raw if len(entries) == 1 else selected).hexdigest()
        if expected_sha256 is not None and expected_sha256 != digest:
            raise StaleAnalysis('The saved race changed. Reopen it before exporting.')
        # A single capture keeps its original bytes. A multi-race file exports
        # only the selected record, with Python preserving integer precision.
        if self.settings.get('anonymizeExports', True):
            return json.dumps(anonymize_trainers(entries[index]), ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
        return raw if isinstance(data, dict) else selected

    def delete_race(self, race_id):
        if not isinstance(race_id, str) or not 1 <= len(race_id) <= 240 or any(part in race_id for part in ('/', '\\', '..')):
            raise ValueError('Invalid race.')
        stem, sep, suffix = race_id.rpartition('~')
        index = int(suffix) if sep and suffix.isdigit() else None
        file_stem = stem if index is not None else race_id
        path = self.inbox / f'{file_stem}.json'
        if path.is_symlink() or not path.is_file() or path.resolve().parent != self.inbox.resolve():
            raise ValueError('Race not found.')
        raw = path.read_bytes()
        if len(raw) > MAX_RACE:
            raise ValueError('Race not found.')
        data = json.loads(raw.decode('utf-8-sig'))
        if isinstance(data, list):
            if index is None or index < 0 or index >= len(data):
                raise ValueError('Race not found.')
            if not isinstance(data[index], dict):
                raise ValueError('Race not found.')
            # Preserve every surviving ~index identity, hash, tag, and route.
            data[index] = None
            if not any(isinstance(entry, dict) for entry in data):
                path.unlink()
            else:
                temporary = path.with_suffix('.json.tmp')
                temporary.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                temporary.replace(path)
        elif index not in (None, 0):
            raise ValueError('Race not found.')
        else:
            path.unlink()
        self._race_metadata.pop(path.name, None)
        self.library_changed()
        return {'ok': True}

    def shutdown(self, stop_server=True):
        self.diagnostics.event('service_shutdown_requested')
        self.storage_optimizer.close()
        self.advisor.close()
        self.sandbox.close()
        self.catalog.close()
        self.closed.set()
        self.library_watcher.join(timeout=1)
        self.analysis_service.close()
        self.simulation.close()
        self.updater.close()
        if self.server and stop_server:
            threading.Thread(target=self.server.shutdown, daemon=True).start()


def make_handler(service):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def send(self, status, value=None, raw=None, content_type='application/json; charset=utf-8'):
            body = raw if raw is not None else json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
            self.send_response(status)
            for key, val in {'Content-Type': content_type, 'Content-Length': str(len(body)), 'Cache-Control': 'no-store',
                             'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY',
                             'Content-Security-Policy': "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"}.items():
                self.send_header(key, val)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def allowed(self, mutation=False):
            port = self.server.server_port
            hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
            origin = self.headers.get('Origin')
            if self.headers.get('Host') not in hosts or (origin is not None and origin not in {'http://' + host for host in hosts}):
                self.send(403, {'error': 'Local origin required.'})
                return False
            if self.headers.get('Sec-Fetch-Site') == 'cross-site':
                self.send(403, {'error': 'Cross-site request refused.'})
                return False
            if mutation and (origin is None or not secrets.compare_digest(self.headers.get('X-UmaTrace-CSRF', ''), service.csrf)):
                self.send(403, {'error': 'Explicit local app request required.'})
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            url = urlsplit(self.path)
            path = url.path
            try:
                if path == '/api/health':
                    service.analysis_service.window_active()
                    service.updater.refresh_app_identity()
                    self.send(200, {'ok': True, 'app': 'UmaTrace', 'mode': 'desktop', 'staticReady': bool(service.frontend.asset('/')) or '/' in service.assets,
                                    'installedRaceRevision': service.game_race_data.read().get('installedGameRaceSource', {}).get('sha256'),
                                    'analysisService': service.analysis_service.available, 'analysisBackground': service.analysis_service.status(), 'analysisEvents': True,
                                    'storageOptimization': service.storage_optimizer.status(),
                                    'advisorOpen': service.career_notification(),
                                    'csrfToken': service.csrf, 'debugCapture': service.debug_capture.status(), 'proxy': service.collector_health(), 'certificate': service.certificate(),
                                    'launchOption': steam_launch_option(service),
                                    'dataDirectory': str(service.data_dir),
                                    'version': service.updater.version, 'buildNumber': service.updater.build,
                                    'dataSha256': service.bundled_data_sha256,
                                    'runtimeBuildSha256': service.runtime_build_sha256,
                                    'update': service.updater.status(),
                                    'storageNotices': service.storage_notices,
                                    'runtimeExecutable': str(Path(sys.executable).resolve())})
                elif path == '/api/catalog':
                    self.send(200, service.catalog.status() if parse_qs(url.query).get('status', [''])[0] == '1' else service.catalog.snapshot())
                elif path == '/api/simulator/capabilities':
                    self.send(200, service.sandbox.capabilities())
                elif path == '/api/simulator/library':
                    self.send(200, service.sandbox.library())
                elif path == '/api/veterans':
                    query = parse_qs(url.query)
                    self.send(200, service.veterans.get(query.get('after', [None])[0], query.get('summary', ['0'])[0] == '1'))
                elif path == '/api/simulator/jobs':
                    self.send(200, service.sandbox.jobs())
                elif path == '/api/simulator/impacts':
                    from skill_automation import impact_view
                    self.send(200, [impact_view(j) for j in service.sandbox.impacts(parse_qs(url.query).get('id', [''])[0])])
                elif path == '/api/simulator/auto-impacts':
                    self.send(200, service.sandbox.auto_skills.status(parse_qs(url.query).get('id', [''])[0]))
                elif path == '/api/simulator/job':
                    query = parse_qs(url.query)
                    value = service.sandbox.job(query.get('id', [''])[0],
                        int(query['after'][0]) if 'after' in query else None, query.get('status', ['0'])[0] != '1')
                    if query.get('impact', ['0'])[0]=='1':
                        from skill_automation import impact_view
                        value = impact_view(value)
                    self.send(200, value)
                elif path == '/api/simulator/dashboard':
                    query = parse_qs(url.query)
                    self.send(200, raw=service.sandbox.dashboard(query.get('id', [''])[0], int(query.get('index', ['-1'])[0])), content_type='application/gzip')
                elif path == '/api/analysis/events':
                    self.send(200, service.events.wait(int(parse_qs(url.query).get('after', ['0'])[0])))
                elif path.startswith('/api/analysis/reference/'):
                    self.send(200, raw=service.analysis_service.reference(path.rsplit('/', 1)[-1]), content_type='application/gzip')
                elif path == '/api/settings':
                    self.send(200, service.public_settings())
                elif path == '/api/preferences':
                    self.send(200, service.settings['preferences'])
                elif path == '/api/simulation/status':
                    self.send(200, service.simulation.status())
                elif path.startswith('/api/simulation/artifacts/'):
                    raw, kind = service.simulation.artifact(path.rsplit('/', 1)[-1])
                    self.send(200, raw=raw, content_type=kind)
                elif path.startswith('/api/simulation/races/'):
                    query = parse_qs(url.query)
                    self.send(200, service.simulation.get(unquote(path[len('/api/simulation/races/'):]),
                        query.get('jobId', [''])[0], query.get('include', [''])[0] == 'payloads'))
                elif path.startswith('/api/analysis/races/'):
                    key = parse_qs(url.query).get('key', [''])[0]
                    raw = service.analysis_service.payload(unquote(path[len('/api/analysis/races/'):]), key)
                    self.send(200, raw=raw, content_type='application/gzip')
                elif path == '/api/analysis-cache' or path.startswith('/api/analysis-cache/'):
                    from analysis_cache import AnalysisCache
                    with service.lock:
                        self.send(200, AnalysisCache(service.data_dir).read(path.split('/api/analysis-cache/')[1] if path.startswith('/api/analysis-cache/') else None))
                elif path == '/api/licenses':
                    self.send(200, raw=service.notices, content_type='text/plain; charset=utf-8')
                elif path == '/api/debug-capture':
                    self.send(200, service.debug_capture.status())
                elif path == '/api/certificate':
                    self.send(200, service.certificate())
                elif path == '/api/data/status':
                    self.send(200, service.reference_data.status)
                elif path in ('/api/race-reference', '/api/installed-reference'):
                    self.send(200, service.game_race_data.read())
                elif path == '/api/update/status':
                    self.send(200, service.updater.status())
                elif path == '/api/races':
                    query = parse_qs(url.query)
                    limit = min(200, max(1, int(query.get('limit', ['200'])[0])))
                    offset = max(0, int(query.get('offset', ['0'])[0]))
                    summary = query.get('summary', ['0'])[0] == '1'
                    result = service.races(limit, summary=summary, offset=offset)
                    self.send(200, result if summary else {'races': result})
                elif path == '/api/races/latest':
                    self.send(200, next(iter(service.races(1)), {'filename': None, 'receivedAt': None, 'sha256': None, 'data': None}))
                elif path.startswith('/api/races/') and path.endswith('/source'):
                    race_id = unquote(path[len('/api/races/'):-len('/source')])
                    expected = parse_qs(url.query).get('sha256', [None])[0]
                    self.send(200, raw=service.race_source(race_id, expected))
                elif path.startswith('/api/races/'):
                    found = service.races(1, unquote(path[len('/api/races/'):]))
                    self.send(200 if found else 404, found[0] if found else {'error': 'Race not found.'})
                elif path.startswith('/data/') and path[len('/data/'):] in service.reference_data.assets:
                    name = path[len('/data/'):]
                    self.send(200, raw=service.reference_data.assets[name], content_type='application/json' if name.endswith('.json') else 'text/plain; charset=utf-8')
                elif (frontend_asset := service.frontend.asset(path)) is not None:
                    raw, kind = frontend_asset
                    self.send(200, raw=raw, content_type=kind)
                elif path in service.assets:
                    raw, kind = service.assets[path]
                    self.send(200, raw=raw, content_type=kind)
                else:
                    self.send(404, {'error': 'Not found.'})
            except StaleAnalysis as error:
                self.send(409, {'error': str(error)})
            except (ValueError, TypeError):
                self.send(400, {'error': 'Invalid request.'})
            except Exception as error:
                service.diagnostics.exception('http_get_failed', error)
                self.send(500, {'error': 'Local operation failed.'})

        do_HEAD = do_GET

        def do_POST(self):
            if not self.allowed(mutation=True):
                return
            try:
                if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                    raise ValueError('JSON request required.')
                length = int(self.headers.get('Content-Length', '0'))
                limit = 24 * 1024 * 1024 if self.path == '/api/advisor/import' else 34 * 1024 * 1024 if self.path == '/api/analysis-cache' else MAX_LIST if self.path == '/api/exports' else MAX_RACE + 16384 if self.path == '/api/races/import' else 8 * 1024 * 1024 if self.path == '/api/simulator/library' else 1024 * 1024 if self.path == '/api/preferences' or self.path.startswith('/api/simulator/') else 16384
                if length < 1 or length > limit or self.headers.get('Transfer-Encoding'):
                    raise ValueError('Request body size is invalid.')
                from reference_data import strict_json
                body = strict_json(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError('JSON object required.')
                if self.path == '/api/response-archive':
                    self.send(200, service.archive.dispatch(body))
                elif self.path.startswith('/api/advisor/'):
                    self.send(200, service.advisor.dispatch(self.path[13:],body))
                elif self.path == '/api/simulator/library':
                    self.send(200, service.sandbox.save(body))
                elif self.path == '/api/simulator/from-race':
                    self.send(200, service.sandbox.from_race(body))
                elif self.path == '/api/simulator/run':
                    self.send(202, service.sandbox.submit(body))
                elif self.path == '/api/simulator/popularity':
                    self.send(200, service.sandbox.popularity(body))
                elif self.path == '/api/simulator/auto-impacts':
                    self.send(200, service.sandbox.auto_skills.ensure(body.get('jobId'), body.get('enabled')))
                elif self.path == '/api/simulator/cancel':
                    self.send(200, service.sandbox.cancel(body.get('jobId')))
                elif self.path == '/api/simulator/open':
                    self.send(202, service.sandbox.open_run(body))
                elif self.path == '/api/exports':
                    self.send(200, service.export_json(body))
                elif self.path == '/api/update/check':
                    self.send(200, service.updater.check())
                elif self.path == '/api/update/install':
                    self.send(200, service.updater.install())
                elif self.path == '/api/update/restart':
                    result = service.updater.restart(body.get('token'))
                    service.diagnostics.event('update_restart_authorized')
                    self.send(200, result)
                elif self.path == '/api/update/abort':
                    self.send(200, service.updater.abort(body.get('token')))
                elif self.path == '/api/game/launch-state':
                    self.send(200, service.launcher_state(body))
                elif self.path == '/api/races/import':
                    with service.lock:
                        result = service.import_race(body)
                    self.send(200, result)
                elif self.path.startswith('/api/simulation/races/'):
                    suffix = self.path[len('/api/simulation/races/'):]
                    if suffix.endswith('/inference'):
                        self.send(200, service.simulation.authorize(unquote(suffix[:-len('/inference')]), body))
                    else:
                        job = service.simulation.submit(unquote(suffix), body)
                        self.send(200 if job['phase'] == 'complete' else 202, job)
                elif self.path.startswith('/api/analysis/races/'):
                    self.send(200, service.analysis_service.request(unquote(self.path[len('/api/analysis/races/'):]), body))
                elif self.path == '/api/preferences':
                    with service.lock:
                        result = service.update_preferences(body)
                    self.send(200, result)
                elif self.path == '/api/analysis-cache':
                    from analysis_cache import AnalysisCache
                    with service.lock:
                        if body.get('action') in ('purge', 'revision', 'remove', 'policy') and getattr(service, 'analysis_service', None):
                            service.analysis_service.changed()
                        self.send(200, AnalysisCache(service.data_dir).update(body))
                elif self.path == '/api/settings':
                    with service.lock:
                        result = service.update_settings(body)
                    self.send(200, result)
                elif self.path == '/api/debug-capture/prepare':
                    self.send(200, service.debug_capture.prepare())
                elif self.path == '/api/debug-capture':
                    self.send(200, service.debug_capture.update(body))
                elif self.path == '/api/logs/clear':
                    if body.get('confirm') != 'DELETE LOGS':
                        raise ValueError('Confirm deletion of diagnostics and raw debug captures.')
                    self.send(200, service.debug_capture.clear())
                elif self.path == '/api/data/delete':
                    if body != {'confirm': 'DELETE ALL DATA'}:
                        raise ValueError('Confirm deletion of all saved data.')
                    result = service.delete_saved_data()
                    self.send(200, result)
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                elif self.path == '/api/certificate/prepare':
                    self.send(200, service.prepare_certificate())
                elif self.path == '/api/certificate/install':
                    self.send(200, service.install_certificate(body.get('sha256')))
                elif self.path == '/api/certificate/uninstall':
                    self.send(200, service.uninstall_certificate(body.get('sha256')))
                elif self.path == '/api/reveal':
                    self.send(200, service.reveal_target(body))
                elif self.path == '/api/data/update':
                    with service.update_lock:
                        result = service.reference_data.update()
                    self.send(200, result)
                elif self.path == '/api/races/delete':
                    race_id = body.get('id')
                    with service.lock:
                        result = service.delete_race(race_id)
                    self.send(200, result)
                elif self.path == '/api/app/exit':
                    if body.get('onlyIfIdle') is True:
                        if service.game_active():
                            self.send(409, {'error': 'Close the game before updating Umalytics. Capture may still be running.'})
                            return
                    self.send(200, {'ok': True})
                    service.shutdown()
                else:
                    self.send(404, {'error': 'Not found.'})
            except QueueFull as error:
                self.send(429, {'error': str(error)})
            except StaleAnalysis as error:
                self.send(409, {'error': str(error)})
            except (ValueError, TypeError, RecursionError) as error:
                self.send(400, {'error': str(error)})
            except Exception as error:
                service.diagnostics.exception('http_post_failed', error)
                self.send(500, {'error': 'Local operation failed.'})

    def tracked(method):
        def run(handler):
            with service.operations:
                if service.maintenance:
                    handler.send(503, {'error': 'Saved data deletion is in progress. Close Umalytics when it finishes.'})
                    return
                service.active_operations += 1
            try:
                return method(handler)
            finally:
                with service.operations:
                    service.active_operations -= 1
                    service.operations.notify_all()
        return run
    Handler.do_GET = tracked(Handler.do_GET)
    Handler.do_HEAD = Handler.do_GET
    Handler.do_POST = tracked(Handler.do_POST)
    return Handler


def collector(data_dir, stage='probe', proxy_port=PROXY_PORT, status_port=0):
    # mitmproxy is imported only in this worker; its stdout/stderr never reach logs.
    from capture_store import run_collector
    addon = RESOURCE_ROOT / 'scripts' / 'proxy' / 'observer.py'
    args = ['--mode', 'regular', '--listen-host', '127.0.0.1', '--listen-port', str(proxy_port),
            '--scripts', str(addon), '--set', f'confdir={data_dir / "capture"}',
            '--set', 'flow_detail=0', '--set', 'termlog_verbosity=error', '--set', 'ssl_insecure=false',
            '--set', 'save_stream_file=', '--set', 'hardump=', '--set', 'onboarding=false',
            '--set', 'stream_large_bodies=16m', '--set', 'store_streamed_bodies=false',
            '--set', f'uma_stage={stage}', '--set', f'uma_output={data_dir / "races"}',
            '--set', f'uma_status_udp={status_port}',
            '--set', f'uma_stop_file={data_dir / "cache" / "collector.stop"}', '--set', f'uma_settings={data_dir / "settings.json"}']
    # The observer marks every probe ClientHello ignore_connection=True. Avoid
    # ignore_hosts here: it bypasses the hook that recognizes the game API SNI.
    run_collector(data_dir, args)


def health(port=PORT):
    from urllib.request import ProxyHandler, build_opener
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(f'http://127.0.0.1:{port}/api/health', timeout=1) as response:
            data = json.load(response)
            return data if data.get('app') == 'UmaTrace' else None
    except Exception:
        return None


def game_arguments(values):
    if values[:1] == ['--']:
        values = values[1:]
    for index, value in enumerate(values):
        if isinstance(value, str) and value.lower().endswith('.exe') and Path(value).is_file():
            return values[index:]
    return values


def capture_ready(status):
    proxy = status.get('proxy') if isinstance(status, dict) else None
    return isinstance(proxy, dict) and proxy.get('running') and proxy.get('state') == 'running'


def validate_launcher_service(status, data_dir):
    runtime = Path(str(status.get('runtimeExecutable') or ''))
    if getattr(sys, 'frozen', False):
        # The native host has already selected its embedded service. Accept only
        # that exact frozen executable/build and installation, never a neighbor.
        expected = Path(sys.executable).resolve()
        if (runtime.resolve() != expected
                or Path(str(status.get('dataDirectory') or '')).resolve() != Path(data_dir).resolve()
                or status.get('runtimeBuildSha256') != hashlib.sha256(expected.read_bytes()).hexdigest()):
            raise ValueError('Another Umalytics runtime is holding the capture port. Exit it from the tray, then launch again.')
    elif runtime.name.lower() not in ('python.exe', 'pythonw.exe'):
        raise ValueError('The installed app is holding the capture port. Exit Umalytics from the tray, then launch the game again.')


def launch_game(arguments, port=PORT, data_dir=None):
    arguments = game_arguments(arguments)
    if not arguments or not Path(arguments[0]).is_file():
        raise ValueError('The game executable must follow --launch-game --.')
    data_dir = Path(data_dir or default_data_directory()).resolve()
    status = health(port)
    if not capture_ready(status):
        flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | NO_WINDOW
        command = [sys.executable]
        if not getattr(sys, 'frozen', False):
            command.append(str(Path(__file__).resolve()))
        command += ['--serve', '--port', str(port), '--data-dir', str(data_dir)]
        subprocess.Popen(command,
            cwd=str(Path(__file__).resolve().parents[1]), creationflags=flags,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        for _ in range(40):
            status = health(port)
            if capture_ready(status):
                break
            time.sleep(0.25)
        else:
            raise ValueError('Capture did not start. Exit the installed app from the tray and try this launch again.')
    validate_launcher_service(status, data_dir)
    env = {k: v for k, v in os.environ.items() if k.lower() not in ('http_proxy', 'https_proxy', 'all_proxy', 'no_proxy', 'sslkeylogfile')}
    proxy_port = status['proxy'].get('port', PROXY_PORT)
    for name in ('http_proxy', 'https_proxy', 'all_proxy'):
        env[name] = f'http://127.0.0.1:{proxy_port}'
    env['no_proxy'] = 'localhost,127.0.0.1,::1'
    from urllib.request import ProxyHandler, Request, build_opener
    opener = build_opener(ProxyHandler({}))
    origin = f'http://127.0.0.1:{port}'
    headers = {'Origin': origin, 'Content-Type': 'application/json', 'X-UmaTrace-CSRF': status['csrfToken']}
    def mark(active):
        request = Request(origin + '/api/game/launch-state', data=json.dumps({'pid': os.getpid(), 'active': active}).encode(), headers=headers)
        with opener.open(request, timeout=3):
            pass
    try:
        mark(True)
    except Exception as error:
        raise ValueError('Capture rejected this launcher. Exit Umalytics from the tray and launch again.') from error
    try:
        # Suppress a console for console-subsystem launch helpers. Windows
        # ignores CREATE_NO_WINDOW for GUI programs, so the game stays visible.
        game = subprocess.Popen(arguments, cwd=str(Path(arguments[0]).resolve().parent), env=env, creationflags=NO_WINDOW)
        return game.wait()
    finally:
        try:
            mark(False)
        except OSError:
            pass


def diagnostic_version():
    try:
        root = RESOURCE_ROOT if getattr(sys, 'frozen', False) else RESOURCE_ROOT / 'desktop'
        return str(json.loads((root / 'build-info.json').read_text(encoding='utf-8'))['version'])
    except (OSError, ValueError, KeyError):
        return 'unknown'


def main():
    # PyInstaller windowed processes provide None for standard streams.
    for name in ('stdout', 'stderr', 'stdin'):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, 'r' if name == 'stdin' else 'w'))
    parser = argparse.ArgumentParser()
    parser.add_argument('--collector', action='store_true')
    parser.add_argument('--stage', choices=('probe', 'inspect'), default='probe')
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--no-proxy', action='store_true')
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--proxy-port', type=int, default=PROXY_PORT)
    parser.add_argument('--status-port', type=int, default=0)
    parser.add_argument('--data-dir', type=Path, default=default_data_directory())
    parser.add_argument('--desktop-exe', type=Path)
    parser.add_argument('--launch-game', action='store_true')
    parser.add_argument('--diagnose-capture', type=Path, help='Offline diagnostic only; does not authorize app analysis.')
    parser.add_argument('--diagnose-output', type=Path)
    parser.add_argument('--diagnose-engine')
    parser.add_argument('game', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.diagnose_capture:
        if not args.diagnose_output:
            parser.error('--diagnose-output is required for an offline diagnostic.')
        from simulation_diagnostic import diagnose_installed_capture
        return diagnose_installed_capture(RESOURCE_ROOT, args.diagnose_capture, args.diagnose_output, args.diagnose_engine)
    log = diagnostics.initialize(args.data_dir, 'collector' if args.collector else 'launcher' if args.launch_game else 'service', diagnostic_version())
    if args.collector:
        collector(args.data_dir, args.stage, args.proxy_port, args.status_port)
        log.event('collector_returned')
        return 0
    if args.launch_game:
        try:
            code = launch_game(args.game, args.port, args.data_dir)
            log.event('game_session_ended', code=code)
            return code
        except ValueError as error:
            log.exception('game_launch_failed', error)
            if os.name == 'nt':
                ctypes.windll.user32.MessageBoxW(None, str(error), 'UmaTrace', 0x40)
            return 1
    # Binding is the single-instance lock. A second entry never changes state.
    try:
        server = LocalServer(('127.0.0.1', args.port), BaseHTTPRequestHandler)
    except OSError as error:
        code = 0 if health(args.port) else 2
        log.event('existing_service' if code == 0 else 'service_bind_failed', code=code, exception=error if code else None)
        return code
    service = Service(args.data_dir.resolve(), args.no_proxy, args.desktop_exe, args.proxy_port)
    server.RequestHandlerClass = make_handler(service)
    server.daemon_threads = True
    service.server = server
    service.updater.start()
    service.catalog.start()
    worker = threading.Thread(target=service.supervise, daemon=True)
    worker.start()
    log.event('service_listening')
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        log.event('service_stopping')
        service.storage_optimizer.close()
        service.updater.close()
        service.catalog.close()
        service.advisor.close()
        service.sandbox.close()
        service.closed.set()
        service.library_watcher.join(timeout=1)
        service.analysis_service.close()
        service.simulation.close()
        worker.join()  # stop_proxy bounds failures but lets fresh drains finish.
        service.status_socket.close()
        server.server_close()
        log.event('service_stopped')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
