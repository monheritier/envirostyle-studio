"""Optional timing log: where does the plugin spend its time?

Off by default. Turn it on from QGIS' Python console:
    QSettings('EnviroStyle', 'Studio').setValue('timing_log', True)
Lines appear in the "EnviroStyle timing" tab of the QGIS log panel (View > Panels > Log Messages).
"""
from __future__ import annotations

import time
from contextlib import contextmanager

from qgis.PyQt.QtCore import QSettings


def enabled():
    return str(QSettings('EnviroStyle', 'Studio').value('timing_log', False)).lower() in ('true', '1')


@contextmanager
def timed(label):
    if not enabled():
        yield
        return
    start = time.perf_counter()
    try:
        yield
    finally:
        from qgis.core import Qgis, QgsMessageLog
        QgsMessageLog.logMessage(f'{label}: {(time.perf_counter() - start) * 1000:.0f} ms', 'EnviroStyle timing',
                                 Qgis.MessageLevel.Info)
