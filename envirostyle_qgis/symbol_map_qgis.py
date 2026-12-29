"""Symbols for the whole map (1.1): the Symbol Studio's choice for every layer, in palette colours.

For each visible single-symbol vector layer, the same logic as the Symbols
section picks the symbology: a road network gets colours and widths by road
type, a layer with a recognised category field gets one colour per value,
any other layer gets the recommended symbol harmonised with the palette.
Classified, rule-based and data-defined layers keep their symbology (their
classes may encode values). Everything happens on clones; the result is a
PreviewBundle, so MapMakeoverTransaction applies it with backup and undo.
"""
from qgis.PyQt.QtGui import QColor
from qgis.core import QgsSingleSymbolRenderer, QgsVectorLayer

from .i18n import tr


def _recommended_renderer(layer, kind, palette, harmony):
    from .symbol_harmony import harmonize_symbol_spec
    from .symbol_studio_core import BUILTIN, builtin_display_name, recommend_symbol
    from .symbol_studio_qgis import numeric_fields, renderer_for
    rec = recommend_symbol(kind, layer.name(), [f.name() for f in layer.fields()])
    if rec['confidence'] == 'generic':
        # nothing in the name says what it is: a river is not "vegetation". Its own symbol, in the colour of its role
        from .envirostyle.context_scope import semantic_role
        from .envirostyle.tokens import ROLE_LABELS
        role, renderer = semantic_role(layer.name()), layer.renderer()
        colour = ((palette or {}).get('map_roles') or {}).get(role) if harmony else None
        if colour is None:
            raise ValueError(tr('simbolo attuale conservato: il nome del layer non dice che cosa rappresenta.'))
        symbol = renderer.symbol().clone()
        symbol.setColor(QColor(colour))
        return QgsSingleSymbolRenderer(symbol), tr('stesso simbolo, colore «{role}» della palette').format(
            role=tr(ROLE_LABELS[role]))
    spec = next((s for s in BUILTIN if s['id'] == rec['id']), None)
    if spec is None:
        return None, ''
    if harmony and palette:
        spec, _role, _changed = harmonize_symbol_spec(dict(spec), palette)
    return renderer_for(spec, numeric_fields(layer)), tr('simbolo «{name}»').format(name=builtin_display_name(spec, tr))


def build_symbol_map_preview(layers, palette, background, *, harmony=True):
    """PreviewBundle for the whole map. ``palette``: vocabulary entry (map_roles); never edits a layer."""
    from .makeover_adapter import PreviewBundle, _source_signature, describe_layer
    from .road_style_qgis import road_plan, road_renderer
    from .symbol_studio_qgis import geometry_kind
    from .thematic_style_qgis import category_renderer, thematic_plan
    roles = dict((palette or {}).get('map_roles') or {}) if harmony else {}
    if harmony and palette and palette.get('categories'):
        roles['categories'] = list(palette['categories'])
    preset = {'name': (palette or {}).get('name', 'EnviroStyle'),
              'colors': {**roles, 'background': background}}
    bundle = PreviewBundle(preset=preset, layers=[])
    for source in layers:
        kind = geometry_kind(source) if isinstance(source, QgsVectorLayer) and source.isValid() else None
        if not kind:
            bundle.layers.append(source)
            bundle.skipped.append(source.name())
            continue
        desc = describe_layer(source)
        if desc['renderer'] != 'single':
            bundle.layers.append(source)
            bundle.skipped.append(source.name())
            bundle.notes.append(source.name() + ': ' + tr('simbologia esistente conservata (classi o regole).'))
            continue
        try:
            renderer, note = None, ''
            for reader, build in ((road_plan, road_renderer), (thematic_plan, category_renderer)):
                if reader is road_plan and kind != 'line':
                    continue
                try:
                    plan = reader(source)
                except Exception:   # unreadable data: try the next reading
                    plan = None
                if plan is not None:
                    renderer = build(plan, roles or None)
                    note = (tr('strade colorate per tipo (campo «{f}»)') if reader is road_plan else
                            tr('un colore della palette per ogni valore di «{f}»')).format(f=plan['field'])
                    break
            if renderer is None:
                renderer, note = _recommended_renderer(source, kind, palette, harmony)
            if renderer is None:
                raise ValueError(tr('Nessun simbolo adatto.'))
            clone = source.clone()
            if clone is None or not clone.isValid():
                raise RuntimeError('Clone non disponibile')
            clone.setName(source.name() + ' [anteprima EnviroStyle]')
            clone.setRenderer(renderer)
            bundle.layers.append(clone)
            bundle.styled[source.id()] = (source, clone)
            bundle.source_signatures[source.id()] = _source_signature(source)
            bundle.styled_types[source.id()] = 'single'
            bundle.notes.append(source.name() + ': ' + note + '.')
        except Exception as exc:
            bundle.layers.append(source)
            bundle.skipped.append(source.name())
            bundle.warnings.append(f'{source.name()}: {exc}')
    return bundle

