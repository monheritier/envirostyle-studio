# Verifica delle palette · vocabulary.json

Contrasto con lo sfondo (soglia 3:1 per i ruoli che diventano linee o simboli: strade, acqua, accento), distanza minima tra superfici in Oklab nel caso peggiore tra visione tipica e protanopia, deuteranopia, tritanopia simulate (sotto 0,04 si confondono, sotto 0,08 servono bordi), variante ad alto contrasto.

| Palette | Strade | Acqua | Accento | Edificato | Verde | Superfici più vicine | Strade in alto contrasto | Verdetto |
|---|---|---|---|---|---|---|---|---|
| Litorale | 3,96 ✓ | 1,69 ✗ | 3,05 ✓ | 1,14 | 1,54 | verde/acqua 0,080 (protan) | #7F7A71 (3,96) | Pronta con alto contrasto attivo |
| Pietra calcarea | 3,93 ✓ | 2,09 ✗ | 3,78 ✓ | 1,16 | 1,59 | edificato/verde 0,098 (protan) | #807972 (3,93) | Pronta con alto contrasto attivo |
| Uliveto | 3,94 ✓ | 1,95 ✗ | 4,18 ✓ | 1,14 | 1,70 | verde/acqua 0,060 (protan) | #817972 (3,94) | Pronta con alto contrasto attivo |
| Delta | 3,97 ✓ | 2,61 ✗ | 3,56 ✓ | 1,12 | 1,67 | accento/acqua 0,057 (deutan) | #7D7A71 (3,97) | Pronta con alto contrasto attivo |
| Nebbia urbana | 3,90 ✓ | 2,15 ✗ | 4,45 ✓ | 1,17 | 1,45 | edificato/verde 0,078 (protan) | #817972 (3,90) | Pronta con alto contrasto attivo |
| Reti e mobilità | 3,98 ✓ | 1,76 ✗ | 3,39 ✓ | 1,18 | 1,54 | verde/acqua 0,079 (tritan) | #747B83 (3,98) | Pronta con alto contrasto attivo |
| Inchiostro | 5,72 ✓ | 3,15 ✓ | 6,16 ✓ | 1,61 | 1,15 | edificato/verde 0,105 (deutan) | #67635C (5,72) | Pronta così |
| Sicura per tutti | 4,39 ✓ | 3,38 ✓ | 7,30 ✓ | 1,77 | 1,34 | edificato/verde 0,084 (tritan) | #7A736E (4,39) | Pronta così |
| Base per il rischio | 3,97 ✓ | 1,61 ✗ | 5,13 ✓ | 1,36 | 1,11 | edificato/acqua 0,047 (protan) | #777B7F (3,97) | Pronta con alto contrasto attivo |
| Notte | 8,64 ✓ | 1,23 ✗ | 9,81 ✓ | 2,44 | 1,70 | verde/acqua 0,073 (tritan) | #B0B8C1 (8,64) | Pronta con alto contrasto attivo |

## Riepilogo

- Pronta con alto contrasto attivo: 8
- Pronta così: 2
