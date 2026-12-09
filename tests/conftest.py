import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / 'envirostyle_qgis'
sys.path.insert(0, str(REPO))      # import the plugin as package envirostyle_qgis
sys.path.insert(0, str(PLUGIN))    # pure library as top-level envirostyle
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')


import faulthandler   # noqa: E402
import pytest         # noqa: E402


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    # Keep crash tracebacks on until the interpreter exits (teardown crashes).
    faulthandler.enable(file=sys.__stderr__, all_threads=True)
