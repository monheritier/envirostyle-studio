# Map accessibility: what EnviroStyle verifies

EnviroStyle does *preliminary* color and renderer checks, not accessibility certification.

| Source | Scope of check | Limits |
| --- | --- | --- |
| [WCAG 2.2 1.4.3](https://www.w3.org/TR/WCAG22/#contrast-minimum) | Text contrast 4.5:1 normal, 3:1 large | Applies only to relevant text with exceptions. |
| [WCAG 2.2 1.4.11](https://www.w3.org/TR/WCAG22/#non-text-contrast) | Essential graphics 3:1 | Context and exceptions must be reviewed. |
| [WCAG 2.2 1.4.1](https://www.w3.org/TR/WCAG22/#use-of-color) | Not color-only encoding | Must inspect patterns, symbols, labels and alternatives. |
| [GOV.UK Maps](https://brand.design-system.service.gov.uk/data/maps/) | Legend, alt text, data alternatives, map legibility | Public cartographic guidance; review map. |
| [AgID](https://www.agid.gov.it/it/linee-guida) / EN 301 549 | Applicable ICT accessibility requirements | No universal palette legality check. |

When a role is locked to a HEX, **Priorità leggibilità** does not alter it; instead the tool warns about the need for an outline or another alternative. When unlocked, the tool can propose a contrast-oriented color variant preserving approximate hue.

The embedded palette catalog has 20 design palettes reconstructed from photographed slides. These HEX codes are not necessarily exact original source colors. Most pale aquasplash water swatches have insufficient 3:1 flat-white contrast **if drawn alone as essential thin lines**, so use a thicker/darker casing or contrast variant before publication. Do not equate any fixed color with environmental measurements or regulatory thresholds.

## Novità 1.4: contorni e adiacenze reali

- **Varianti ad alto contrasto.** WCAG 1.4.11 riguarda il *bordo* degli oggetti grafici essenziali. Per questo le varianti `_hc` non scuriscono i riempimenti delle mappe di base: aggiungono un contorno dello stesso tono ad almeno 3:1 contro sfondo e riempimento. Il Passport conta come superato il controllo di un ruolo solo se il contorno raggiunge 3:1 su entrambi.
- **Adiacenze reali.** Le coppie di colori vengono confrontate solo dove le aree si toccano o si sovrappongono: categorie dello stesso layer (lunghezza del confine condiviso) e ruoli tra layer diversi. Per ogni coppia si prende la distanza Oklab minima tra visione tipica e simulazioni approssimate protan/deutan/tritan. Le soglie operative sono < 0,04 critico e < 0,08 da rivedere: sono scelte progettuali, non norme.
- I controlli restano **preliminari**: non vedono texture, trasparenze, etichette, scala di stampa e spessori effettivi.
