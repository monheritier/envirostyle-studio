"""HTTP through QGIS' own network stack (proxy, SSL and auth settings apply).

Used for the optional local Ollama calls instead of urllib, as recommended
by the QGIS plugin repository guidelines.
"""
from __future__ import annotations

import json

from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.core import QgsBlockingNetworkRequest
from .i18n import tr

MAX_BYTES = 64_000


def post_json(url, payload, timeout=8):
    """POST a JSON payload and return the decoded JSON answer."""
    request = QNetworkRequest(QUrl(url))
    request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, 'application/json')
    request.setTransferTimeout(int(max(1, min(15, float(timeout))) * 1000))
    blocking = QgsBlockingNetworkRequest()
    error = blocking.post(request, json.dumps(payload).encode('utf-8'))
    if error != QgsBlockingNetworkRequest.ErrorCode.NoError:
        raise RuntimeError(blocking.errorMessage() or tr('Richiesta non riuscita.'))
    reply = blocking.reply()
    status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
    if status is not None and int(status) != 200:
        raise RuntimeError(f'HTTP {status}')
    body = bytes(reply.content())[:MAX_BYTES]
    if not body.strip():
        raise RuntimeError(tr('nessuna risposta dal servizio locale (Ollama è avviato su 127.0.0.1:11434?)'))
    try:
        return json.loads(body.decode('utf-8'))
    except ValueError:
        raise RuntimeError(tr('risposta non valida dal servizio locale')) from None
