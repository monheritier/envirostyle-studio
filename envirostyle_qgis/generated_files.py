"""Files EnviroStyle writes on disk, tracked in the project.

Every GeoPackage created next to the project is recorded in the project's
custom properties, so the user can see it, keep it, or delete it explicitly.
Nothing is deleted without an explicit choice.
"""
from __future__ import annotations

import os
from pathlib import Path

from qgis.PyQt.QtCore import QCoreApplication, Qt
from qgis.PyQt.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                                 QTreeWidget, QTreeWidgetItem, QVBoxLayout)
from qgis.core import QgsProject

from .i18n import tr

SCOPE, KEY = 'EnviroStyle', 'generated_files'


def _project():
    return QgsProject.instance()


def registered():
    values, ok = _project().readListEntry(SCOPE, KEY)
    return [v for v in (values if ok else []) if v]


def register(path):
    files = registered()
    path = str(Path(path).resolve())
    if path not in files:
        files.append(path)
        _project().writeEntry(SCOPE, KEY, files)


def unregister(path):
    path = str(Path(path).resolve())
    _project().writeEntry(SCOPE, KEY, [p for p in registered() if p != path])


def file_of(layer):
    src = layer.source().split('|')[0] if layer is not None else ''
    return src if src.lower().endswith('.gpkg') else None


def layers_using(path):
    path = str(Path(path).resolve())
    out = []
    for layer in _project().mapLayers().values():
        f = file_of(layer)
        if f and str(Path(f).resolve()) == path:
            out.append(layer)
    return out


def delete_file(path):
    """Remove layers that use the file, then the GeoPackage and its sidecars.
    Returns (ok, message)."""
    for layer in layers_using(path):
        _project().removeMapLayer(layer.id())
    QCoreApplication.processEvents()   # let OGR release the file (Windows locks)
    errors = []
    for candidate in (path, path + '-wal', path + '-shm', path + '-journal'):
        if os.path.exists(candidate):
            try:
                os.remove(candidate)
            except OSError as exc:
                errors.append(f'{Path(candidate).name}: {exc.strerror or exc}')
    if errors:
        return False, tr('File in uso, non eliminato: ') + '; '.join(errors)
    unregister(path)
    return True, tr('File eliminato: ') + path


def ask_keep_or_delete(parent, path):
    """Explicit choice after undo. Default = keep (nothing is lost)."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(tr('File generato'))
    box.setText(tr('Il layer è stato rimosso dalla mappa.\nIl file creato da EnviroStyle è ancora sul disco:\n{p}').format(p=path))
    box.setInformativeText(tr('Vuoi conservarlo o eliminarlo?'))
    keep = box.addButton(tr('Conserva il file'), QMessageBox.ButtonRole.RejectRole)
    delete = box.addButton(tr('Elimina il file'), QMessageBox.ButtonRole.DestructiveRole)
    box.setDefaultButton(keep)
    box.exec()
    if box.clickedButton() is delete:
        return delete_file(path)
    return True, tr('File conservato: ') + path


class GeneratedFilesDialog(QDialog):
    """List, keep or delete the files EnviroStyle created for this project."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('File generati da EnviroStyle'))
        self.setMinimumSize(640, 320)
        lay = QVBoxLayout(self)
        intro = QLabel(tr('GeoPackage creati da "Colora le aree confinanti" per questo progetto. '
                          'Nulla viene eliminato senza una tua scelta.'))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr('File'), tr('Dimensione'), tr('Stato')])
        self.tree.setRootIsDecorated(False)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        self.delete_btn = QPushButton(tr('Elimina i file selezionati'))
        self.forget_btn = QPushButton(tr('Togli dall’elenco (conserva su disco)'))
        row.addWidget(self.delete_btn); row.addWidget(self.forget_btn); row.addStretch(1)
        lay.addLayout(row)
        self.note = QLabel()
        self.note.setWordWrap(True)
        lay.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr('Chiudi'))
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.delete_btn.clicked.connect(self._delete)
        self.forget_btn.clicked.connect(self._forget)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        for path in registered():
            exists = os.path.exists(path)
            used = layers_using(path)
            size = f'{os.path.getsize(path) / 1024:.0f} KB' if exists else '—'
            state = (tr('mancante') if not exists else
                     tr('in uso: ') + ', '.join(lyr.name() for lyr in used) if used else tr('non usato nel progetto'))
            item = QTreeWidgetItem([path, size, state])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(item)
        self.tree.resizeColumnToContents(0)
        if not registered():
            self.note.setText(tr('Nessun file generato per questo progetto.'))

    def _checked(self):
        return [self.tree.topLevelItem(i).text(0) for i in range(self.tree.topLevelItemCount())
                if self.tree.topLevelItem(i).checkState(0) == Qt.CheckState.Checked]

    def _delete(self):
        paths = self._checked()
        if not paths:
            return
        in_use = [p for p in paths if layers_using(p)]
        msg = tr('Eliminare {n} file dal disco?').format(n=len(paths))
        if in_use:
            msg += '\n' + tr('{n} sono usati da layer della mappa: i layer verranno rimossi.').format(n=len(in_use))
        if QMessageBox.question(self, tr('Eliminare?'), msg) != QMessageBox.StandardButton.Yes:
            return
        notes = [delete_file(p)[1] for p in paths]
        self.note.setText('\n'.join(notes))
        self.refresh()

    def _forget(self):
        for p in self._checked():
            unregister(p)
        self.refresh()
