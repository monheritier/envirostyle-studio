"""Non-destructive, colour-only PyQGIS categorized/graduated restyling.

Does not alter classification fields, category values, bounds, visibility,
geometry or feature attributes. Unsupported/data-defined symbol layers are
skipped. Renderers are edited ONLY on caller-supplied layer clones.
"""
from qgis.PyQt.QtGui import QColor
from qgis.core import QgsCategorizedSymbolRenderer
try:
    from qgis.core import QgsGraduatedSymbolRenderer
except ImportError:  # unit-test stubs
    QgsGraduatedSymbolRenderer = type('GraduatedUnavailable', (), {})
try:
    from qgis.core import QgsRuleBasedRenderer
except ImportError:  # older/mock environments
    QgsRuleBasedRenderer = type('RuleUnavailable', (), {})
from .envirostyle.thematic import class_colors, check_invariants, numeric_break_colors


def kind(renderer):
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        return 'categorized'
    if isinstance(renderer, QgsGraduatedSymbolRenderer):
        return 'graduated'
    if isinstance(renderer, QgsRuleBasedRenderer):
        return 'rule_based'
    return None


def _rules(renderer):
    root = renderer.rootRule()
    def walk(rule):
        for child in rule.children():
            yield child
            yield from walk(child)
    return list(walk(root))


def definitions(renderer):
    typ = kind(renderer)
    if typ == 'categorized':
        return [(repr(c.value()), str(c.label()),
                 bool(c.renderState()) if hasattr(c,'renderState') else None)
                for c in renderer.categories()]
    if typ == 'graduated':
        return [(float(r.lowerValue()),float(r.upperValue()), str(r.label()),
                 bool(r.renderState()) if hasattr(r,'renderState') else None)
                for r in renderer.ranges()]
    if typ == 'rule_based':
        return [(str(rule.label()), str(rule.filterExpression()),
                 bool(rule.active()), bool(rule.symbol()),
                 len(rule.children()),str(rule.minimumScale()),
                 str(rule.maximumScale()),str(rule.isElse()),
                 str(rule.ruleKey())) for rule in _rules(renderer)]
    raise ValueError('Not a supported thematic renderer.')


def _symbols(renderer):
    typ = kind(renderer)
    classes = renderer.categories() if typ == 'categorized' else (renderer.ranges() if typ == 'graduated' else _rules(renderer))
    if not classes or len(classes)>32:
        raise ValueError('Supported: 1 to 32 classes.')
    for entry in classes:
        symbol = entry.symbol()
        if symbol is None:
            if typ == 'rule_based':
                continue  # parent/group rules may intentionally have no symbol
            raise ValueError('Missing category symbol.')
        if hasattr(symbol,'hasDataDefinedProperties') and symbol.hasDataDefinedProperties():
            raise ValueError('Data-defined symbol properties: leave original style unchanged.')
    return classes


def recolor_clone(clone, preset):
    """Caller owns CLONE; source layer is never passed in application flow."""
    renderer = clone.renderer()
    typ = kind(renderer)
    if not typ:
        raise ValueError('Only categorized and graduated vector renderers supported.')
    before = definitions(renderer)
    classes = _symbols(renderer)
    if typ == 'rule_based':
        leaves = [r for r in classes if r.symbol() is not None]
        if not leaves:
            raise ValueError('No symbol-bearing rules.')
        selected = class_colors(preset, len(leaves), kind='categorized')
        for rule, hex_code in zip(leaves,selected):
            symbol = rule.symbol().clone()
            symbol.setColor(QColor(hex_code))
            rule.setSymbol(symbol)
        check_invariants(before,definitions(renderer))
        clone.triggerRepaint()
        return {'type':'rule_based','colors':selected,'class_count':len(leaves),
                'warning':'Filtri e regole inalterati; verificare la legenda.',
                'original_classifications':before}
    divergent = False
    if typ == 'graduated':
        lower = min(float(r.lowerValue()) for r in classes)
        upper = max(float(r.upperValue()) for r in classes)
        divergent = lower < 0 < upper
    if typ == 'graduated':
        midpoints=[(float(r.lowerValue())+float(r.upperValue()))/2 for r in classes]
        selected = numeric_break_colors(preset, midpoints)
    else:
        selected = class_colors(preset, len(classes), kind=typ, divergent=divergent)
    for i, (entry, hex_code) in enumerate(zip(classes, selected)):
        new_symbol = entry.symbol().clone()
        new_symbol.setColor(QColor(hex_code))
        ok = (renderer.updateCategorySymbol(i,new_symbol) if typ == 'categorized'
              else renderer.updateRangeSymbol(i,new_symbol))
        if ok is False:
            raise RuntimeError(f'Failed to update class symbol {i}.')
    check_invariants(before, definitions(renderer))
    clone.triggerRepaint()
    return {'type':typ, 'colors':selected, 'class_count':len(classes),
            'divergent_if_crosses_zero':divergent,
            'warning':('Solo colori aggiornati; controllare separabilita, bordi e leggenda. '
                'La palette non rappresenta una validazione scientifica.'),
            'original_classifications':before}
