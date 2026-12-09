"""Explicit, reversible attribute edits; NEVER commit to the data provider.

This module deliberately has no QGIS imports to permit transactional unit tests.
It is called only after a real user has inspected the preview and confirmed.
"""

class RepairError(Exception):
    """A proposed user-directed replacement cannot be prepared safely."""


def apply_to_edit_buffer(layer, field_index, replacements, is_null):
    """Put explicitly approved replacements into ONE undoable layer edit command.

    Never calls commitChanges(). If an edit session was opened by us and any
    replacement fails, discard that NEW session. If the user was already
    editing, destroy only our own undo command, preserving earlier changes.
    """
    if not replacements:
        raise RepairError('There are no null values to replace.')
    if len(replacements) != len({fid for fid, _ in replacements}):
        raise RepairError('Duplicate feature IDs in the repair preview.')
    started_here = False
    try:
        if not layer.isEditable():
            if not layer.startEditing():
                raise RepairError('The layer cannot enter edit mode (possibly read-only).')
            started_here = True
        layer.beginEditCommand('Layer Doctor - confirmed null value correction')
        try:
            for fid, proposed in replacements:
                current = layer.getFeature(fid)
                if current is None or not current.isValid():
                    raise RepairError('Feature {} is no longer available.'.format(fid))
                if not is_null(current.attributes()[field_index]):
                    raise RepairError('Feature {} changed since preview. No correction applied.'.format(fid))
                if not layer.changeAttributeValue(fid, field_index, proposed, skipDefaultValues=True):
                    raise RepairError('Cannot change feature {}. Check field permissions and type.'.format(fid))
            layer.endEditCommand()
        except Exception:
            layer.destroyEditCommand()
            raise
    except Exception:
        if started_here:
            layer.rollBack()
        raise
    return len(replacements)
