"""User-confirmed, preview-first NULL correction in the QGIS edit buffer.

This DOES NOT save the data provider, invent values or alter geometry.
All rows, expressions and target fields are chosen explicitly by the user.
"""
import html
import math

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTextBrowser, QVBoxLayout,
)
from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils

from ..engine.edit_buffer import RepairError, apply_to_edit_buffer
from ..engine.qgis_scan import _is_null
from ..localization import label

MAX_REPAIR_FEATURES = 5000


def _planning_features(layer, selected_only):
    """Return a bounded subset, and reject silent partial edits."""
    if selected_only:
        ids = list(layer.selectedFeatureIds())
        if len(ids) > MAX_REPAIR_FEATURES:
            raise RepairError('Too many selected features (maximum 5000).')
        return [layer.getFeature(fid) for fid in ids]
    total = layer.featureCount()
    if total > MAX_REPAIR_FEATURES:
        raise RepairError('This layer has over 5000 features. Select a smaller subset in QGIS first.')
    features = []
    for feat in layer.getFeatures():
        if len(features) >= MAX_REPAIR_FEATURES:
            raise RepairError('Feature limit exceeded. Select a smaller subset in QGIS.')
        features.append(feat)
    return features


def preview_replacements(layer, field_index, expression_text, selected_only):
    """Evaluate a QGIS expression on each NULL feature WITHOUT edits."""
    expression = QgsExpression(expression_text)
    if expression.hasParserError():
        raise RepairError(expression.parserErrorString())
    ctx = QgsExpressionContext()
    ctx.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    ctx.setFields(layer.fields())
    if not expression.prepare(ctx):
        raise RepairError(expression.evalErrorString() or 'Expression cannot be prepared.')
    target_field = layer.fields()[field_index]
    proposed = []
    for feature in _planning_features(layer, selected_only):
        if feature is None or not feature.isValid():
            continue
        if field_index >= len(feature.attributes()):
            raise RepairError('The selected field no longer exists.')
        if not _is_null(feature.attributes()[field_index]):
            continue
        ctx.setFeature(feature)
        value = expression.evaluate(ctx)
        if expression.hasEvalError():
            raise RepairError('Feature {}: {}'.format(feature.id(), expression.evalErrorString()))
        if _is_null(value) or isinstance(value, str) and not value.strip():
            raise RepairError('Expression produces an empty or NULL value on feature {}.'.format(feature.id()))
        if isinstance(value, float) and not math.isfinite(value):
            raise RepairError('Expression produces NaN/Infinity on feature {}.'.format(feature.id()))
        # Verify the QGIS field's declared type BEFORE asking for confirmation.
        # The provider validates again when changeAttributeValue is called.
        try:
            compatible = target_field.convertCompatible(value)
        except (TypeError, ValueError) as exc:
            raise RepairError('Feature {}: value incompatible with field type ({}).'.format(
                feature.id(), exc)) from exc
        if compatible is False:
            raise RepairError('Feature {}: value incompatible with field type.'.format(feature.id()))
        proposed.append((feature.id(), value))
    return proposed


class AttributeFixDialog(QDialog):
    def __init__(self, layer, issue, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.issue = issue
        self._plan = None
        self.applied_count = 0
        self.setWindowTitle(label('Layer Doctor · Correzione guidata attributi',
                                  'Layer Doctor · Guided attribute correction'))
        self.setMinimumWidth(530)
        self.resize(650, 540)
        main = QVBoxLayout(self)
        header = QLabel(label('Correggi valori mancanti', 'Fix missing attribute values'))
        header.setStyleSheet('font-size: 17px; font-weight: 700;')
        main.addWidget(header)
        disclaimer = QLabel(label(
            'I campi facoltativi possono essere vuoti correttamente. Inserisci un valore solo '
            'se lo conosci o puoi ricavarlo dai dati: Layer Doctor NON inventa dati.',
            'Optional fields can correctly be empty. Enter only known or verifiable values; '
            'Layer Doctor NEVER invents data.'))
        disclaimer.setWordWrap(True)
        main.addWidget(disclaimer)
        form = QFormLayout()
        self.field = QComboBox()
        field_names = self._candidate_fields()
        for name in field_names:
            index = layer.fields().indexFromName(name)
            if index >= 0:
                f = layer.fields()[index]
                self.field.addItem('{} ({})'.format(name, f.typeName()), index)
        form.addRow(label('Campo da correggere', 'Target field'), self.field)
        self.scope = QComboBox()
        nselected = layer.selectedFeatureCount()
        if nselected:
            self.scope.addItem(label('Solo {} elementi selezionati'.format(nselected),
                                     'Only {} selected features'.format(nselected)), True)
        self.scope.addItem(label('Tutti gli elementi del layer (max 5000)',
                                 'All layer features (max 5000)'), False)
        form.addRow(label('Ambito della modifica', 'Correction scope'), self.scope)
        self.expression = QLineEdit()
        self.expression.setPlaceholderText(label(
            'Esempi: 0  ·  \'Non disponibile\'  ·  "campo_sorgente"',
            'Examples: 0  ·  \'Not available\'  ·  "source_field"'))
        self.expression.setClearButtonEnabled(True)
        form.addRow(label('Espressione QGIS per il nuovo valore',
                          'QGIS expression for new value'), self.expression)
        main.addLayout(form)
        examples = QLabel(label(
            'Esempi: 25 (numero), \'Testo verificato\' (testo), "altro_campo" '
            '(copia da una colonna). L’espressione si applica SOLO alle celle NULL.',
            'Examples: 25 (number), \'Verified text\' (text), "other_field" '
            '(copy from a column). Only NULL cells are targeted.'))
        examples.setWordWrap(True)
        main.addWidget(examples)
        row = QHBoxLayout()
        self.preview_button = QPushButton(label('1 · Verifica anteprima', '1 · Check preview'))
        self.preview_button.clicked.connect(self.preview)
        row.addWidget(self.preview_button)
        row.addStretch(1)
        main.addLayout(row)
        self.preview_box = QTextBrowser()
        self.preview_box.setMinimumHeight(155)
        self.preview_box.setOpenExternalLinks(False)
        self.preview_box.setHtml(label(
            '<p>Seleziona un campo e inserisci una formula. Vedrai quante celle '
            'cambierebbero e un esempio dei risultati <b>prima di confermare</b>.</p>',
            '<p>Choose a field and enter an expression. Preview the affected rows '
            '<b>before confirming</b>.</p>'))
        main.addWidget(self.preview_box)
        action_row = QHBoxLayout()
        self.close_btn = QPushButton(label('Annulla', 'Cancel'))
        self.close_btn.clicked.connect(self.reject)
        self.apply_btn = QPushButton(label('2 · Prepara modifica (non salvata)',
                                            '2 · Prepare edit (not saved)'))
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.apply)
        action_row.addStretch(1)
        action_row.addWidget(self.close_btn)
        action_row.addWidget(self.apply_btn)
        main.addLayout(action_row)
        note = QLabel(label(
            'Le modifiche entrano nel buffer di QGIS e sono annullabili. '
            'Salvale o scartale TU dalla barra di modifica di QGIS.',
            'Changes enter QGIS edit buffer and are undoable. '
            'YOU choose to save or discard them using QGIS editing controls.'))
        note.setWordWrap(True)
        note.setStyleSheet('font-weight: 600;')
        main.addWidget(note)
        self.expression.textChanged.connect(self.invalidate)
        self.field.currentIndexChanged.connect(self.invalidate)
        self.scope.currentIndexChanged.connect(self.invalidate)

    def _candidate_fields(self):
        evidence = self.issue.evidence or {}
        if evidence.get('fields'):
            return [item['field'] for item in evidence['fields'] if 'field' in item]
        if evidence.get('field'):
            return [evidence['field']]
        return []

    def invalidate(self, *_):
        self._plan = None
        self.apply_btn.setEnabled(False)

    def preview(self):
        self.invalidate()
        index = self.field.currentData()
        text = self.expression.text().strip()
        if index is None or not text:
            QMessageBox.information(self, 'Layer Doctor', label(
                'Seleziona un campo e inserisci un’espressione QGIS.',
                'Choose a field and enter a QGIS expression.'))
            return
        if callable(getattr(self.layer, "isReadOnly", None)) and self.layer.isReadOnly():
            QMessageBox.warning(self, 'Layer Doctor', label(
                'Il layer è di sola lettura. Usa una copia modificabile o la tabella attributi.',
                'The layer is read-only. Use an editable copy or the attribute table.'))
            return
        try:
            planned = preview_replacements(self.layer, index, text, bool(self.scope.currentData()))
        except (RepairError, ValueError, RuntimeError, TypeError) as exc:
            QMessageBox.warning(self, 'Layer Doctor', str(exc))
            return
        if not planned:
            self.preview_box.setPlainText(label(
                'Non ci sono valori NULL da correggere nell’ambito selezionato.',
                'No NULL values to change in the selected scope.'))
            return
        preview_rows = ''.join('<tr><td>{}</td><td>NULL</td><td>{}</td></tr>'.format(
            html.escape(str(fid)), html.escape(str(val))[:150]) for fid, val in planned[:8])
        self.preview_box.setHtml(label(
            '<p><b>{} celle NULL cambierebbero.</b> Nessun dato è stato ancora modificato.</p>',
            '<p><b>{} NULL cells would change.</b> No data has been changed yet.</p>'
        ).format(len(planned)) +
            '<table cellpadding="5"><tr><th>FID</th><th>Prima / Before</th><th>Dopo / After</th></tr>{}</table>'.format(preview_rows))
        self._plan = (index, planned)
        self.apply_btn.setEnabled(True)

    def apply(self):
        if self._plan is None:
            return
        index, replacements = self._plan
        question = label(
            'Preparare {} modifiche al campo "{}"?\n\n'
            'Le modifiche resteranno NON SALVATE in QGIS. Sarai tu a confermare '
            'il salvataggio o a usare Annulla/Rollback. Se il valore è sconosciuto, NON inventarlo.',
            'Prepare {} edits to field "{}"?\n\n'
            'Changes remain UNSAVED in QGIS. You must save them or use Undo/Rollback. '
            'Never invent unknown values.'
        ).format(len(replacements), self.layer.fields()[index].name())
        answer = QMessageBox.question(self, 'Layer Doctor', question,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.applied_count = apply_to_edit_buffer(self.layer, index, replacements, _is_null)
        except (RepairError, RuntimeError, ValueError, TypeError, IndexError) as exc:
            QMessageBox.warning(self, 'Layer Doctor', str(exc))
            self.invalidate()
            return
        QMessageBox.information(self, 'Layer Doctor', label(
            '{} modifiche preparate. Non sono ancora salvate. '
            'Controllale nella tabella attributi, quindi salva o annulla in QGIS.',
            '{} edits prepared, NOT saved. Review them in the attribute table, '
            'then save or discard using QGIS controls.').format(self.applied_count))
        self.accept()
