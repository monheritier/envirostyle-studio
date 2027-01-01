# EnviroStyle Studio 1.1.0 — The assistant that reads your map

For QGIS 3.34 and later, including QGIS 4. If you come from 1.0.8 on
plugins.qgis.org, you also get everything listed in the 1.0.9 notes.

## New: the EnviroStyle assistant

- **It reads your layers.** Our own small model looks at names, fields and
  values, and recognises what each layer is about and what the map is for.
  Suggested colours, analyses and the atlas start from there.
- **It is optional and works on your computer.** Turn it on from the
  *Assistant* button: one 5.5 MB file, checked before use. No data is sent.
- **How good it is:** right for 87% of 400 real titles and file names it had
  never seen, labelled by hand. It can be wrong: when it is not sure the rules
  decide, and you can correct it.
- **It learns from your corrections, on your computer.** Every lesson and every
  remembered preference is a line you can read, switch off or forget.
- **Ask EnviroStyle:** a question opens the right page of the guide; a request
  such as "rivers more visible" becomes a proposal to accept or refuse.

## New tools

- **Analyses:** building density, age of the buildings, green and water,
  mobility, urban potential. One subject in colour over a grey map. Write what
  does not add up and the preview is corrected; one undo restores everything.
- **ArchiMap atlas:** sheets proposed from the whole map, each with its reason.
  Tick, reorder and edit them; A3, A4 or 16:9; one PDF or an editable layout.
- **Describe the map:** ordinary words in six languages choose among the
  designed palettes.
- **Grigio bugiardo, a palette of greys:** stone greys and one ember orange; the
  water is an exact grey that looks bluish next to the warm tones.
- **27 more symbols and two palettes:** motorways, trunk, provincial, local and
  dirt roads, tram, metro, bus and ferry lines, stops, stations, schools, lakes,
  fields, parcels and more, suggested from the layer name. Schools, stops, car
  parks, hospitals, stations and monuments have a real icon.
- **Geology, landslides, floods, civil protection:** 25 signs, most of
  them missing in QGIS: faults with their teeth, strike and dip that
  turns with its field, scarps, levees, boreholes, burnt areas, emergency areas.
  Geological ages take the official colours of the international chart.
- **Farms and archaeology:** 30 more signs, from vineyards and dry stone walls
  to excavation limits and pottery scatters. Crops, soil capability classes,
  archaeological periods, sites and potential are recognised from the table.
- **Ecology and sea:** 41 more signs, from ecological corridors and camera traps to
  sea marks, seagrass and submarine cables. Habitats, Red List categories, seabed,
  bathing water and marine reserve zones are recognised from the table. Not for
  navigation.
- **The assistant proposes signs too:** on 172 real titles never seen before, the word
  lists alone found 68% of the signs, lists and assistant together 81%. Always check.
- **Import SVG:** your own icons become point symbols and follow the palette.
- **Town planning and tourism:** 38 more signs, from building lines and view cones to ski
  runs, wine routes and spas. German and French plan zones, constraints, ski run and trail
  difficulty and tourist accommodation are recognised from the table.
- **Your opinion:** a vote and a comment, sent with your own e-mail program.
  Nothing leaves until you press Send.

## Easier to use

- Three steps, map first: Style, Check, Publish, with a guide shown on the real
  controls.
- Before and after under one slider, for the whole map and for one layer.
- Problems are solved where you read them, with a suggested colour and an undo.
- Map and legend, or the legend alone, in one tool.
- After the update, a page of the guide shows once what is new and where it is.

## Fixed

- The map and legend sheet, the atlas and the road styles failed on QGIS 3.34.
- The Studio froze on layers with a very long text in a field.
- Railways exported from OpenStreetMap were styled as tracks or cycleways.
- Lines named after a colour ("Green Line") were taken for parks.
- Points with a "confidence" field were mistaken for a value map.

The full list is in the [changelog](https://github.com/monheritier/envirostyle-studio/blob/main/CHANGELOG.md).
