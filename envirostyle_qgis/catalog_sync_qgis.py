"""Asynchronous, opt-in HTTPS catalog downloader for QGIS.

QgsNetworkAccessManager honors QGIS proxy settings. No images, project
layers, private palettes or other personal data are uploaded.
"""
from __future__ import annotations

from qgis.PyQt.QtCore import QTimer, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest, QNetworkReply
from qgis.core import QgsNetworkAccessManager

from .envirostyle.cloud_catalog import (
    MAX_CATALOG_BYTES, MAX_MANIFEST_BYTES,
    catalog_payload_url, install_official_catalog, validate_manifest,
    validated_https_url,
)


class CatalogSyncController:
    def __init__(self, parent, finished):
        self.parent = parent
        self.finished = finished  # callable(success: bool, message: str)
        self.network = QgsNetworkAccessManager.instance()
        self.reply = None
        self.manifest_data = None
        self.manifest_url = None
        self.phase = None
        self.busy = False
        self.timer = QTimer(parent)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._timeout)

    def start(self, manifest_url):
        if self.busy:
            return False
        try:
            self.manifest_url = validated_https_url(manifest_url)
        except ValueError as exc:
            self.finished(False, str(exc))
            return False
        self.busy = True
        self.manifest_data = None
        self._get(self.manifest_url, 'manifest')
        return True

    def _get(self, url, phase):
        self.phase = phase
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b'Accept', b'application/json')
        request.setRawHeader(b'User-Agent', b'EnviroStyle-Catalog/1.0 (QGIS)')
        attrs = getattr(QNetworkRequest, 'Attribute', QNetworkRequest)
        policies = getattr(QNetworkRequest, 'RedirectPolicy', QNetworkRequest)
        attr = getattr(attrs, 'RedirectPolicyAttribute', None)
        manual = getattr(policies, 'ManualRedirectPolicy', None)
        if attr is not None and manual is not None:
            request.setAttribute(attr, manual)
        else:
            follow = getattr(attrs, 'FollowRedirectsAttribute', None)
            if follow is not None:
                request.setAttribute(follow, False)
        self.reply = self.network.get(request)
        current = self.reply
        self.timer.start(15_000)
        current.readyRead.connect(lambda: self._check_limit(current, phase))
        current.finished.connect(lambda: self._completed(current, phase))

    def _check_limit(self, reply, phase):
        if not self.busy or self.reply is not reply:
            return
        cap = MAX_MANIFEST_BYTES if phase == 'manifest' else MAX_CATALOG_BYTES
        if reply.bytesAvailable() > cap:
            reply.abort()

    def _completed(self, reply, phase):
        if self.reply is not reply:
            return
        self.timer.stop()
        self.reply = None
        try:
            error_enum = getattr(QNetworkReply, 'NetworkError', QNetworkReply)
            no_error = getattr(error_enum, 'NoError', 0)
            if reply.error() != no_error:
                raise ValueError('Unable to download catalog (network/proxy/timeout).')
            attrs = getattr(QNetworkRequest, 'Attribute', QNetworkRequest)
            key = getattr(attrs, 'HttpStatusCodeAttribute', None)
            status = reply.attribute(key) if key is not None else None
            if status is not None and int(status) != 200:
                raise ValueError('Catalog server returned HTTP ' + str(status))
            raw = bytes(reply.readAll())
            if phase == 'manifest':
                manifest = validate_manifest(raw)
                self.manifest_data = raw
                next_url = catalog_payload_url(self.manifest_url, manifest)
                self._get(next_url, 'payload')
                return
            if len(raw) > MAX_CATALOG_BYTES:
                raise ValueError('Catalog size limit exceeded.')
            result = install_official_catalog(self.manifest_data, raw)
            self._finish(True, 'Catalog version {version}: {count} curated palettes. Local cache updated.'.format(**result))
        except (ValueError, KeyError, TypeError, OSError, UnicodeError) as exc:
            self._finish(False, str(exc))
        finally:
            reply.deleteLater()

    def _timeout(self):
        if self.reply is not None:
            self.reply.abort()
        else:
            self._finish(False, 'Catalog connection timed out.')

    def _finish(self, success, message):
        if not self.busy:
            return
        self.busy = False
        self.timer.stop()
        self.finished(success, message)

    def cancel(self):
        self.busy = False
        self.timer.stop()
        if self.reply is not None:
            reply, self.reply = self.reply, None
            reply.abort()
            reply.deleteLater()
