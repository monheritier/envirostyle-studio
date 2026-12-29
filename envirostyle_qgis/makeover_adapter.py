"""QGIS-only read/preview/apply bridge for EnviroStyle Map Makeover.

Previews are composed of QGIS layer clones where eligible, plus live original
layers in *read-only context*. Only commit_makeover() modifies source renderers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from qgis.PyQt.QtGui import QColor
from qgis.core import Qgis, QgsFeatureRequest, QgsVectorLayer, QgsSingleSymbolRenderer, QgsWkbTypes

from .envirostyle.makeover import plan_map_makeover
from .qgis_adapter import apply_style


def _outline_symbol(symbol, outline_hex):
    """Append a boundary line to a fill symbol (idempotent). Always a new symbol.

    The renderer takes ownership of what this returns: handing back its own symbol
    would free it twice. The kind is asked to QGIS (`type()`), because the Python
    class can be that of a freed symbol which lived at the same address.
    """
    from qgis.core import QgsSimpleLineSymbolLayer
    from .envirostyle.tokens import OUTLINE_WIDTH_MM
    symbol = symbol.clone()
    if symbol.type() != Qgis.SymbolType.Fill or not outline_hex:
        return symbol
    # remove a boundary added by a previous EnviroStyle apply (same width)
    for i in reversed(range(1, symbol.symbolLayerCount())):
        sl = symbol.symbolLayer(i)
        if sl.layerType() == 'SimpleLine' and abs(sl.width() - OUTLINE_WIDTH_MM) < 1e-6:
            symbol.deleteSymbolLayer(i)
    line = QgsSimpleLineSymbolLayer(QColor(outline_hex), OUTLINE_WIDTH_MM)
    symbol.appendSymbolLayer(line)
    return symbol


def apply_outlines(clone, preset, role=None):
    """High-contrast presets: give fill symbols a boundary >= 3:1.

    Role colours use the preset's outline; thematic classes get an outline
    computed in their own hue. Values, ranges and rules are not touched.
    """
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer,
                           QgsRuleBasedRenderer)
    from .envirostyle.high_contrast import outline_for
    from .envirostyle.matching import contrast_ratio
    outlines = preset.get('outlines') or {}
    if not outlines or not isinstance(clone, QgsVectorLayer) or \
            clone.geometryType() != Qgis.GeometryType.Polygon:
        return 0
    bg = preset['colors'].get('background', '#FFFFFF')

    def pick(symbol):
        if role in outlines:
            return outlines[role]
        fill = symbol.color().name().upper()
        return outline_for(fill, bg) if contrast_ratio(fill, bg) < 3.0 else None

    renderer = clone.renderer()
    changed = 0
    if isinstance(renderer, QgsSingleSymbolRenderer):
        out = pick(renderer.symbol())
        if out:
            renderer.setSymbol(_outline_symbol(renderer.symbol(), out)); changed += 1
    elif isinstance(renderer, QgsCategorizedSymbolRenderer):
        for i, cat in enumerate(renderer.categories()):
            out = pick(cat.symbol())
            if out:
                renderer.updateCategorySymbol(i, _outline_symbol(cat.symbol(), out)); changed += 1
    elif isinstance(renderer, QgsGraduatedSymbolRenderer):
        for i, rng in enumerate(renderer.ranges()):
            out = pick(rng.symbol())
            if out:
                renderer.updateRangeSymbol(i, _outline_symbol(rng.symbol(), out)); changed += 1
    elif isinstance(renderer, QgsRuleBasedRenderer):
        for rule in renderer.rootRule().descendants():
            if rule.symbol() is not None:
                out = pick(rule.symbol())
                if out:
                    rule.setSymbol(_outline_symbol(rule.symbol(), out)); changed += 1
    clone.triggerRepaint()
    return changed


MAX_STYLED = 200
GEOMETRIES = {
    Qgis.GeometryType.Point: 'point',
    Qgis.GeometryType.Line: 'line',
    Qgis.GeometryType.Polygon: 'polygon',
}


def _sample_values(layer, limit=60, rows=300):
    """Distinct values of the columns that describe what the features are (landuse, class, name...)."""
    from .envirostyle.value_roles import is_class_field
    names = [f.name() for f in layer.fields() if is_class_field(f.name())][:4]
    if not names:
        return []
    out, seen = [], set()
    try:
        request = QgsFeatureRequest().setLimit(rows).setSubsetOfAttributes(names, layer.fields())
        request.setFlags(QgsFeatureRequest.Flag.NoGeometry)
        for feature in layer.getFeatures(request):
            for name in names:
                value = feature[name]
                if isinstance(value, str) and len(value) <= 300 and value.strip() and value not in seen:
                    seen.add(value)
                    out.append(value)
            if len(out) >= limit:
                break
    except Exception:    # noqa: BLE001 - unreadable table: the name and geometry still decide
        return []
    return out


def describe_layer(layer):
    """Classify a visible QGIS layer without touching source data/styles."""
    is_vector = isinstance(layer, QgsVectorLayer)
    valid = bool(layer.isValid())
    raster_kind = None
    if not is_vector and valid:
        try:
            from .raster_adapter import raster_kind as classify_raster
            raster_kind = classify_raster(layer)
        except ImportError:
            raster_kind = None  # Mock QGIS may not provide raster classes.
    geometry = GEOMETRIES.get(QgsWkbTypes.geometryType(layer.wkbType()), 'other') if is_vector else 'other'
    renderer = layer.renderer() if is_vector and valid else None
    single = isinstance(renderer, QgsSingleSymbolRenderer)
    thematic_type = None
    if is_vector and valid and renderer is not None:
        from .thematic_adapter import kind
        thematic_type = kind(renderer)
    if single:
        symbol = renderer.symbol() if hasattr(renderer,'symbol') else None
        if symbol is not None and hasattr(symbol, 'hasDataDefinedProperties') and symbol.hasDataDefinedProperties():
            from .cartography_qgis import own_dd_only
            single = own_dd_only(symbol)   # EnviroStyle's own scale rules do not make a layer "protected"
    values = _sample_values(layer) if is_vector and valid and single else []
    return {
        'values': values,
        'id': layer.id(), 'name': layer.name(), 'visible': True,
        'valid': valid, 'kind': 'vector' if is_vector else ('raster' if raster_kind else 'other'),
        'renderer': 'single' if single else (thematic_type or raster_kind or 'protected'),
        'geometry': geometry,
        'fields': [field.name() for field in layer.fields()] if is_vector and valid else [],
        'field_specs': [{'name': field.name(),'type':field.typeName()} for field in layer.fields()]
                       if is_vector and valid else [],
        'crs_valid': bool(layer.crs().isValid()) if is_vector else True,
    }


_AUTO_PLANS = {}


def auto_symbology(layer, preset):
    """Symbology read from the data, coloured with the active palette: (renderer, note) or None.

    A road network gets colours and widths by road type; a field whose values are
    recognised (land use, risk classes, energy...) gets one colour per value. Only
    the renderer of the clone changes: no feature or attribute is edited.
    """
    from .i18n import tr
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        return None
    key = (layer.id(), layer.source(), layer.featureCount())
    if key not in _AUTO_PLANS:
        from .road_style_qgis import road_plan
        from .thematic_style_qgis import thematic_plan
        found = None
        for kind, reader in (('roads', road_plan), ('theme', thematic_plan)):
            try:
                plan = reader(layer)
            except Exception:
                plan = None   # unreadable data: this reading is skipped, the layer keeps its usual makeover
            if plan is not None:
                found = (kind, plan)
                break
        _AUTO_PLANS[key] = found
    found = _AUTO_PLANS[key]
    if found is None:
        return None
    roles = dict(preset['colors'])
    if preset.get('categories'):
        roles['categories'] = list(preset['categories'])
    kind, plan = found
    if kind == 'roads':
        from .road_style_qgis import road_renderer
        return road_renderer(plan, roles), tr('strade colorate per tipo (campo «{f}»)').format(f=plan['field'])
    from .thematic_style_qgis import category_renderer
    return category_renderer(plan, roles), tr('un colore della palette per ogni valore di «{f}»').format(f=plan['field'])


@dataclass
class PreviewBundle:
    preset: dict
    layers: list
    styled: dict = field(default_factory=dict)  # layer_id -> (source, clone)
    skipped: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    source_signatures: dict = field(default_factory=dict)
    styled_types: dict = field(default_factory=dict)
    thematic_details: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)   # informative, not problems
    auto: dict = field(default_factory=dict)    # layer_id -> what the automatic symbology did
    layer_order: list = None                    # Map Critic: source ids top first, applied as custom order
    flattened: set = field(default_factory=set) # categorised layers the user asked to show as one colour

    @property
    def count(self):
        return len(self.styled)


def _source_signature(layer):
    """Renderer fingerprint including actual symbol-layer properties and classes.

    QgsFeatureRenderer.dump() alone may omit symbol colours. A source change
    after preview MUST be detected before committing the replacement style.
    """
    renderer = layer.renderer()
    if renderer is None:
        return None
    # QGIS 4: capture the complete QML style for reliable detection of edits
    # made while the three previews were open (also covers raster styling).
    try:
        from qgis.core import QgsMapLayerStyle
        snapshot = QgsMapLayerStyle()
        snapshot.readFromLayer(layer)
        if snapshot.isValid():
            return ('qml', str(snapshot.xmlData()))
    except (ImportError,AttributeError,RuntimeError,TypeError):
        pass
    parts = [renderer.__class__.__name__, renderer.dump() if hasattr(renderer,'dump') else '',
             layer.name(), layer.crs().authid()]
    try:
        if hasattr(renderer,'categories'):
            items = renderer.categories()  # keep temporaries alive while reading symbols
            entries = [(x.value(),x.label(),x.symbol() and x.symbol().clone()) for x in items]
        elif hasattr(renderer,'ranges'):
            items = renderer.ranges()
            entries = [(x.lowerValue(),x.upperValue(),x.label(),x.symbol() and x.symbol().clone()) for x in items]
        elif hasattr(renderer,'symbol'):
            entries = [('single',renderer.symbol())]
        else:
            entries = []
        for entry in entries:
            *labels, symbol = entry
            parts.append(tuple(map(str, labels)))
            if symbol is None: parts.append('NO_SYMBOL'); continue
            parts.append(str(symbol.color().name()) if hasattr(symbol,'color') else 'unknown')
            if hasattr(symbol,'opacity'):parts.append(str(symbol.opacity()))
            if hasattr(symbol,'symbolLayerCount'):
                for i in range(symbol.symbolLayerCount()):
                    sl=symbol.symbolLayer(i)
                    props=sl.properties() if sl is not None and hasattr(sl,'properties') else {}
                    parts.append(tuple(sorted((str(k),str(v)) for k,v in props.items())))
    except (AttributeError,TypeError,RuntimeError) as exc:
        # Fail closed for a renderer whose actual state cannot be read.
        raise ValueError('Unable to verify source renderer properties: '+str(exc)) from exc
    return tuple(parts)


def _flat_role(source, flatten_roles):
    """The role (green, water) of a categorised layer whose categories all say the same thing, if it is to be flattened."""
    if not flatten_roles or not isinstance(source, QgsVectorLayer):
        return None
    from qgis.core import QgsCategorizedSymbolRenderer
    renderer = source.renderer()
    if not isinstance(renderer, QgsCategorizedSymbolRenderer) or not renderer.categories():
        return None
    from .envirostyle.value_roles import infer_role
    geometry = GEOMETRIES.get(QgsWkbTypes.geometryType(source.wkbType()), 'other')
    role = infer_role(source.name(), [str(c.value()) for c in renderer.categories()], geometry)[0]
    return role if role in flatten_roles else None


_SHADE_STEPS = (0, .06, -.06, .12, -.12, .18, -.18)


def _shade(colour, index):
    """The same colour family, a little lighter or darker for each further layer of one role."""
    from .envirostyle.matching import _make_oklch, to_oklch
    l, c, h = to_oklch(colour)
    step = _SHADE_STEPS[index % len(_SHADE_STEPS)]
    return _make_oklch(max(.2, min(.95, l + step)), c, h)


def build_map_preview(visible_layers, preset, *, texture_opacity=.16, width_m=35,
                      include_thematic=True, include_raster=True, include_unknown=True,
                      layer_options=None, adjacency=True, protect_quantitative=True,
                      building_outlines=True, scale_rules=True, auto_symbols=True, confirmed=(), shade_roles=(), natural_colors=True, flatten_roles=()):
    """Build whole-map proposals using clones. Never modify the project.

    Raster RGB and network map services remain unchanged as context.
    layer_options maps ID -> {enabled:bool, role:str}.
    confirmed: IDs whose uncertain colours the user confirmed carry no values
    (Smart mode tick). A quantitative layer stays protected regardless.
    """
    layers = list(visible_layers)
    plans = plan_map_makeover([describe_layer(lyr) for lyr in layers])
    by_id = {r['id']: r for r in plans['eligible']}
    options = layer_options or {}
    if natural_colors:
        from .envirostyle.assistant.conversation import keep_hue_variant
        used = {(options.get(pid) or {}).get('role', plan_row['role']) for pid, plan_row in by_id.items()
                if (options.get(pid) or {}).get('enabled') is not False}
        for natural in ('green', 'water'):    # green spaces are never purple, water never orange
            fixed = keep_hue_variant(preset, natural, label=False) if natural in used else None
            if fixed is not None:
                preset = fixed
    result = PreviewBundle(preset=preset, layers=[])
    if preset.get('natural_adjusted'):
        from .i18n import tr
        names = {'green': tr('verde'), 'water': tr('acqua')}
        result.notes.append(tr('Colori della palette riportati nella loro famiglia naturale: {roles}.').format(
            roles=', '.join(names[r] for r in preset['natural_adjusted'])))
    seen = 0
    shades = {}
    for source in layers:
        lid = source.id()
        plan = by_id.get(lid)
        choice = options.get(lid) or {}
        if choice.get('enabled') is False:
            result.layers.append(source);result.skipped.append(f'{source.name()} (disattivato)')
            continue
        if plan and plan['mode'] == 'thematic_colors' and not include_thematic:
            plan = None
        if plan and plan['mode'].startswith('raster_') and not include_raster:
            plan = None
        if plan and plan['mode'] == 'generic' and not include_unknown:
            plan = None
        if plan and protect_quantitative and (plan['mode'] == 'thematic_colors' or plan['mode'].startswith('raster_')):
            # colours that encode a value (risk, temperature, R1-R4…) are never replaced automatically
            try:
                from .adjacency_qgis import layer_nature
                nature = layer_nature(source)['nature']
            except Exception:
                nature = 'uncertain'
            if nature != 'qualitative' and not (nature == 'uncertain' and lid in confirmed):
                result.layers.append(source)
                from .i18n import tr
                result.skipped.append(f'{source.name()} (' + (tr('mappa quantitativa') if nature == 'quantitative'
                                                              else tr('natura dei dati da confermare')) + ')')
                result.notes.append(source.name() + ': ' + (
                    tr('colori lasciati invariati perché rappresentano valori.') if nature == 'quantitative' else
                    tr('colori lasciati invariati: non è chiaro se rappresentano valori '
                       '(usa le opzioni avanzate per includerlo).')))
                continue
        if plan is None:
            result.layers.append(source)
            result.skipped.append(source.name())
            continue
        if seen >= MAX_STYLED:
            result.layers.append(source)
            result.skipped.append(source.name())
            result.warnings.append(f'{source.name()}: superato limite tecnico di {MAX_STYLED} layer stilizzabili.')
            continue
        try:
            clone = source.clone()
            if not clone or not clone.isValid():
                raise RuntimeError('Clone non disponibile')
            clone.setName(source.name() + ' [anteprima EnviroStyle]')
            typ = plan['mode']
            auto = None
            if auto_symbols and typ != 'thematic_colors' and not typ.startswith('raster_') \
                    and not choice.get('role') and isinstance(source.renderer(), QgsSingleSymbolRenderer):
                auto = auto_symbology(source, preset)
            if auto is not None:
                clone.setRenderer(auto[0])
                clone.triggerRepaint()
                result.auto[lid] = auto[1]
                result.notes.append(source.name() + ': ' + auto[1] + '.')
            elif typ == 'thematic_colors' and _flat_role(source, flatten_roles):
                # asked in words ("non categorizzare"): one colour for the layer. Qualitative layers only (the
                # protection above already left quantitative ones alone); Undo restores the classes.
                role = _flat_role(source, flatten_roles)
                old_renderer = clone.renderer()
                categories = old_renderer.categories()      # keep both alive while the symbol is read
                symbol = categories[0].symbol().clone()
                colour = preset['colors'][role]
                if role in shade_roles:
                    colour = _shade(colour, shades.get(role, 0))
                    shades[role] = shades.get(role, 0) + 1
                symbol.setColor(QColor(colour))
                clone.setRenderer(QgsSingleSymbolRenderer(symbol))
                clone.triggerRepaint()
                result.flattened.add(lid)
                from .i18n import tr
                result.notes.append(source.name() + ': ' + tr('un solo colore, senza categorie (come richiesto).'))
            elif typ == 'thematic_colors':
                from .thematic_adapter import recolor_clone, definitions
                original_defs = definitions(source.renderer())
                result.thematic_details[lid] = recolor_clone(clone, preset)
                try:
                    from .adjacency_qgis import reassign_in_place
                    limit = adjacency if isinstance(adjacency, int) and adjacency is not True else 15000
                    adj = reassign_in_place(clone, preset['colors'], max_features=limit,
                                            swatches=preset.get('swatches')) if adjacency else None
                    if adj and adj['changed']:
                        from .i18n import tr
                        result.notes.append(source.name() + ': ' + tr(
                            'colori riassegnati per adiacenza (distanza minima {a} → {b}).').format(
                            a=f"{adj['before']['worst_distance']:.3f}", b=f"{adj['after']['worst_distance']:.3f}"))
                except (ValueError, RuntimeError):
                    pass
                if definitions(clone.renderer()) != original_defs:
                    raise RuntimeError('Classi, regole o etichette alterate.')
            elif typ.startswith('raster_'):
                from .raster_adapter import recolor_raster_clone, raster_definitions
                original_defs = raster_definitions(source)
                details = recolor_raster_clone(clone,preset)
                if typ != 'raster_gray' and raster_definitions(clone) != original_defs:
                    raise RuntimeError('Intervalli o etichette raster modificati.')
                result.thematic_details[lid] = details
            elif typ == 'generic' or choice.get('role') in ('water','green','built','accent','roads'):
                # Preserve the source's symbol layers, dashes, line casing,
                # outlines and data-defined-independent symbol properties.
                role = choice.get('role') or plan['role']
                if role not in preset['colors']:
                    role = 'accent'
                renderer = clone.renderer()
                if not isinstance(renderer, QgsSingleSymbolRenderer):
                    raise ValueError('Renderer semplice non disponibile.')
                from .cartography_qgis import own_dd_only, strip_own
                symbol = renderer.symbol().clone()
                if hasattr(symbol,'hasDataDefinedProperties') and symbol.hasDataDefinedProperties() \
                        and not own_dd_only(symbol):
                    raise ValueError('Symbol data-defined: lasciare invariato.')
                symbol = strip_own(symbol)
                colour = preset['colors'][role]
                if role in shade_roles:
                    colour = _shade(colour, shades.get(role, 0))
                    shades[role] = shades.get(role, 0) + 1
                symbol.setColor(QColor(colour))
                renderer.setSymbol(symbol)
                clone.triggerRepaint()
            else:
                if not isinstance(clone, QgsVectorLayer):
                    raise ValueError('Solo i vettoriali possono usare questo stile.')
                apply_style(clone, theme=preset['theme'], mode=typ,
                    water_method='shapeburst', water_scheme=preset['water_scheme'],
                    texture_opacity=texture_opacity, line_half_width_m=width_m,
                    match_colors=preset['colors'], backup=False)
            if preset.get('outlines'):
                apply_outlines(clone, preset, choice.get('role') or (plan or {}).get('role'))
            if building_outlines or scale_rules:
                from .cartography_qgis import finish
                done = finish(clone, mode=typ, role=choice.get('role') or (plan or {}).get('role'),
                              preset=preset, building_outlines=building_outlines, scale_rules=scale_rules)
                if done:
                    result.notes.append(source.name() + ': ' + ', '.join(done) + '.')
            result.layers.append(clone)
            result.styled[lid] = (source, clone)
            result.source_signatures[lid] = _source_signature(source)
            result.styled_types[lid] = describe_layer(source)['renderer']
            seen += 1
        except Exception as exc:
            result.layers.append(source)
            result.skipped.append(source.name())
            result.warnings.append(f'{source.name()}: {exc}')

    return result


def unique_backup_name(style_manager):
    original = set(style_manager.styles())
    label = 'Before Map Makeover'
    i = 2
    while label in original:
        label = f'Before Map Makeover {i}'
        i += 1
    return label


class MapMakeoverTransaction:
    """Reversible, all-layer QML style transaction; never edits source data."""

    def __init__(self, canvas):
        self._canvas = canvas
        self._before = {}
        self._previous_bg = None
        self._committed_signatures = {}
        self._previous_order = None

    @property
    def can_undo(self):
        return bool(self._before) or self._previous_order is not None

    @staticmethod
    def _layer_tree_root():
        from qgis.core import QgsProject
        return QgsProject.instance().layerTreeRoot()

    def _apply_order(self, ids):
        """Drawing order through the layer tree's custom order: the tree itself is untouched."""
        from qgis.core import QgsProject
        root = self._layer_tree_root()
        previous = (root.hasCustomLayerOrder(), list(root.customLayerOrder()))
        wanted = [QgsProject.instance().mapLayer(lid) for lid in ids]
        wanted = [lyr for lyr in wanted if lyr is not None]
        rest = [lyr for lyr in root.layerOrder() if lyr not in wanted]
        root.setCustomLayerOrder(wanted + rest)
        root.setHasCustomLayerOrder(True)
        return previous

    def _restore_order(self):
        if self._previous_order is None:
            return
        has_custom, order = self._previous_order
        root = self._layer_tree_root()
        root.setCustomLayerOrder(order)
        root.setHasCustomLayerOrder(has_custom)
        self._previous_order = None

    @staticmethod
    def _capture(source):
        try:
            from qgis.core import QgsMapLayerStyle
            snap = QgsMapLayerStyle()
            snap.readFromLayer(source)
            if not snap.isValid():
                raise RuntimeError('Empty QML style')
            return ('qml',snap)
        except ImportError:
            return ('renderer', source.renderer().clone())

    @staticmethod
    def _restore(source, saved):
        typ, data = saved
        if typ == 'qml':
            data.writeToLayer(source)
        else:
            source.setRenderer(data.clone())
        source.triggerRepaint()

    @staticmethod
    def _copy_style(source, clone):
        # Full QGIS style transfer retains raster provider bindings, labels,
        # symbols, opacity and render settings (QgsMapLayerStyle QML).
        try:
            from qgis.core import QgsMapLayerStyle
            style = QgsMapLayerStyle()
            style.readFromLayer(clone)
            if not style.isValid():
                raise RuntimeError('Empty candidate style')
            style.writeToLayer(source)
        except ImportError:
            source.setRenderer(clone.renderer().clone())
        source.triggerRepaint()

    def commit(self, bundle):
        if not bundle.styled and not bundle.layer_order:
            raise ValueError('Nessun layer ricolorabile selezionato.')
        # Verify all candidates BEFORE any project changes.
        for lid,(source,clone) in bundle.styled.items():
            typ=bundle.styled_types[lid]
            if not source.isValid() or describe_layer(source)['renderer'] != typ:
                raise ValueError(f'Il renderer di {source.name()} e cambiato. Rigenera le anteprime.')
            if bundle.source_signatures[lid] != _source_signature(source):
                raise ValueError(f'Lo stile di {source.name()} e cambiato: rigenera le proposte.')
            if clone.renderer() is None:
                raise ValueError(f'Anteprima non valida per {source.name()}.')
            if typ in ('categorized','graduated','rule_based') and lid not in bundle.flattened:
                from .thematic_adapter import definitions
                if definitions(source.renderer()) != definitions(clone.renderer()):
                    raise ValueError('Il makeover cambierebbe le definizioni delle classi.')
            if typ in ('raster_pseudocolor','raster_paletted'):
                from .raster_adapter import raster_definitions
                if raster_definitions(source) != raster_definitions(clone):
                    raise ValueError('Il makeover cambierebbe valori raster o classi.')
        originals={lid:(src,self._capture(src)) for lid,(src,_) in bundle.styled.items()}
        before_bg=QColor(self._canvas.canvasColor())
        # QGIS-managed named backup for every source before any renderer change.
        for src,_ in bundle.styled.values():
            manager=src.styleManager()
            if not manager.addStyleFromLayer(unique_backup_name(manager)):
                raise RuntimeError(f'Backup dello stile di {src.name()} fallito.')
        changed=[]
        try:
            for lid,(src,clone) in bundle.styled.items():
                changed.append(lid)  # rollback also if the operation partially mutates
                self._copy_style(src,clone)
            self._canvas.setCanvasColor(QColor(bundle.preset['colors']['background']))
            previous_order = self._apply_order(bundle.layer_order) if bundle.layer_order else None
            self._canvas.refresh()
        except Exception:
            for lid in reversed(changed):
                src,saved=originals[lid]
                self._restore(src,saved)
            self._canvas.setCanvasColor(before_bg)
            self._canvas.refresh()
            raise
        self._before=originals
        self._previous_order=previous_order
        self._previous_bg=before_bg
        self._committed_signatures={lid:_source_signature(src) for lid,(src,_) in bundle.styled.items()}
        return {'applied':[source.name() for source,_ in bundle.styled.values()],
                'skipped':list(bundle.skipped),'preset':bundle.preset['name']}

    def undo(self):
        if not self._before and self._previous_order is None:
            return False
        for lid,(src,_) in self._before.items():
            if src.isValid() and self._committed_signatures.get(lid) != _source_signature(src):
                raise ValueError(f'Lo stile di {src.name()} e stato modificato dopo il makeover; usa il backup QGIS per non sovrascrivere cambiamenti successivi.')
        # restore every layer even if one fails; failed ones stay undoable
        failed = {}
        for lid,(src,saved) in list(self._before.items()):
            if not src.isValid():
                continue
            try:
                self._restore(src,saved)
            except Exception as exc:  # noqa: BLE001 - reported below, the other layers still go back
                failed[lid] = (src, exc)
        if self._previous_bg is not None:
            self._canvas.setCanvasColor(QColor(self._previous_bg))
        self._restore_order()
        self._canvas.refresh()
        if failed:
            self._before = {lid: self._before[lid] for lid in failed}
            self._committed_signatures = {lid: self._committed_signatures.get(lid) for lid in failed}
            for lid,(src,_) in failed.items():
                try:   # retrying needs the current style as the reference, not the makeover one
                    self._committed_signatures[lid] = _source_signature(src)
                except ValueError:
                    pass
            names = ', '.join(src.name() for src,_ in failed.values())
            raise RuntimeError(f'Ripristino non riuscito per: {names}. Gli altri layer sono tornati allo stile precedente; '
                               'riprova Annulla o usa il backup QGIS «Before Map Makeover».')
        self._before.clear()
        self._previous_bg=None
        self._committed_signatures={}
        return True
