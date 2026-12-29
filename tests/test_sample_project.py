"""The 'Open sample map' action: demo is found and copied, never opened in place."""
import subprocess
import sys
import zipfile
from pathlib import Path

from envirostyle_qgis.sample_project import copy_sample, find_sample_dir

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / 'envirostyle_qgis'


def test_source_checkout_finds_repo_sample_data():
    assert find_sample_dir(PLUGIN) == REPO / 'sample_data'


def test_missing_sample_returns_none(tmp_path):
    (tmp_path / 'plugin').mkdir()
    assert find_sample_dir(tmp_path / 'plugin') is None


def test_copy_goes_to_new_writable_folder(tmp_path):
    first = copy_sample(REPO / 'sample_data', target_root=tmp_path)
    second = copy_sample(REPO / 'sample_data', target_root=tmp_path)
    assert first.parent != second.parent
    assert first.is_file() and (first.parent / 'envirostyle_demo.gpkg').is_file()
    # Layers reference the GeoPackage relatively, so the copy is self-contained.
    assert './envirostyle_demo.gpkg' in first.read_text(encoding='utf-8')


def test_plugin_zip_bundles_sample(tmp_path):
    out = subprocess.run([sys.executable, str(REPO / 'scripts' / 'package_plugin.py'), str(tmp_path)],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0, out.stdout + out.stderr
    zip_path = Path(out.stdout.split('  (')[0].strip())
    names = zipfile.ZipFile(zip_path).namelist()
    assert 'envirostyle_qgis/sample_data/envirostyle_demo.qgs' in names
    assert 'envirostyle_qgis/sample_data/envirostyle_demo.gpkg' in names
    assert 'envirostyle_qgis/sample_project.py' in names
