# Layer Doctor — EnviroStyle Studio

Open **Plugins › EnviroStyle › Layer Doctor**, or **All features › Checks › Layer Doctor** in the Studio. It is a section of the Studio window: pick the layer, press **Analyse layer**, then **Repair layer**.

- **Missing values are rebuilt** from the layer itself, each with a confidence level (high / medium / low): geometric measures (area, length, perimeter, coordinates, in any unit the column already uses); values determined by another field (e.g. municipality code → name); the next number for identifiers (12, 13… or P-001, P-002…); the most frequent value or distance-weighted mean of touching / nearest features. Values with no evidence stay empty and are listed: nothing is invented.
- **Geometries are repaired**: invalid geometries made valid (same type kept), line ends within the tolerance reconnected, zero-length lines and exact duplicates (same geometry and attributes) removed.
- **One click, safe**: a GeoPackage backup of the whole layer is written first, then all fixes are applied and saved. **Undo repair** puts back values, geometries and removed features. Before repairing you are always asked how: **fix the layer** itself, or create a repaired GeoPackage copy (saved next to the original file when possible) that **replaces the layer in the project** with the same name, style, labels and position, or is added alongside. Read-only sources (WFS, CSV, zipped files…) offer only the copy. With a copy the original file is never touched; **Undo repair** puts the original back.

Polygon holes, nearby points and missing CRS are listed as notes to check by hand: they are often intentional.

## How values are rebuilt

| Method | When it is used | Confidence |
|---|---|---|
| Geometry | the column holds a constant ratio to area, length, perimeter or a coordinate on ≥ 90 % of known rows (or, if empty, its name says area/length/perimeter/x/y) | high (medium from name only) |
| Field dependency | another field always maps to one value of this field, with repeated evidence | high (medium if seen once) |
| Sequence | unique identifier column (name like id, cod, num…) | high |
| Neighbours | categories: most frequent value of touching / nearest features; numbers: inverse-distance mean | medium if neighbours agree, else low |

Untick **Include low-confidence estimates** to keep only high and medium values. Values filled from other filled values are always low.

## Limits

Up to 50,000 features per layer. Line reconnection needs a valid CRS and a geographically local layer. Backups are kept in the QGIS profile folder `envirostyle/layer_doctor_backups`.
