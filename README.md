# Favourites Manager (plugin.program.favourites.manager)

**Add-on Kodi in Python che tiene i preferiti in cartelle e sottocartelle.**

Versione 2.0.0~beta1, per Kodi 21 (Omega) e 22 (Piers) con un solo pacchetto. Licenza GPL v3 o successiva ([src/LICENSE](src/LICENSE)). Autore: CrAcK75. Il progetto non è .NET: gli strumenti di sviluppo sono in Python (ruff, pyright, pytest). Dipende solo da `xbmc.python` 3.0.1.

## Funzioni

- **Cartelle** e sottocartelle, ciascuna con icona, sfondo, colore, descrizione e ordinamento manuale o alfabetico.
- **Preferiti** di ogni tipo: video, musica, immagini, cartelle di add-on, canali TV, script, app Android.
- **Menu contestuale** di Kodi "Aggiungi a Favourites Manager", con scelta (o creazione) della cartella.
- **Menu di cartelle e preferiti**: rinomina, sposta, copia, su, giù, posizione, aspetto, ordinamento, elimina.
- **Preferiti di Kodi**: elenco, copia e spostamento nelle cartelle dell'add-on.
- **Widget**: ogni cartella si può usare come widget della skin.
- **Importazione** dei dati di Super Favourites.

## Architettura

Il codice è in `src/resources/lib/favmanager/`. Ogni strato usa solo quelli sopra di lui (vedi [AGENTS.md](AGENTS.md)).

| Strato | Contenuto |
|---|---|
| `core` | errori previsti |
| `model` | elementi, cartelle e il loro ordine (puro) |
| `formats` | comandi di Kodi e dati di altri programmi (puro) |
| `storage` | file della libreria e delle immagini (puro, solo libreria standard) |
| `kodi` | l'unico strato, con `features` e i punti d'ingresso, che importa `xbmc*` |
| `features` | pagine e comandi dell'add-on |
| `main.py` | tabella delle rotte; `src/default.py` e `src/context.py` sono i punti d'ingresso di Kodi |

## Rotte

Gli URL iniziano con `plugin://plugin.program.favourites.manager`. Le prime tre sono **stabili**: le skin degli utenti le salvano nei widget, quindi non vanno mai rinominate.

| Rotta | Scopo |
|---|---|
| **`/`** | **cartella principale** |
| **`/folder/<item_id>`** | **contenuto di una cartella** |
| **`/open/<item_id>`** | **apre un preferito** |
| `/settings` | apre le impostazioni |
| `/new/<item_id>` | nuova cartella dentro la cartella |
| `/rename/<item_id>` | rinomina |
| `/move/<item_id>`, `/copy/<item_id>` | sposta o copia in un'altra cartella |
| `/up/<item_id>`, `/down/<item_id>` | sposta su o giù di un posto |
| `/position/<item_id>` | sceglie la posizione |
| `/sort/<item_id>` | ordinamento del contenuto di una cartella |
| `/appearance/<item_id>` | icona, sfondo, colore, descrizione |
| `/delete/<item_id>` | elimina, dopo conferma |
| `/kodi` | elenco dei preferiti di Kodi |
| `/kodi/open`, `/kodi/copy`, `/kodi/move` | apre, copia o sposta un preferito di Kodi (parametro `command`) |
| `/import` | importa i dati di Super Favourites |

## Archivio dei dati

Cartella: `special://profile/addon_data/plugin.program.favourites.manager/`.

| File | Contenuto |
|---|---|
| `library.json` | cartelle e preferiti |
| `library.bak.json` | stato precedente all'ultima modifica |
| `library.damaged.json` | ultimo `library.json` illeggibile, conservato per il recupero |
| `library.lock` | blocco fra gli script che Kodi esegue insieme (attesa massima 10 secondi) |
| `images/` | immagini copiate, con nome `<sha256>.<estensione>` |

`library.json` è JSON UTF-8: `{"schema": 1, "items": [...]}`. Ogni elemento ha `id`, `kind`, `parent` e `stamps` (istante dell'ultima modifica di ogni campo); gli altri campi compaiono solo se diversi dal predefinito. La cartella principale ha id `root`.

- Ogni scrittura sostituisce il file in un solo passo.
- Se `library.json` è danneggiato si usa la copia di sicurezza; se sono illeggibili entrambi non si scrive nulla.
- Un file con `schema` più nuovo non viene mai sovrascritto.
- Le immagini ammesse sono png, jpg, jpeg, gif, webp e bmp, fino a 10 MiB. Quelle già presenti su ogni dispositivo (rete, add-on, skin, risorse di Kodi) restano riferimenti.

## Importazione da Super Favourites

Si avvia dalle impostazioni. La cartella predefinita è quella del profilo di Super Favourites; in alternativa se ne sceglie un'altra. I vecchi dati vengono solo letti.

- **Si importano**: cartelle e sottocartelle, preferiti, ordine, icona, sfondo, colore, descrizione, ordinamento alfabetico; i collegamenti alle cartelle importate vengono convertiti.
- **Non si importano**: le voci che richiedono il vecchio add-on (per esempio le ricerche), i file `favourites.xml` danneggiati, le password. L'elenco di ciò che resta fuori viene mostrato a fine importazione.
- **Password**: le cartelle protette vengono importate senza protezione, dopo una conferma esplicita.
- **Ripetizione**: gli identificativi dipendono da percorso e comando, quindi una seconda importazione non duplica nulla.

## Impostazioni

| Impostazione | Predefinito | Effetto |
|---|---|---|
| Mostra i comandi in fondo agli elenchi (`show_commands`) | attiva | Nuova cartella, Preferiti di Kodi e Impostazioni; mai nei widget |
| Importa da Super Favourites | | avvia l'importazione |

## Sviluppo

```powershell
py -3.15 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
py -3.8 -m venv .venv\py38
.venv\py38\Scripts\python -m pip install -r requirements-dev.txt
```

```powershell
.venv\Scripts\python -m ruff check src tests tools
.venv\Scripts\python -m ruff format --check src tests tools
.venv\Scripts\python -m pyright
.venv\Scripts\python -m pytest -q
.venv\py38\Scripts\python -m pytest -q
```

Il pacchetto installabile si crea in `dist` con:

```powershell
.venv\Scripts\python tools\build.py --zip
```

Il progetto Visual Studio è `src/plugin.program.favourites.manager.pyproj`: elenca tutti i file di `src/` e si apre dalla solution `WLTV.Kodi.slnx` della cartella superiore, che raccoglie gli add-on Kodi e non fa parte del repository. Il menu del progetto > Python > *Build addon zip* crea lo stesso pacchetto.

`tools\build.py --deploy` sostituisce l'add-on nella cartella di Kodi: va eseguito solo quando serve. Le prove da fare in Kodi sono in [docs/PROVE-MANUALI.md](docs/PROVE-MANUALI.md).

## Limiti noti

- Un preferito di un add-on assente non si apre e l'add-on lo segnala.
- I percorsi locali valgono solo sul dispositivo di origine.
- I widget si aggiornano quando la skin li ricarica.
- Due preferiti di Kodi con la stessa destinazione si copiano ma non si tolgono da Kodi.

## Prossimi passi

Backup e trasporti remoti, poi sincronizzazione fra dispositivi.
