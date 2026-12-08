# EnviroStyle Studio 1.0.0 consolidata - pubblicazione GitHub

Questa 1.0.0 incorpora il lavoro inizialmente preparato nella 1.1.0.
**USALA COME 1.0.0 SOLO SE LA 1.0.0 NON E' GIA' STATA PUBBLICATA/TAGGATA.**
Se la 1.0.0 e' gia' online, mantieni quella versione e pubblica il codice con numero superiore (1.1.0).

## Prima pubblicazione (repository GitHub ancora vuoto)

1. Crea su GitHub un repository pubblico `monheritier/envirostyle-studio` vuoto,
   senza README / .gitignore / LICENSE auto-generati. Abilita Issues.
2. Estrai lo ZIP sorgente. In PowerShell, entra nella cartella estratta `envirostyle-studio`.
3. Esegui:

```powershell
cd .\envirostyle-studio
git init -b main
git add -A
git commit -m "Release 1.0.0: EnviroStyle Studio consolidated"
git remote add origin https://github.com/monheritier/envirostyle-studio.git
git push -u origin main
git tag -a v1.0.0 -m "EnviroStyle Studio 1.0.0 experimental"
git push origin v1.0.0
```

4. Su GitHub controlla che README, sorgenti, license, Issues e i workflow Actions
   siano pubblici e funzionanti. Non caricare lo ZIP di distribuzione dentro il repository.
5. Carica lo ZIP separato del plugin nell'area upload di https://plugins.qgis.org/.
   Verifica che il campo versione sia `1.0.0` e che la release sia Experimental.

## Repository GitHub gia' esistente

NON eseguire `git init` o forzare i tag in una copia che contiene gia' storia.
Scarica l'ultima versione con `git clone`, copia i contenuti dello ZIP sorgente
senza cancellare la cartella `.git` locale; poi esegui:

```powershell
git status
git add -A
git diff --cached --stat
git commit -m "Consolidate EnviroStyle cartographic improvements"
git push origin main
```

Se il tag `v1.0.0` e' gia' presente online, non sostituirlo: il nuovo plugin deve
avere una **versione maggiore** di quella gia' pubblicata (ad esempio `1.1.0`).

## Controlli

```powershell
python -m pip install pytest
python -m pytest -q tests/test_pure.py
python scripts/package_plugin.py
git status
```

I test PyQGIS si eseguono con il Python installato con QGIS, non nel Python generico.
La validazione desktop della versione 1.0.0 su QGIS 3.44 e 4.4 non e' stata
eseguita nell'ambiente di preparazione. Verifica prima di deselezionare Experimental.


## Aggiornamento lingua v1.0.1

**Non ricreare il repository e non sovrascrivere il tag v1.0.0.** Estrai i sorgenti della patch v1.0.1 nella tua cartella Git (senza cancellare `.git`), poi esegui:

```powershell
git status
git add -A
git commit -m "Release 1.0.1: English and Italian interface"
git push origin main
git tag -a v1.0.1 -m "EnviroStyle Studio 1.0.1 language support"
git push origin v1.0.1
```

Su GitHub crea una nuova release per `v1.0.1` e allega lo ZIP plugin `envirostyle_qgis-1.0.1.zip`. Se hai pubblicato v1.0.0 nel repository plugin QGIS, carica **v1.0.1 come nuova versione** e non sostituire la 1.0.0.
