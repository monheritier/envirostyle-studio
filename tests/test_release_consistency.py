"""Guard against an incompatible metadata/library version in GitHub release ZIPs."""
import ast
import configparser
from pathlib import Path


def test_plugin_metadata_and_library_versions_match():
    plugin = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
    cfg = configparser.ConfigParser(interpolation=None)
    assert cfg.read(plugin / 'metadata.txt', encoding='utf-8')
    version = cfg['general']['version']
    tree = ast.parse((plugin / 'envirostyle' / '__init__.py').read_text(encoding='utf-8'))
    values = [node.value.value for node in tree.body
              if isinstance(node, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == '__version__'
                      for t in node.targets)
              and isinstance(node.value, ast.Constant)]
    assert values == [version], f'Library {values} != metadata {version}'


def test_release_is_non_experimental_and_named_103():
    plugin = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
    cfg = configparser.ConfigParser(interpolation=None)
    assert cfg.read(plugin / 'metadata.txt', encoding='utf-8')
    assert cfg['general']['version'] == '1.0.3'
    assert cfg.getboolean('general', 'experimental') is False
