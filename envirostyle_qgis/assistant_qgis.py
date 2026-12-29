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


_CACHE = {'key': None, 'assistant': None, 'status': (None, None)}


def _stamp(path):
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def installed():
    return base_path().is_file()


def status():
    """'missing', 'invalid' (damaged or replaced file: offer Repair) or 'ok'. Checked once per file change."""
    stamp = _stamp(base_path())
    if stamp is None:
        return 'missing'
    if _CACHE['status'][0] == stamp:
        return _CACHE['status'][1]
    try:
        verify(base_path().read_bytes())
        result = 'ok'
    except (OSError, ValueError):
        result = 'invalid'
    _CACHE['status'] = (stamp, result)
    return result


def _clear_cache():
    _CACHE.update(key=None, assistant=None, status=(None, None))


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


def start_download(on_progress, on_done):
    """Explicit user action only, in the background: the window stays responsive.

    Uses QGIS' network stack (proxy and SSL settings apply). on_progress(received, total);
    on_done(error or ''). Returns the reply: reply.abort() cancels."""
    from qgis.PyQt.QtCore import QUrl
    from qgis.PyQt.QtNetwork import QNetworkReply, QNetworkRequest
    from qgis.core import QgsNetworkAccessManager
    from .envirostyle.assistant.manifest import SIZE, URL
    request = QNetworkRequest(QUrl(URL))
    request.setTransferTimeout(60_000)
    try:
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
    except AttributeError:
        pass
    reply = QgsNetworkAccessManager.instance().get(request)

    def progress(received, total):
        if received > SIZE * 2:
            reply.abort()        # far bigger than the expected model: not ours
        on_progress(received, total if total > 0 else SIZE)

    def finished():
        try:
            if reply.error() == QNetworkReply.NetworkError.OperationCanceledError:
                on_done('cancelled')
            elif reply.error() != QNetworkReply.NetworkError.NoError:
                on_done(reply.errorString() or 'Download non riuscito.')
            else:
                blob = bytes(reply.readAll())
                if len(blob) > SIZE * 2:
                    raise ValueError('File troppo grande: non installato.')
                install_bytes(blob)
                on_done('')
        except (OSError, ValueError) as exc:
            on_done(str(exc))
        finally:
            reply.deleteLater()

    reply.downloadProgress.connect(progress)
    reply.finished.connect(finished)
    return reply


def install_bytes(blob):
    """Verify and store a model file (also for an offline copy chosen by the user)."""
    verify(blob)
    from .envirostyle.assistant import Assistant
    Assistant(json.loads(blob.decode('utf-8')))     # must load before it is kept
    _atomic_write(base_path(), blob)
    _clear_cache()


def load():
    """The Assistant, or None when it is not installed, damaged or turned off.

    Parsed once and kept while neither file changes: an analysis does not re-read 1-2 MB."""
    if not enabled():
        return None
    key = (_stamp(base_path()), _stamp(local_path()))
    if key[0] is not None and _CACHE['key'] == key and _CACHE['assistant'] is not None:
        return _CACHE['assistant']
    assistant = _load_fresh()
    _CACHE.update(key=key if assistant is not None else None, assistant=assistant)
    return assistant


def _load_fresh():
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


def requests():
    """The model that reads written requests, with what the user said their phrases mean when the Assistant is on."""
    from .envirostyle.assistant.ask import load as ask_model
    model, assistant = ask_model(), load()
    model.taught = assistant.taught.get('intent') if assistant is not None else None
    return model


def symbol_for(layer, kind):
    """recommend_symbol(), and what the Assistant says when the word lists do not recognise the name of the layer."""
    from .symbol_studio_core import BUILTIN, recommend_symbol
    said = recommend_symbol(kind, layer.name(), [f.name() for f in layer.fields()])
    if said['confidence'] == 'context':
        return said
    assistant = load()
    if assistant is None:
        return said
    from .makeover_adapter import describe_layer
    sign, sure = assistant.predict_symbol({**describe_layer(layer), 'geometry': kind})
    if sign is None or not any(s['id'] == sign and s['kind'] == kind for s in BUILTIN):
        return said
    return {'id': sign, 'confidence': 'assistant', 'reason': f'{sure:.0%}', 'matched': None}


def teach(rows):
    """Keep what the user said; False when the Assistant is off (nothing is kept then)."""
    assistant = load()
    if assistant is None or not rows:
        return False
    assistant.teach(rows)
    try:
        save_local(assistant)
    except OSError:
        return False
    return True


def save_local(assistant):
    _atomic_write(local_path(), json.dumps(assistant.local_dict(), separators=(',', ':')).encode('utf-8'))
    if _CACHE['assistant'] is assistant:     # same object in memory: no need to read it back
        _CACHE['key'] = (_stamp(base_path()), _stamp(local_path()))


def forget():
    """Delete what was learned on this computer; the base model stays."""
    local_path().unlink(missing_ok=True)
    _clear_cache()


def uninstall():
    forget()
    base_path().unlink(missing_ok=True)
    _clear_cache()
