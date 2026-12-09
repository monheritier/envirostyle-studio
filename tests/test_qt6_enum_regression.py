"""Regression guard for QGIS plugin repository Qt6 enum warnings."""
from pathlib import Path
import ast
import re

ROOT = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
GEOMETRY_FILES = ('studio.py', 'qgis_adapter.py', 'makeover_adapter.py')


def test_scoped_geometry_enums_used_everywhere():
    for file in GEOMETRY_FILES:
        text = (ROOT / file).read_text(encoding='utf-8')
        assert re.search(r'QgsWkbTypes\.(?:PointGeometry|LineGeometry|PolygonGeometry)\b', text) is None, file
        assert 'Qgis.GeometryType.' in text
        ast.parse(text)


def test_modern_raster_enum_with_old_qgis_fallback():
    text = (ROOT / 'raster_adapter.py').read_text(encoding='utf-8')
    assert 'QgsColorRampShader.Interpolated' not in text
    assert 'Qgis.ShaderInterpolationMethod.Linear' in text
    assert 'QgsColorRampShader.Type.Interpolated' in text
    assert "hasattr(Qgis, 'ShaderInterpolationMethod')" in text
    ast.parse(text)


def test_release_version_consistency():
    import configparser
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(ROOT / 'metadata.txt', encoding='utf-8')
    version = parser['general']['version']
    assert version == '1.0.3'
    assert (f"__version__ = '{version}'" in
            (ROOT / 'envirostyle' / '__init__.py').read_text(encoding='utf-8'))
