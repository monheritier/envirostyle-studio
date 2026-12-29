import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / 'envirostyle_qgis'
sys.path.insert(0, str(REPO))      # import the plugin as package envirostyle_qgis
sys.path.insert(0, str(PLUGIN))    # pure library as top-level envirostyle
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
# Never read or write the personal palettes in ~/.envirostyle during the tests.
import tempfile  # noqa: E402
os.environ.setdefault('ENVIROSTYLE_USER_VOCABULARY',
                      os.path.join(tempfile.mkdtemp(prefix='envirostyle-tests-'), 'palette_packs.json'))
# Nor what the Assistant has learned on this computer.
os.environ.setdefault('ENVIROSTYLE_ASSISTANT_DIR', tempfile.mkdtemp(prefix='envirostyle-assistant-'))
# On Windows the offscreen platform finds no system fonts and falls back to a
# much wider one, so layout widths come out about doubled: give it the real fonts.
if sys.platform == 'win32' and os.path.isdir(r'C:\Windows\Fonts'):
    os.environ.setdefault('QT_QPA_FONTDIR', r'C:\Windows\Fonts')


import faulthandler   # noqa: E402
import pytest         # noqa: E402


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    # Keep crash tracebacks on until the interpreter exits (teardown crashes).
    faulthandler.enable(file=sys.__stderr__, all_threads=True)
