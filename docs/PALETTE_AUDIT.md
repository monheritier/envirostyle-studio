# Verifica delle palette · vocabulary.json

Contrasto con lo sfondo (soglia 3:1 per i ruoli che diventano linee o simboli: strade, acqua, accento), distanza minima tra superfici in Oklab nel caso peggiore tra visione tipica e protanopia, deuteranopia, tritanopia simulate (sotto 0,04 si confondono, sotto 0,08 servono bordi), variante ad alto contrasto.

| Palette | Strade | Acqua | Accento | Edificato | Verde | Superfici più vicine | Strade in alto contrasto | Verdetto |
|---|---|---|---|---|---|---|---|---|
| Litorale | 3,96 ✓ | 1,69 ✗ | 3,05 ✓ | 1,14 | 1,54 | verde/acqua 0,080 (protan) | #7F7A71 (3,96) | Pronta con alto contrasto attivo |
| Pietra calcarea | 4,47 ✓ | 3,01 ✓ | 4,01 ✓ | 1,42 | 1,95 | edificato/verde 0,092 (protan) | #806959 (4,47) | Pronta così |
| Uliveto | 4,61 ✓ | 2,50 ✗ | 4,43 ✓ | 1,19 | 2,70 | verde/acqua 0,075 (tritan) | #55764A (4,61) | Pronta con alto contrasto attivo |
| Delta | 4,24 ✓ | 2,91 ✗ | 4,21 ✓ | 1,16 | 2,10 | accento/acqua 0,066 (deutan) | #647B79 (4,24) | Pronta con alto contrasto attivo |
| Nebbia urbana | 5,11 ✓ | 3,11 ✓ | 4,97 ✓ | 1,54 | 1,75 | edificato/verde 0,044 (protan) | #536B7D (5,11) | Pronta con alto contrasto attivo |
| Reti e mobilità | 6,60 ✓ | 2,92 ✗ | 2,41 ✗ | 1,37 | 1,26 | edificato/verde 0,040 (tritan) | #4A596A (6,60) | Pronta con alto contrasto attivo |
| Inchiostro | 5,72 ✓ | 3,15 ✓ | 6,16 ✓ | 1,61 | 1,15 | edificato/verde 0,105 (deutan) | #67635C (5,72) | Pronta così |
| Sicura per tutti | 5,01 ✓ | 4,58 ✓ | 7,42 ✓ | 1,98 | 1,29 | accento/acqua 0,100 (deutan) | #676E6A (5,01) | Pronta così |
| Base per il rischio | 3,97 ✓ | 1,61 ✗ | 5,13 ✓ | 1,36 | 1,11 | edificato/acqua 0,047 (protan) | #777B7F (3,97) | Pronta con alto contrasto attivo |
| Notte | 8,64 ✓ | 1,23 ✗ | 9,81 ✓ | 2,44 | 1,70 | verde/acqua 0,073 (tritan) | #B0B8C1 (8,64) | Pronta con alto contrasto attivo |
| Carta e corallo | 3,69 ✓ | 2,10 ✗ | 3,93 ✓ | 1,74 | 1,29 | edificato/acqua 0,048 (protan) | #827775 (3,69) | Pronta con alto contrasto attivo |
| Salvia e lavanda | 3,94 ✓ | 2,23 ✗ | 8,32 ✓ | 1,37 | 1,73 | edificato/verde 0,080 (tritan) | #7A7982 (3,94) | Pronta con alto contrasto attivo |
| Grigio bugiardo | 5,85 ✓ | 2,36 ✗ | 3,32 ✓ | 1,28 | 1,57 | edificato/verde 0,057 (protan) | #635851 (5,85) | Pronta con alto contrasto attivo |
| Aqua 2027 · Costiera | 1,91 ✗ | 1,39 ✗ | 2,25 ✗ | 1,11 | 1,23 | edificato/verde 0,035 (tritan) | #829393 (3,08) | Da rivedere: due superfici si confondono |
| Aqua 2027 · Urbana | 5,90 ✓ | 2,65 ✗ | 4,46 ✓ | 1,60 | 2,16 | verde/acqua 0,056 (tritan) | #2F6667 (5,90) | Pronta con alto contrasto attivo |
| Aqua 2027 · Alto contrasto | 11,80 ✓ | 5,48 ✓ | 6,93 ✓ | 2,30 | 3,53 | verde/acqua 0,098 (tritan) | #023E3F (11,80) | Pronta così |
| Italia | 5,12 ✓ | 2,09 ✗ | 4,32 ✓ | 1,26 | 3,23 | accento/verde 0,043 (deutan) | #70685C (5,12) | Pronta con alto contrasto attivo |
| Francia | 5,49 ✓ | 3,08 ✓ | 4,23 ✓ | 1,40 | 1,68 | edificato/verde 0,063 (tritan) | #5C646F (5,49) | Pronta con alto contrasto attivo |
| Germania | 8,04 ✓ | 2,34 ✗ | 4,06 ✓ | 1,34 | 1,99 | verde/acqua 0,060 (tritan) | #4A4842 (8,04) | Pronta con alto contrasto attivo |
| Spagna | 5,23 ✓ | 2,09 ✗ | 5,19 ✓ | 1,43 | 1,99 | verde/acqua 0,087 (protan) | #6A6350 (5,23) | Pronta con alto contrasto attivo |
| Portogallo | 5,81 ✓ | 1,75 ✗ | 4,12 ✓ | 1,36 | 2,47 | edificato/acqua 0,066 (protan) | #4F606D (5,81) | Pronta con alto contrasto attivo |
| Austria | 5,14 ✓ | 2,30 ✗ | 4,29 ✓ | 1,31 | 1,69 | edificato/verde 0,062 (protan) | #746564 (5,14) | Pronta con alto contrasto attivo |
| Grecia | 5,75 ✓ | 2,57 ✗ | 5,79 ✓ | 1,20 | 1,91 | edificato/verde 0,144 (tritan) | #59656E (5,75) | Pronta con alto contrasto attivo |
| Paesi Bassi | 5,47 ✓ | 3,30 ✓ | 4,17 ✓ | 1,50 | 2,33 | verde/acqua 0,098 (tritan) | #735E56 (5,47) | Pronta così |
| Svezia | 5,08 ✓ | 2,63 ✗ | 3,11 ✓ | 1,27 | 1,91 | verde/acqua 0,088 (tritan) | #6B695C (5,08) | Pronta con alto contrasto attivo |
| Irlanda | 4,58 ✓ | 1,68 ✗ | 3,48 ✓ | 1,22 | 2,01 | verde/acqua 0,070 (tritan) | #756E62 (4,58) | Pronta con alto contrasto attivo |
| Abetaia | 5,33 ✓ | 2,50 ✗ | 6,42 ✓ | 1,28 | 3,15 | verde/acqua 0,066 (tritan) | #586761 (5,33) | Pronta con alto contrasto attivo |
| Orto di settembre | 5,41 ✓ | 1,68 ✗ | 4,05 ✓ | 1,27 | 2,31 | verde/acqua 0,094 (tritan) | #735E55 (5,41) | Pronta con alto contrasto attivo |
| Porto all’imbrunire | 8,79 ✓ | 4,12 ✓ | 3,46 ✓ | 1,44 | 1,86 | edificato/verde 0,063 (protan) | #2A4051 (8,79) | Pronta con alto contrasto attivo |
| Agrumeto | 5,28 ✓ | 2,16 ✗ | 3,30 ✓ | 1,22 | 1,52 | edificato/verde 0,056 (protan) | #6F685C (5,28) | Pronta con alto contrasto attivo |
| Glicine | 5,41 ✓ | 2,38 ✗ | 6,14 ✓ | 1,39 | 1,43 | edificato/verde 0,058 (tritan) | #63626E (5,41) | Pronta con alto contrasto attivo |
| Carta d’archivio | 8,40 ✓ | 2,55 ✗ | 3,75 ✓ | 1,35 | 2,00 | verde/acqua 0,071 (tritan) | #543C2F (8,40) | Pronta con alto contrasto attivo |
| Vigna d’autunno | 8,09 ✓ | 2,09 ✗ | 3,32 ✓ | 1,48 | 2,27 | accento/verde 0,082 (deutan) | #603E35 (8,09) | Pronta con alto contrasto attivo |

## Riepilogo

- Da rivedere: due superfici si confondono: 1
- Pronta con alto contrasto attivo: 27
- Pronta così: 5
