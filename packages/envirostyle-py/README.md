# envirostyle

The cartographic design core of [EnviroStyle Studio](https://github.com/monheritier/envirostyle-studio),
the QGIS plugin, as a plain Python library. It has no dependencies and does not need QGIS.

- **Map palettes**: original palettes with six roles (`water`, `green`, `built`, `accent`, `background`, `roads`), each with a high-contrast variant.
- **Colour science**: Oklch conversion, contrast ratio, and distances under simulated protanopia, deuteranopia and tritanopia.
- **Planning**: role detection from layer names and fields, and makeover plans that keep classified and quantitative maps unchanged.
- **Design tokens**: DTCG JSON, CSS, SLD, MapLibre and GPL.
- **Assistant**: the EnviroStyle Assistant model code. The model file is published separately.

```
pip install envirostyle
```

```python
import envirostyle as es

p = es.get_design_palette('es_litorale')
print(p['map_roles']['water'])                       # '#82CCD5'
print(es.contrast_ratio('#7F7A71', '#FAF6EE'))       # roads on background
print(es.suggest_style('Fiumi_principali', ['nome'])['role'])

from envirostyle.tokens import to_css
print(to_css(p))
```

These are basemap design palettes, not scientific scales or normative colours.

License: GPL-3.0-or-later.
