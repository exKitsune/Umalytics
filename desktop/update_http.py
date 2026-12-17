"""Short-lived HTTPS connections scoped to one signed update."""
from __future__ import annotations

from http.client import HTTPSConnection
import ssl
import threading
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit


class AssetConnections:
    """One connection per worker. The validated redirect lives only in memory."""
    def __init__(self, asset, validate, timeout):
        self.asset = asset
        self.validate = validate
        self.timeout = timeout
        self.context = ssl.create_default_context()
        self.destination = None
        self.lock = threading.RLock()
        self.local = threading.local()
        self.connections = set()
        self.opened = self.reused = 0

    def discard(self):
        connection = getattr(self.local, 'connection', None)
        if connection:
            connection.close()
            with self.lock:
                self.connections.discard(connection)
            self.local.connection = None

    def close(self):
        # Called only after all workers have stopped.
        for connection in self.connections:
            connection.close()
        self.connections.clear()
        self.destination = None
        self.local = threading.local()

    def _request(self, url, headers, watch=False):
        parsed = urlsplit(self.validate(url))
        timeout = min(2.5, self.timeout) if watch else self.timeout
        connection = getattr(self.local, 'connection', None)
        if connection is None or connection.host != parsed.hostname or not connection.sock:
            self.discard()
            connection = HTTPSConnection(parsed.hostname, timeout=timeout, context=self.context)
            self.local.connection = connection
            with self.lock:
                self.connections.add(connection)
                self.opened += 1
        else:
            with self.lock:
                self.reused += 1
            connection.sock.settimeout(timeout)
        path = parsed.path + ('?' + parsed.query if parsed.query else '')
        connection.request('GET', path, headers=headers)
        response = connection.getresponse()
        response.url = url
        return response

    def _initial(self, headers):
        # Resolve the first release redirect once. Workers open independent
        # connections to the approved destination after the lock is released.
        with self.lock:
            if self.destination:
                return self.destination, None
            response = self._request(self.asset, headers)
            if response.status in (301, 302, 303, 307, 308):
                with response:
                    self.discard()
                    self.destination = self.redirect(self.asset, response)
                return self.destination, None
            if response.status in (200, 206):
                self.destination = self.asset
            return self.asset, response

    def redirect(self, url, response):
        location = response.headers.get('Location')
        if not location:
            raise ValueError('Invalid release redirect.')
        return self.validate(urljoin(url, location))

    def open(self, headers, watch=False):
        # Never propagate headers from the redirect, or expose temporary
        # signed URLs in an exception. Re-resolve an expired URL at most once.
        url, initial = self._initial(headers)
        cached = url
        for step in range(4 if url == self.asset else 3):
            response = initial if not step and initial is not None else self._request(url, headers, watch)
            if response.status in (200, 206):
                with self.lock:
                    self.destination = url
                return response
            with response:
                self.discard()
                if response.status in (301, 302, 303, 307, 308):
                    url = self.redirect(url, response)
                elif response.status in (401, 403) and url == cached and url != self.asset:
                    with self.lock:
                        if self.destination == cached:
                            self.destination = None
                    url, cached = self.asset, None
                else:
                    raise HTTPError(self.asset, response.status, 'Release request failed.', {}, None)
        raise ValueError('Too many release redirects.')
