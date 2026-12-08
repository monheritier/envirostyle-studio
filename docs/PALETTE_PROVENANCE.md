# Palette provenance

## Public palettes (repository and plugin package)

All **10 public palettes** in `envirostyle_qgis/envirostyle/vocabulary.json` are original, reproducible and marked `rights_confirmed: true`. They are generated from documented Oklch rules in [`scripts/design_original_palettes.py`](../scripts/design_original_palettes.py), rather than copied from external images. Their suitability for a particular map still depends on the map design and cannot be inferred from the colour list alone.

| ID | Name | Sectors |
|---|---|---|
| `es_litorale` | Litorale | water_resources, tourism, landscape |
| `es_pietra_calcarea` | Pietra calcarea | heritage, architecture, culture |
| `es_uliveto` | Uliveto | agriculture, landscape, environment |
| `es_delta` | Delta | environment, water_resources |
| `es_nebbia_urbana` | Nebbia urbana | urban_planning, land_use, civic_services, demographics |
| `es_reti` | Reti e mobilità | infrastructure, urban_planning |
| `es_inchiostro` | Inchiostro | urban_planning, infrastructure, civic_services |
| `es_sicura` | Sicura per tutti | civic_services, demographics, urban_planning |
| `es_base_rischio` | Base per il rischio | environment, civic_services |
| `es_notte` | Notte | infrastructure, tourism, urban_planning |

## Reproducibility and contrast

The generator validates its own declared design constraints. See [`PALETTE_AUDIT.md`](PALETTE_AUDIT.md) for contrast numbers and indicative colour-vision checks. Eight of the ten palettes require their high-contrast variants for essential line work. No palette is an automatic accessibility certification.

## Non-public review palettes

Twenty previous experimental palettes were reconstructed from photographs, screenshots or third-party visual references. Their rights are not confirmed, and **none is included in this repository or QGIS plugin ZIP**. A local private review pack, if retained by an author, should remain untracked and unpublished until provenance and redistribution rights are verified.

The plugin packager checks `rights_confirmed: true` for every public palette.
