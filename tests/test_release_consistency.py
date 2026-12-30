"""Guard against an incompatible metadata/library version in GitHub release ZIPs."""
import ast
import configparser
import re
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


def test_release_is_non_experimental():
    plugin = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
    cfg = configparser.ConfigParser(interpolation=None)
    assert cfg.read(plugin / 'metadata.txt', encoding='utf-8')
    assert cfg.getboolean('general', 'experimental') is False


def test_the_python_library_ships_every_data_file():
    """PyPI refuses a second upload of the same version: a file left out of 1.1.0 would stay out."""
    root = Path(__file__).resolve().parents[1]
    core = root / 'envirostyle_qgis' / 'envirostyle'
    declared = (root / 'packages' / 'envirostyle-py' / 'pyproject.toml').read_text(encoding='utf-8')
    listed = dict(re.findall(r'^"?(envirostyle[\w.]*)"? = \[(.+)\]$', declared, re.M))
    for path in core.rglob('*'):
        if path.is_dir() or path.suffix in ('.py', '.pyc'):
            continue
        package, found = path.parent, False
        while core in (package, *package.parents):
            name = '.'.join(('envirostyle', *package.relative_to(core).parts))
            patterns = re.findall(r'"([^"]+)"', listed.get(name, ''))
            found = found or any(path in package.glob(pattern) for pattern in patterns)
            package = package.parent
        assert found, f'{path.relative_to(core)} is missing from package-data'
