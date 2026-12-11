"""Layer names as they appear in legends: readable by default, editable, kept in the project.

The layer itself is never renamed; the legend name is stored in the project
(EnviroStyle/legend_names) and used by the print sheet and the web legend.
"""
import json

from qgis.core import QgsProject

from .envirostyle.names import readable_name

_SCOPE, _KEY = 'EnviroStyle', 'legend_names'


def _saved(project=None):
    project = project or QgsProject.instance()
    text, ok = project.readEntry(_SCOPE, _KEY, '')
    try:
        data = json.loads(text) if ok and text else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def legend_name(layer, project=None):
    custom = _saved(project).get(layer.id())
    return custom if custom else readable_name(layer.name())


def set_legend_name(layer, name, project=None):
    """Save a legend name; an empty name (or the default one) goes back to automatic."""
    project = project or QgsProject.instance()
    data = _saved(project)
    name = str(name or '').strip()
    if not name or name == readable_name(layer.name()):
        data.pop(layer.id(), None)
    else:
        data[layer.id()] = name
    project.writeEntry(_SCOPE, _KEY, json.dumps(data, ensure_ascii=False))


def apply_to_legend(legend):
    """Show the legend names in a layout legend without renaming the layers."""
    for node in legend.model().rootGroup().findLayers():
        if node.layer() is not None:
            node.setCustomProperty('legend/title-label', legend_name(node.layer()))
    legend.updateLegend()
