# @monheritier/envirostyle-tokens

The EnviroStyle map palettes for the web: the same colours as the QGIS plugin
[EnviroStyle Studio](https://github.com/monheritier/envirostyle-studio), as design tokens.

Each palette sets six roles: `water`, `green`, `built`, `accent`, `background` and `roads`.
Each palette also has a high-contrast variant (`<id>_hc`) with 3:1 outlines.

These are **basemap design palettes**, not scientific scales or normative colours:
don't use them to encode measured values.

## Install

The package is on GitHub Packages. Add the scope to your project's `.npmrc`:

```
@monheritier:registry=https://npm.pkg.github.com
```

GitHub Packages asks for a token even for public packages: use a personal
access token with `read:packages` (`npm login --registry=https://npm.pkg.github.com`).

```
npm install @monheritier/envirostyle-tokens
```

## Use

```js
import { palette, palettes, collections } from '@monheritier/envirostyle-tokens';

const p = palette('es_litorale');
map.setPaintProperty('water', 'fill-color', p.colors.water);
```

| Path | Contents |
|---|---|
| `tokens.json` | Every palette in the W3C Design Tokens (DTCG) format |
| `css/all.css`, `css/<id>.css` | CSS custom properties, such as `--es-es-litorale-water` |
| `maplibre/<id>.json` | A MapLibre starter style (set your own tile source) |
| `legend/` | `envirostyle-legend.js` and `.css`: the legend that follows the zoom, fed by the plugin's web package |

## Build

The package is generated from the plugin's palette vocabulary. Don't edit `dist/`:

```
python scripts/build_token_package.py
```

Publishing runs from the `publish tokens` GitHub Action, on a published Release or by hand.

License: GPL-3.0-or-later, as the plugin.
