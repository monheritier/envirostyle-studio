"""PyQGIS adapter for EnviroStyle. Import this only inside a QGIS Python runtime.

Reads GIS layer metadata and styling values; never edits feature geometries.
QGIS 3.34+ intended. True QGIS rendering still requires desktop validation.
"""

from pathlib import Path
import math

from .envirostyle.metric_crs import utm_for_location, metric_buffer_expression

from .envirostyle.core import (
    get_theme, get_water_palette, list_water_palettes, plan_categories, resolve_style, suggest_style,
)

from qgis.PyQt.QtCore import QPointF
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer, QgsGradientFillSymbolLayer,
    QgsLineSymbol, QgsMarkerSymbol, QgsRasterFillSymbolLayer,
    QgsRendererCategory, QgsShapeburstFillSymbolLayer, QgsSimpleFillSymbolLayer,
    QgsSingleSymbolRenderer, QgsVectorLayer, QgsWkbTypes,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject,
    QgsSimpleLineSymbolLayer,
)


STYLE_MODES = {
    'auto': 'Automatic (layer name / field)',
    'water_gradient': 'Water - gradient + paper texture',
    'water_flat': 'Water - flat theme colour',
    'buildings': 'Buildings - quiet basemap',
    'greenspace': 'Green spaces - muted fill',
    'site': 'Site - hatched focal area',
    'categorized': 'Land use - categorized by field',
    'transport': 'Transport - quiet contextual lines',
}
WATER_METHODS = {'shapeburst': 'Shore to center (rivers)', 'radial': 'Radial (lake / reference)'}
WATER_SCHEMES = {**list_water_palettes(), 'theme': 'Tema cartografico corrente'}


def texture_path():
    path = Path(__file__).resolve().parent / 'envirostyle' / 'resources' / 'paper_water_tile.png'
    if not path.is_file():
        raise FileNotFoundError(f'Missing paper texture PNG: {path}')
    return str(path)


def _blend_white(hex_code, whiten=0.45):
    rgb = [int(hex_code[i:i+2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x * (1 - whiten) + 255 * whiten):02X}' for x in rgb)


def water_colors(theme='quiet_context', water_scheme='adriatic'):
    """Color roles for gradients and river centerlines (pure configuration)."""
    if water_scheme == 'theme':
        center = get_theme(theme)['colors']['water']
        return {'center': center, 'edge': _blend_white(center, 0.42), 'ink': center}
    return {key: get_water_palette(water_scheme)[key] for key in ('center', 'edge', 'ink')}



def _make_water_fill(theme, method, texture_opacity, water_scheme, match_colors=None):
    if method not in WATER_METHODS:
        raise ValueError('Water method must be shapeburst or radial')
    if not 0 <= texture_opacity <= 1:
        raise ValueError('Texture opacity must be between 0 and 1')
    pair = water_colors(theme, water_scheme)
    if match_colors is not None:
        matched = match_colors['water']
        pair = {'center': matched, 'edge': _blend_white(matched, .53), 'ink': matched}
        from .envirostyle.assistant.conversation import is_exact_grey
        if is_exact_grey(matched):
            texture_opacity = 0     # the water paper is bluish: a chosen grey must stay grey
            pair['edge'] = _blend_white(matched, .25)       # a strong gradient on grey looks like metal
    center, edge = QColor(pair['center']), QColor(pair['edge'])
    if method == 'radial':
        base = QgsGradientFillSymbolLayer(center, edge)
        base.setGradientType(Qgis.GradientType.Radial)
        base.setCoordinateMode(Qgis.SymbolCoordinateReference.Feature)
        base.setReferencePoint1(QPointF(0.5, 0.5))
        base.setReferencePoint2(QPointF(0.5, 0))
        base.setReferencePoint1IsCentroid(False)
        base.setReferencePoint2IsCentroid(False)
    else:
        base = QgsShapeburstFillSymbolLayer(edge, center)
        base.setUseWholeShape(True)
        base.setBlurRadius(2)
    layers = [base]
    if texture_opacity:
        texture = QgsRasterFillSymbolLayer()
        texture.setImageFilePath(texture_path())
        texture.setOpacity(float(texture_opacity))
        texture.setCoordinateMode(Qgis.SymbolCoordinateReference.Viewport)
        texture.setWidth(13.0)
        # QGIS 4 prefers setSizeUnit; keep the legacy method for QGIS 3.
        if hasattr(texture, 'setSizeUnit'):
            texture.setSizeUnit(Qgis.RenderUnit.Millimeters)
        else:
            texture.setWidthUnit(Qgis.RenderUnit.Millimeters)
        layers.append(texture)
    return QgsFillSymbol(layers)


def rail_symbol(road_ink, background):
    """Railway: a thin dark line with light dashes, in the tones of the palette (not a thick road)."""
    from .envirostyle.matching import _make_oklch, to_oklch
    _L, C, H = to_oklch(road_ink)
    ink = _make_oklch(0.54, min(C, 0.025), H)
    base = QgsLineSymbol.createSimple({'line_color': ink, 'line_width': '0.42', 'capstyle': 'flat'})
    dashes = QgsSimpleLineSymbolLayer.create({'line_color': background, 'line_width': '0.22',
                                              'use_custom_dash': '1', 'customdash': '1.6;1.6',
                                              'capstyle': 'flat'})
    if base is None or dashes is None:
        raise RuntimeError('Could not construct a railway line.')
    base.appendSymbolLayer(dashes)
    return base


def _build_symbol(geom_type, color, site=False):
    if geom_type == Qgis.GeometryType.Polygon:
        if site:
            # Solid pale backdrop PLUS hatched foreground and dash-dot border.
            # White label tag / report grid remain outside layer styling scope.
            base = QgsFillSymbol.createSimple({
                'color': color,
                'outline_color': '#40566D',
                'outline_width': '0.5',
                'outline_style': 'dash dot',
            })
            pattern = QgsSimpleFillSymbolLayer.create({
                'color': '#5C7D96', 'style': 'b_diagonal',
                'outline_style': 'no',
            })
            if base is None or pattern is None:
                raise RuntimeError('Could not construct a hatched site fill.')
            base.appendSymbolLayer(pattern)
            return base
        return QgsFillSymbol.createSimple({
            'color': color,
            'outline_style': 'no',
        })
    if geom_type == Qgis.GeometryType.Line:
        return QgsLineSymbol.createSimple({
            'line_color': color,
            'line_width': '0.85',
            'line_width_unit': 'MM',
        })
    if geom_type == Qgis.GeometryType.Point:
        return QgsMarkerSymbol.createSimple({
            'name': 'circle', 'color': color, 'outline_color': '#FFFFFF',
            'outline_width': '0.2', 'size': '2.2',
        })
    raise ValueError('Only point, line or polygon vector layers are supported.')


def _metric_buffer_plan(layer, line_half_width_m):
    """Make a render-only buffer expression for any EPSG-tagged vector layer.

    Never mutates the layer CRS, provider, geometries or project CRS.
    For degree/foot/WebMercator layers uses a local WGS84 UTM buffer,
    converting the result back to its original layer CRS.
    """
    crs = layer.crs()
    if not crs.isValid():
        raise ValueError('The river layer has no valid CRS. Assign its *actual* source CRS first.')
    source_authid = (crs.authid() or '').upper()
    if not source_authid.startswith('EPSG:'):
        raise ValueError('The river layer needs an EPSG-identified CRS for automatic buffer conversion.')
    if not 0 < line_half_width_m <= 5000:
        raise ValueError('Water line half-width must be > 0 and <= 5000 metres.')

    # Web Mercator distances are distorted; do not treat them as physical metres.
    native_meters = (crs.mapUnits() == Qgis.DistanceUnit.Meters and
                     source_authid not in ('EPSG:3857', 'EPSG:3395'))
    if native_meters:
        return (metric_buffer_expression(source_authid, source_authid, line_half_width_m),
                source_authid)

    # Only the map rendering expression is projected. Source data stay untouched.
    try:
        to_wgs84 = QgsCoordinateTransform(
            crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance())
        extent = layer.extent()
        center = to_wgs84.transform(extent.center())
        lon, lat = float(center.x()), float(center.y())
        # Avoid pretending that one UTM zone is suitable for a huge/global layer.
        bounds = to_wgs84.transformBoundingBox(extent)
        if (not all(math.isfinite(x) for x in (
                bounds.xMinimum(), bounds.xMaximum(),
                bounds.yMinimum(), bounds.yMaximum())) or
                bounds.width() > 10 or bounds.height() > 9):
            raise ValueError(
                'This river dataset spans too large an area for one local UTM buffer. '
                'Use a regional subset or a dedicated metric projection.')
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('Could not inspect the layer CRS/extent to select a local UTM zone: '
                         + str(exc)) from exc
    target_authid = utm_for_location(lon, lat)
    return (metric_buffer_expression(source_authid, target_authid, line_half_width_m),
            target_authid)


def _water_symbol(layer, geom_type, theme, method, texture_opacity, water_scheme, line_half_width_m, match_colors=None):
    fill = _make_water_fill(theme, method, texture_opacity, water_scheme, match_colors)
    if geom_type == Qgis.GeometryType.Polygon:
        return fill, None
    if geom_type != Qgis.GeometryType.Line:
        raise ValueError('Gradient water styling supports polygons and lines only.')
    expr, metric_crs = _metric_buffer_plan(layer, line_half_width_m)
    generator = QgsGeometryGeneratorSymbolLayer.create({
        'geometryModifier': expr,
    })
    if generator is None:
        raise RuntimeError('Could not construct water-line geometry generator.')
    generator.setSymbolType(Qgis.SymbolType.Fill)
    if not generator.setSubSymbol(fill):
        raise RuntimeError('Could not attach the water fill to the line symbol.')
    # The metric fill may be <1 pixel at regional zoom; keep a thin, map-scale
    # independent centerline visible even where the gradient itself is subpixel.
    ink = match_colors['water'] if match_colors else water_colors(theme, water_scheme)['ink']
    background = (match_colors or {}).get('background','#F4F7F8')
    from .envirostyle.matching import contrast_ratio
    strokes=[generator]
    if contrast_ratio(ink,background) < 3.0:
        # Keep the chosen HEX untouched; add a legible casing instead of
        # silently recolouring the user's locked river colour.
        halo_color = ('#173B4B' if contrast_ratio('#173B4B',background)>=3.0
                      else '#FFFFFF')
        casing = QgsSimpleLineSymbolLayer.create({
            'line_color':halo_color,'line_width':'0.82','line_width_unit':'MM'})
        if casing is None:
            raise RuntimeError('Could not create an accessible water-line casing.')
        strokes.append(casing)
    centerline = QgsSimpleLineSymbolLayer.create({
        'line_color': ink, 'line_width': '0.46','line_width_unit': 'MM'})
    if centerline is None:
        raise RuntimeError('Could not construct water-line visible centerline.')
    strokes.append(centerline)
    return QgsLineSymbol(strokes), metric_crs


def _next_backup(manager):
    old = set(manager.styles())
    base = 'Before EnviroStyle'
    if base not in old:
        return base
    n = 2
    while f'{base} {n}' in old:
        n += 1
    return f'{base} {n}'


def _categories_renderer(layer, field, geom_type, theme):
    index = layer.fields().indexFromName(field)
    if index < 0:
        raise ValueError(f'Category field {field!r} does not exist on {layer.name()}.')
    values = list(layer.uniqueValues(index, 101))
    if len(values) > 100:
        raise ValueError('Over 100 unique categories. Choose a generalized land-use class field.')
    if not values:
        raise ValueError('The selected field has no unique values.')
    # Stable legend order regardless of provider order.
    values = sorted(values, key=lambda x: str(x).casefold())
    plan = plan_categories(values, theme)
    if len(plan['unknown']) == len(values):
        raise ValueError('No values match known land-use categories. No style applied; extend aliases first.')
    categories = []
    for entry in plan['entries']:
        label = str(entry['input']) if entry['input'] is not None else 'No data'
        if not entry['recognized']:
            label += ' (unmapped)'
        symbol = _build_symbol(geom_type, entry['hex'])
        if symbol is None:
            raise RuntimeError(f'Could not create QGIS symbol for category {label!r}.')
        categories.append(QgsRendererCategory(entry['input'], symbol, label))
    return QgsCategorizedSymbolRenderer(field, categories), plan['warnings']


def apply_style(layer, theme='quiet_context', mode='auto', category_field=None,
                water_method='shapeburst', water_scheme='adriatic',
                texture_opacity=0.30, line_half_width_m=25.0, backup=True,
                match_colors=None):
    """Apply a safe layer renderer. Changes *style only*, never underlying data.

    Raises before replacing the renderer if the context is unknown or invalid.
    Writes a named QGIS style backup unless ``backup=False``.
    """
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        raise ValueError('Select a valid vector layer.')
    get_theme(theme)  # fail on invalid theme before mutating anything
    if match_colors is not None:
        from .envirostyle.matching import clean_hex
        required = ('water','green','built','accent','background')
        if not isinstance(match_colors, dict) or any(k not in match_colors for k in required):
            raise ValueError('EnviroMatch requires five named HEX colours.')
        match_colors = {k: clean_hex(v) for k, v in match_colors.items() if k in required + ('roads',)}
        source_renderer = layer.renderer()
        if source_renderer is not None and not isinstance(source_renderer, QgsSingleSymbolRenderer):
            raise ValueError('EnviroMatch cannot replace classified or rule-based symbology. Use Auto Style to review categories.')
    if mode not in STYLE_MODES:
        raise ValueError(f'Invalid mode {mode!r}. Options: {list(STYLE_MODES)}')
    geom_type = QgsWkbTypes.geometryType(layer.wkbType())
    if geom_type not in (
        Qgis.GeometryType.Polygon, Qgis.GeometryType.Line, Qgis.GeometryType.Point
    ):
        raise ValueError('Unsupported geometry; use a point, line or polygon layer.')
    warnings = []
    buffer_crs = None
    if mode == 'auto':
        plan = suggest_style(layer.name(), (field.name() for field in layer.fields()))
        mode = plan['mode']
        category_field = category_field or plan['field']
        if mode == 'unknown':
            raise ValueError('Could not infer this layer context. Select a style explicitly.')
    if mode == 'categorized':
        if not category_field:
            raise ValueError('Select the attribute field containing land-use categories.')
        renderer, warnings = _categories_renderer(layer, category_field, geom_type, theme)
    else:
        if mode == 'water_gradient':
            symbol, buffer_crs = _water_symbol(
                layer, geom_type, theme, water_method, texture_opacity, water_scheme, line_half_width_m, match_colors
            )
        else:
            if mode == 'transport':
                if geom_type != Qgis.GeometryType.Line:
                    raise ValueError('Transport styling supports line layers only.')
                road_ink = (match_colors or {}).get('roads', '#C7C4BD')
                from .envirostyle.makeover import is_rail
                if is_rail(layer.name()):
                    symbol = rail_symbol(road_ink, (match_colors or {}).get('background', '#F6F5EE'))
                else:
                    symbol = _build_symbol(geom_type, road_ink)
            elif mode == 'water_flat':
                flat_pair = water_colors(theme, water_scheme)
                if match_colors:
                    flat_pair = {'ink': match_colors['water'], 'center': match_colors['water']}
                flat_color = flat_pair['ink'] if geom_type == Qgis.GeometryType.Line else flat_pair['center']
                symbol = _build_symbol(geom_type, flat_color)
            else:
                if mode == 'buildings':
                    role = 'base_buildings'
                elif mode == 'greenspace':
                    role = 'open_space'
                elif mode == 'site':
                    role = 'site'
                else:
                    role = suggest_style(layer.name())['role']
                    if not role:
                        raise ValueError('Could not determine which semantic role to style.')
                match = resolve_style(role.replace('_', ' '), theme)
                if not match['recognized'] and role in get_theme(theme)['colors']:
                    match['hex'] = get_theme(theme)['colors'][role]
                    match['recognized'] = True
                if not match['recognized']:
                    raise ValueError(f'Unrecognized role: {role}. Choose another style.')
                color = match['hex']
                if match_colors:
                    match_role = 'green' if role in ('open_space','parks','sports_grounds') else (
                        'built' if role in ('base_buildings','residential','industrial','commercial') else (
                        'accent' if role == 'site' else ('water' if role == 'water' else None)))
                    if match_role:
                        color = match_colors[match_role]
                symbol = _build_symbol(geom_type, color, site=(mode == 'site' or role == 'site'))
        if symbol is None:
            raise RuntimeError('Could not construct a QGIS symbol.')
        renderer = QgsSingleSymbolRenderer(symbol)
    saved_as = None
    if backup:
        manager = layer.styleManager()
        saved_as = _next_backup(manager)
        if not manager.addStyleFromLayer(saved_as):
            raise RuntimeError('Could not save previous style; refusing to overwrite the renderer.')
    layer.setRenderer(renderer)
    layer.triggerRepaint()
    return {'layer': layer.name(), 'mode': mode, 'theme': theme, 'backup': saved_as,
            'warnings': warnings, 'display_buffer_crs': buffer_crs}


def style_project(layers, theme='quiet_context', **kwargs):
    """Style only layers with reliable name/field hints; report skipped layers."""
    results = {'styled': [], 'skipped': [], 'errors': []}
    for layer in layers:
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            results['skipped'].append({'layer': layer.name(), 'reason': 'not a valid vector layer'})
            continue
        plan = suggest_style(layer.name(), [field.name() for field in layer.fields()])
        if plan['mode'] == 'unknown':
            results['skipped'].append({'layer': layer.name(), 'reason': plan['reason']})
            continue
        try:
            results['styled'].append(apply_style(layer, theme=theme, mode='auto', **kwargs))
        except Exception as exc:
            results['errors'].append({'layer': layer.name(), 'reason': str(exc)})
    return results
