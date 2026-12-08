"""Versioned official palette catalog cache; stdlib-only, no network side effects.

The QGIS adapter downloads bytes using QgsNetworkAccessManager and hands them
here. The standalone library can update its local cache from verified bytes.
Personal palettes remain in a separate store and are never uploaded.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import json
import os
import re
import tempfile

MANIFEST_FORMAT = 'envirostyle-catalog/v1'
CACHE_FORMAT = 'envirostyle-cache/v1'
VERSION = re.compile(r'^\d+\.\d+\.\d+$')
CHECKSUM = re.compile(r'^[0-9a-f]{64}$')
SAFE_FILENAME = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._-]{0,80}\.json$')
MAX_MANIFEST_BYTES = 16_384
MAX_CATALOG_BYTES = 2_000_000
MAX_PALETTES = 1000


def official_cache_path():
    return Path(os.environ.get('ENVIROSTYLE_OFFICIAL_CACHE',
        str(Path.home() / '.envirostyle' / 'official_catalog.json')))


def validated_https_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('The catalog URL is too long or invalid.')
    parts = urlsplit(url.strip())
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('The official catalog URL must be HTTPS without credentials.')
    if parts.fragment or parts.query or not parts.path.endswith('.json'):
        raise ValueError('Use a direct HTTPS URL to manifest.json (no query or fragment).')
    # Cloud fetches contain only public catalogue data. Never make local file requests.
    return url.strip()


def _version(v):
    if not isinstance(v, str) or not VERSION.fullmatch(v):
        raise ValueError('Catalog version must use MAJOR.MINOR.PATCH.')
    return tuple(int(n) for n in v.split('.'))


def validate_manifest(raw: bytes) -> dict:
    if not isinstance(raw, bytes) or len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError('Invalid or oversized manifest.')
    manifest = json.loads(raw.decode('utf-8'))
    if not isinstance(manifest, dict) or manifest.get('format') != MANIFEST_FORMAT:
        raise ValueError('Unknown catalog manifest format.')
    _version(manifest.get('catalog_version'))
    if not isinstance(manifest.get('file'), str) or not SAFE_FILENAME.fullmatch(manifest['file']):
        raise ValueError('Invalid catalog filename.')
    if not isinstance(manifest.get('sha256'), str) or not CHECKSUM.fullmatch(manifest['sha256']):
        raise ValueError('Missing SHA-256 content hash.')
    if not type(manifest.get('count')) is int or not 0 <= manifest['count'] <= MAX_PALETTES:
        raise ValueError('Invalid palette count.')
    if not type(manifest.get('bytes')) is int or not 2 <= manifest['bytes'] <= MAX_CATALOG_BYTES:
        raise ValueError('Invalid catalog size.')
    return manifest


def catalog_payload_url(manifest_url: str, manifest: dict) -> str:
    validated_https_url(manifest_url)
    payload = urljoin(manifest_url, manifest['file'])
    src, dest = urlsplit(manifest_url), urlsplit(payload)
    if (dest.scheme, dest.netloc) != (src.scheme, src.netloc):
        raise ValueError('Catalog payload must be hosted at the same HTTPS origin.')
    return validated_https_url(payload)


def validate_catalog_data(data: dict) -> dict:
    from .vocabulary import _validate_entry, ID
    if not isinstance(data, dict):
        raise ValueError('Catalog root must be a JSON object.')
    entries = data.get('palettes')
    groups = data.get('collections')
    if not isinstance(entries, list) or not isinstance(groups, dict):
        raise ValueError('Catalog requires palettes[] and collections{}.')
    if len(entries) > MAX_PALETTES or len(groups) > 300:
        raise ValueError('Too many palettes or collections.')
    ids = set()
    for palette in entries:
        _validate_entry(palette)
        for field in ('name', 'short', 'use', 'avoid'):
            value = palette.get(field, '')
            if not isinstance(value, str) or len(value) > 1600 or '<' in value or '>' in value:
                raise ValueError('Unsafe or oversized palette display text.')
        if palette['id'] in ids:
            raise ValueError('Duplicate palette ID: ' + palette['id'])
        ids.add(palette['id'])
    for key, group in groups.items():
        if not ID.fullmatch(str(key)) or not isinstance(group, dict):
            raise ValueError('Invalid collection ID.')
        if not isinstance(group.get('name'), str) or not group['name'].strip() or len(group['name']) > 140:
            raise ValueError('Collection name required.')
        if '<' in group['name'] or '>' in group['name']:
            raise ValueError('Unsafe collection name.')
        group_ids = group.get('ids')
        if not isinstance(group_ids, list) or len(group_ids) > MAX_PALETTES:
            raise ValueError('Invalid collection references.')
        if any(not isinstance(i, str) or i not in ids for i in group_ids):
            raise ValueError('Collection references an unknown palette.')
    for palette in entries:
        if palette['group'] not in groups:
            raise ValueError('Palette group not declared: ' + palette['group'])
    return data


def verify_download(manifest_bytes: bytes, payload_bytes: bytes, current_version: str | None = None):
    manifest = validate_manifest(manifest_bytes)
    if not isinstance(payload_bytes, bytes) or len(payload_bytes) > MAX_CATALOG_BYTES:
        raise ValueError('Catalog is too large.')
    if len(payload_bytes) != manifest['bytes'] or sha256(payload_bytes).hexdigest() != manifest['sha256']:
        raise ValueError('Catalog checksum or content length mismatch.')
    if current_version and _version(manifest['catalog_version']) < _version(current_version):
        raise ValueError('A catalog downgrade was rejected.')
    catalog = validate_catalog_data(json.loads(payload_bytes.decode('utf-8')))
    if manifest['count'] != len(catalog['palettes']):
        raise ValueError('Manifest palette count does not match content.')
    return manifest, catalog


def _atomic_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     delete=False, suffix='.tmp') as tmp:
        json.dump(obj, tmp, ensure_ascii=False, sort_keys=True, indent=2)
        temp_name = tmp.name
    try:
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def get_official_state() -> dict:
    """Use a validated cache; bad cache never prevents the bundled app launching."""
    path = official_cache_path()
    if not path.exists():
        return {'version': None, 'count': 0, 'path': str(path), 'valid': False}
    try:
        if path.stat().st_size > 2 * MAX_CATALOG_BYTES:
            raise ValueError('Oversized cache.')
        blob = json.loads(path.read_text(encoding='utf-8'))
        if blob.get('format') != CACHE_FORMAT:
            raise ValueError('Unknown cache format.')
        version = blob['catalog_version']
        _version(version)
        catalog = validate_catalog_data(blob['catalog'])
        checksum = sha256(json.dumps(catalog, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()
        if checksum != blob.get('sha256'):
            raise ValueError('Cache checksum mismatch.')
        return {'version': version, 'count': len(catalog['palettes']),
                'path': str(path), 'valid': True, 'catalog': catalog}
    except (ValueError, KeyError, TypeError, UnicodeError, OSError):
        return {'version': None, 'count': 0, 'path': str(path), 'valid': False,
                'warning': 'Local cache invalid. Bundled catalog is still available.'}


def install_official_catalog(manifest_bytes: bytes, payload_bytes: bytes) -> dict:
    current = get_official_state()
    manifest, catalog = verify_download(manifest_bytes, payload_bytes,
                                        current.get('version'))
    normalized = json.dumps(catalog, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':')).encode('utf-8')
    if current.get('valid') and current.get('version') == manifest['catalog_version']:
        if current['catalog'] != catalog:
            raise ValueError('Catalog content changed without a version bump.')
        return {'version': manifest['catalog_version'], 'count': len(catalog['palettes']),
                'path': str(official_cache_path()), 'changed': False}
    _atomic_json(official_cache_path(), {
        'format': CACHE_FORMAT,
        'catalog_version': manifest['catalog_version'],
        'sha256': sha256(normalized).hexdigest(),
        'catalog': catalog,
    })
    from .vocabulary import vocabulary
    vocabulary.cache_clear()
    return {'version': manifest['catalog_version'], 'count': len(catalog['palettes']),
            'path': str(official_cache_path()), 'changed': current.get('version') != manifest['catalog_version']}
