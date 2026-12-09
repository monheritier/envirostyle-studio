"""Locate and prepare the bundled synthetic demo project (no QGIS imports).

The demo is copied to a fresh temporary folder before opening, so the
plugin directory is never written to (it may be read-only, and a user
"Save" must not alter the packaged sample).
"""
import shutil
import tempfile
from pathlib import Path

PROJECT_NAME = 'envirostyle_demo.qgs'
DATA_NAME = 'envirostyle_demo.gpkg'


def find_sample_dir(plugin_dir):
    """Return the folder holding the demo project, or None.

    Packaged plugin: <plugin>/sample_data. Source checkout: <repo>/sample_data.
    """
    plugin_dir = Path(plugin_dir)
    for candidate in (plugin_dir / 'sample_data', plugin_dir.parent / 'sample_data'):
        if (candidate / PROJECT_NAME).is_file() and (candidate / DATA_NAME).is_file():
            return candidate
    return None


def copy_sample(sample_dir, target_root=None):
    """Copy the demo project and data to a new writable folder; return the .qgs path."""
    target = Path(tempfile.mkdtemp(prefix='envirostyle_demo_', dir=target_root))
    for name in (PROJECT_NAME, DATA_NAME):
        shutil.copy2(Path(sample_dir) / name, target / name)
    return target / PROJECT_NAME
