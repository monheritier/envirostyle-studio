# Qt6 compatibility patch — 1.0.2

QGIS Plugin Repository scanner (2026-12-08) reported **18 enum-scope issues** in version 1.0.1.

The patch modifies only `studio.py`, `qgis_adapter.py`, `makeover_adapter.py` and `raster_adapter.py` (plus release metadata/docs).

- Geometry: `QgsWkbTypes.PointGeometry` etc. -> `Qgis.GeometryType.Point` etc. (`Qgis.GeometryType` is available since QGIS 3.30).
- Raster interpolation: `Qgis.ShaderInterpolationMethod.Linear` for 3.38+; `QgsColorRampShader.Type.Interpolated` for 3.34/3.36.

This targets QGIS >= 3.34 through 4.x. The checker may recommend `QgsWkbTypes.GeometryType.PointGeometry`; the QGIS 4.4 Python API documents the current enum members as `Point`, `Line`, `Polygon`, so the modern `Qgis.GeometryType` namespace was used instead.

## Validation

- Python syntax compilation and pure Python unit tests.
- Static check for all 18 reported enum patterns.
- ZIP packaging and file parity verification.
- PyQGIS runtime tests in QGIS 3.34/3.44/4.4 **not available in this container**. The plugin remains experimental.

## Upload

For plugin ID 7381, submit the new ZIP as **Add version** (do not create a second plugin). On GitHub commit to the existing repository, tag v1.0.2, and attach the plugin ZIP to the release. Preserve the existing tags v1.0.0 and v1.0.1.
