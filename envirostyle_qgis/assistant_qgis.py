"""EnviroStyle Assistant inside QGIS: download on request, verify, load, learn locally.

* Nothing is downloaded without the user's explicit "Download" click.
* The file is accepted only if its SHA-256 matches the one shipped with the
  plugin (envirostyle/assistant/manifest.py): a tampered file is refused.
* What the Assistant learns stays in ~/.envirostyle/assistant/local.json:
  no upload, ever; "Forget" deletes it.
* Off is always possible: the Smart mode works fully without the Assistant.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

from qgis.PyQt.QtCore import QSettings

ENABLED_KEY = 'assistant/enabled'


def folder():
    return Path(os.environ.get('ENVIROSTYLE_ASSISTANT_DIR', str(Path.home() / '.envirostyle' / 'assistant')))


def base_path():
    from .envirostyle.assistant.manifest import VERSION
    return folder() / f'envirostyle-assistant-{VERSION}.json'


def local_path():
    return folder() / 'local.json'


def installed():
    return base_path().is_file()


def enabled():
    return installed() and str(QSettings('EnviroStyle', 'Studio').value(ENABLED_KEY, True)).lower() in ('true', '1')


def set_enabled(on):
    QSettings('EnviroStyle', 'Studio').setValue(ENABLED_KEY, bool(on))


def _atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def verify(blob):
    from .envirostyle.assistant.manifest import SHA256
    if hashlib.sha256(blob).hexdigest() != SHA256:
        raise ValueError('Il file scaricato non corrisponde al modello atteso (checksum diverso): non installato.')
    return blob


def download():
    """Explicit user action only. Uses QGIS' network stack (proxy and SSL settings apply)."""
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkRequest
    from qgis.core import QgsBlockingNetworkRequest
    from .envirostyle.assistant.manifest import SIZE, URL
    request = QNetworkRequest(QUrl(URL))
    request.setTransferTimeout(60_000)
    blocking = QgsBlockingNetworkRequest()
    if blocking.get(request, forceRefresh=True) != QgsBlockingNetworkRequest.ErrorCode.NoError:
        raise RuntimeError(blocking.errorMessage() or 'Download non riuscito.')
    blob = bytes(blocking.reply().content())
    if len(blob) > SIZE * 2:
        raise ValueError('File troppo grande: non installato.')
    install_bytes(blob)
    return base_path()


def install_bytes(blob):
    """Verify and store a model file (also for an offline copy chosen by the user)."""
    verify(blob)
    from .envirostyle.assistant import Assistant
    Assistant(json.loads(blob.decode('utf-8')))     # must load before it is kept
    _atomic_write(base_path(), blob)


def load():
    """The Assistant, or None when it is not installed or turned off."""
    if not enabled():
        return None
    from .envirostyle.assistant import Assistant
    try:
        blob = base_path().read_bytes()
        base = json.loads(verify(blob).decode('utf-8'))
    except (OSError, ValueError):
        return None   # a damaged or replaced file is simply not used
    local = None
    try:
        local = json.loads(local_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        local = None  # first use, or a damaged file: start learning again
    try:
        return Assistant(base, local)
    except ValueError:
        return Assistant(base, None)


def save_local(assistant):
    _atomic_write(local_path(), json.dumps(assistant.local_dict(), separators=(',', ':')).encode('utf-8'))


def forget():
    """Delete what was learned on this computer; the base model stays."""
    local_path().unlink(missing_ok=True)


def uninstall():
    forget()
    base_path().unlink(missing_ok=True)
