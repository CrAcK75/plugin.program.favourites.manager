# Favourites Manager (plugin.program.favourites.manager)

**Add-on Kodi in Python che tiene i preferiti in cartelle e sottocartelle.**

Versione 2.0.0~beta6, per Kodi 21 (Omega) e 22 (Piers) con un solo pacchetto. Licenza GPL v3 o successiva ([src/LICENSE](src/LICENSE)). Autore: CrAcK75. Copyright (C) 2026 CrAcK75. Il progetto non è .NET: gli strumenti di sviluppo sono in Python (ruff, pyright, pytest). Dipende solo da `xbmc.python` 3.0.1; per le destinazioni SFTP serve anche l'add-on di Kodi "SFTP support" (`vfs.sftp`), facoltativo.

## Funzioni

- **Cartelle** e sottocartelle, ciascuna con icona, sfondo, colore, descrizione e ordinamento manuale o alfabetico.
- **Preferiti** di ogni tipo: video, musica, immagini, cartelle di add-on, canali TV, script, app Android.
- **Film e serie** riconosciuti quando si aggiungono, con anno e trama; le loro cartelle offrono le viste con le locandine.
- **Menu contestuale** di Kodi "Aggiungi a Favourites Manager", con scelta o creazione della cartella.
- **Menu di cartelle e preferiti**: rinomina, sposta, copia, su, giù, posizione, aspetto, ordinamento, tipo di contenuto, nascondi, elimina, elimina più elementi.
- **Preferiti di Kodi**: elenco, copia e spostamento nelle cartelle dell'add-on.
- **Widget**: ogni cartella si può usare come widget della skin.
- **Backup e ripristino** in zip su cartella del dispositivo, Samba, NFS, FTP, FTPS e SFTP, a mano e una volta al giorno.
- **Sezioni per add-on**: ciò che si aggiunge da un add-on entra nella sua cartella, nella sottocartella che si sceglie; gli add-on possono proporne.
- **Nascosti**: "Nascondi" e "Scegli cosa mostrare...".
- **Cestino**: gli elementi eliminati restano 30 giorni e si possono ripristinare.
- **Sincronizzazione** facoltativa fra dispositivi, attraverso la stessa destinazione dei backup.
- **Interfaccia a tutto schermo** facoltativa: cartelle in colonna, preferiti con le immagini, scheda, ricerca e gli stessi comandi delle pagine.

## Architettura

Il codice è in `src/resources/lib/favmanager/`. Ogni strato usa solo quelli sopra di lui (vedi [AGENTS.md](AGENTS.md)).

| Strato | Contenuto |
|---|---|
| `core` | errori previsti e lettura dei testi JSON |
| `model` | elementi, cartelle, il loro ordine e l'unione di due librerie (puro) |
| `formats` | comandi di Kodi e dati ricevuti dagli altri add-on (puro) |
| `storage` | file della libreria, delle immagini e della sincronizzazione (puro, solo libreria standard) |
| `remote` | cartelle esterne (interfaccia comune, FTP e FTPS) e sincronizzazione (puro) |
| `kodi` | l'unico strato, con `features`, `window` e i punti d'ingresso, che importa `xbmc*` |
| `features` | pagine e comandi dell'add-on |
| `window` | interfaccia a tutto schermo; `shelf.py`, che decide cosa si vede, è puro |
| `main.py` | tabella delle rotte; `src/default.py`, `src/context.py` e `src/service.py` sono i punti d'ingresso di Kodi |

## Rotte

Gli URL iniziano con `plugin://plugin.program.favourites.manager`. Le prime cinque sono **stabili**: le skin degli utenti le salvano nei widget e gli altri add-on usano `/addon/<addon_id>` e `/image-folder`, quindi non vanno mai rinominate.

| Rotta | Scopo |
|---|---|
| **`/`** | **cartella principale** |
| **`/folder/<item_id>`** | **contenuto di una cartella** |
| **`/open/<item_id>`** | **apre un preferito** |
| **`/addon/<addon_id>`** | **sezione di un add-on; pagina vuota se non esiste, è nascosta o è nel cestino** |
| **`/image-folder`** | **aggiorna gli indirizzi delle immagini dei preferiti di un add-on (vedi [Immagini che cambiano indirizzo](#immagini-che-cambiano-indirizzo))** |
| `/window` | interfaccia a tutto schermo, anche se l'impostazione è spenta |
| `/settings` | apre le impostazioni |
| `/new/<item_id>` | nuova cartella dentro la cartella |
| `/rename/<item_id>` | rinomina |
| `/move/<item_id>`, `/copy/<item_id>` | sposta o copia in un'altra cartella |
| `/up/<item_id>`, `/down/<item_id>` | sposta su o giù di un posto |
| `/position/<item_id>` | sceglie la posizione |
| `/sort/<item_id>` | ordinamento del contenuto di una cartella |
| `/content/<item_id>` | tipo di contenuto di una cartella |
| `/appearance/<item_id>` | icona, sfondo, colore, descrizione |
| `/delete/<item_id>` | sposta nel cestino, dopo conferma |
| `/delete-many/<item_id>` | elimina più elementi di una cartella |
| `/hide/<item_id>` | nasconde |
| `/choose/<item_id>` | scelta di ciò che si vede in una cartella |
| `/trash` | cestino |
| `/trash/open/<item_id>` | azioni su un elemento eliminato |
| `/trash/restore` | ripristina più elementi |
| `/trash/restore/<item_id>` | ripristina |
| `/trash/purge/<item_id>` | elimina definitivamente |
| `/trash/empty` | svuota il cestino |
| `/kodi` | elenco dei preferiti di Kodi |
| `/kodi/open`, `/kodi/copy`, `/kodi/move` | apre, copia o sposta un preferito di Kodi (parametro `command`) |
| `/backup` | backup immediato |
| `/backup/daily` | backup di oggi, se manca |
| `/backup/test` | prova la connessione |
| `/backup/folder` | sceglie la cartella sul server |
| `/restore` | ripristina un backup |
| `/sync` | sincronizza subito |

## Archivio dei dati

Cartella: `special://profile/addon_data/plugin.program.favourites.manager/`.

| File | Contenuto |
|---|---|
| `library.json` | cartelle e preferiti |
| `library.bak.json` | stato precedente all'ultima modifica |
| `library.damaged.json` | ultimo `library.json` illeggibile, conservato per il recupero |
| `library.lock` | blocco fra gli script che Kodi esegue insieme (attesa massima 10 secondi) |
| `images/` | immagini copiate, con nome `<sha256>.<estensione>`; quelle che nessun elemento usa da un giorno si eliminano all'avvio di Kodi |
| `backup-state.json` | id del dispositivo e andamento del backup giornaliero |
| `backup.lock` | blocco del backup giornaliero |
| `safety/` | ultime 3 copie fatte prima di un ripristino o di molte eliminazioni arrivate da un altro dispositivo |
| `sync-base.json`, `sync-base.previous.json` | ultime due versioni sincronizzate dei preferiti condivisi |
| `sync-leftovers.json` | file inutilizzati visti nella destinazione, con la data |
| `sync.lock` | blocco della sincronizzazione |

`library.json` è JSON UTF-8: `{"schema": 3, "items": [...]}`; gli schemi 1 e 2 si leggono ancora e diventano 3 alla prima modifica. Ogni elemento ha `id`, `kind`, `parent` e `stamps` (istante dell'ultima modifica di ogni campo); gli altri campi, fra cui `hidden` e `deleted`, compaiono solo se diversi dal predefinito. La cartella principale ha id `root`.

| Campo dello schema 3 | Elemento | Valori |
|---|---|---|
| `media` | preferito | `other` (predefinito), `movie`, `series` |
| `year` | preferito | anno, 0 se non è noto |
| `content` | cartella | `auto` (predefinito), `movies`, `series`, `mixed` |

- Ogni scrittura sostituisce il file in un solo passo.
- Se `library.json` è danneggiato si usa la copia di sicurezza; se sono illeggibili entrambi non si scrive nulla.
- Un file con `schema` più nuovo non viene mai sovrascritto.
- Le immagini ammesse sono png, jpg, jpeg, gif, webp e bmp, fino a 10 MiB. Quelle già presenti su ogni dispositivo (rete, add-on, skin, risorse di Kodi) restano riferimenti.

## Interfaccia a tutto schermo

Si attiva con la prima impostazione, *Apri l'addon con l'interfaccia a tutto schermo*: si apre subito se le impostazioni sono state aperte dalla pagina principale dell'add-on, altrimenti al prossimo ingresso. Disattivandola dalla finestra si torna alla pagina classica.

| Parte | Contenuto |
|---|---|
| In alto | percorso, *Cerca*, *Impostazioni* |
| Colonna | *Senza cartella*, sezioni e cartelle con il numero dei preferiti, *Nuova cartella...*, *Preferiti di Kodi*, *Cestino* |
| Centro | preferiti della riga selezionata: locandina per film e serie, icona per gli altri |
| Scheda | nome, tipo, anno e descrizione |

- **Apertura.** Si vede la prima cartella che contiene preferiti.
- **OK sulla colonna** apre o chiude una cartella con sottocartelle; sulle altre righe porta ai preferiti, come sempre fa la freccia destra. *Nuova cartella...* crea la cartella dentro l'ultima selezionata.
- **Tasto Menu** (o OK tenuto premuto, o tasto destro del mouse): gli stessi comandi del menu contestuale delle pagine. *Senza cartella* ha anche *Scegli cosa mostrare...*, per ritrovare le sezioni nascoste; *Cestino* ha *Ripristina più elementi* e *Svuota il cestino*.
- **Ricerca** per nome fra tutti i preferiti visibili, senza distinguere accenti e maiuscole; la scheda dice in quale cartella sono. Indietro torna alla cartella.
- **Numeri.** Una cartella conta anche i preferiti delle sue sottocartelle; *Senza cartella* conta solo i propri.
- **Ordine.** Cartelle e preferiti sono separati, quindi su, giù e posizione valgono fra elementi dello stesso tipo. Nei risultati della ricerca, ordinati per nome, questi comandi non ci sono.
- **Modifiche dall'esterno**, per esempio dalla sincronizzazione: compaiono al primo tasto premuto.

La pagina `/` risponde sempre con le sue voci e la finestra si apre dopo, solo se è l'utente a guardarla: widget e altri add-on non la aprono mai. I comandi sono le rotte delle pagine classiche, eseguite nello script della finestra. *Sincronizza ora* si trova nelle impostazioni.

## Film e serie

**Riconoscimento.** All'aggiunta si leggono tipo, anno e trama dalle informazioni video della voce di Kodi (`VideoInfoTag`), di qualunque add-on o della libreria. `movie` è un film; `tvshow`, `season` ed `episode` sono una serie; tutto il resto è altro. La trama diventa la descrizione, che si può cambiare. L'immagine di un film o di una serie è quella indicata dall'add-on, altrimenti la locandina.

Un preferito salvato prima di questa funzione non ha questi dati: aggiungendolo di nuovo nella stessa cartella riceve solo quelli che gli mancano. Nome, immagini e descrizione già presenti non cambiano.

**Viste.** Il tipo della pagina dipende da ciò che la cartella mostra. Fra parentesi, le viste della skin Estuary nella finestra Video:

| Contenuto della cartella | Tipo per Kodi |
|---|---|
| solo film | `movies` (List, Poster, Shift, InfoWall, WideList, Wall, Fanart) |
| solo serie | `tvshows` (le stesse e Banner) |
| film e serie | `videos` (Shift, InfoWall, WideList, Wall) |
| vuota, o con altro dentro, sottocartelle comprese | nessuno (IconWall, WideList) |

**Tipo di contenuto...**, nel menu della cartella e in quello di *Nuova cartella...*, sostituisce la scelta automatica con Film, Serie o Misto. In una cartella Film o Serie i preferiti senza tipo vengono mostrati come film o come serie.

**Locandine.** L'immagine di un film o di una serie si dichiara come locandina, tranne le icone di Kodi, delle skin e degli add-on: senza locandina le skin scrivono il nome.

**Widget.** Restano elenchi semplici: i preferiti hanno la locandina ma nessuna informazione video, altrimenti Kodi li tratterebbe come video.

## Sezioni, nascosti e cestino

**Sezioni.** L'origine di un preferito si ricava dall'URL `plugin://<id>/` del comando. La cartella della sezione viene creata alla prima aggiunta, con nome e icona dell'add-on; il suo id è ricavato dall'id dell'add-on, quindi resta la sezione anche se viene rinominata o spostata. Per un add-on non installato il nome è ricavato dall'id e l'icona è quella standard. I preferiti già presenti non si spostano. Una sezione nascosta torna visibile alla prima aggiunta; una sezione nel cestino torna vuota e il vecchio contenuto resta nel cestino.

**Scelta della cartella.** Ogni aggiunta da un add-on chiede dove mettere l'elemento, con queste voci:

1. le cartelle proposte dall'add-on, la prima già selezionata;
2. le altre sottocartelle della sezione;
3. *Nuova cartella...*, che crea una cartella nel livello in cui ci si trova; con il nome di una voce già in elenco si usa quella;
4. *Salva qui*.

Una cartella con sottocartelle si apre e mostra le stesse voci, senza proposte. Sezione e cartelle si creano solo insieme al preferito: annullando non resta nulla. Per mettere un preferito fuori dalla sezione si usa *Sposta in...*. Ciò che non arriva da un add-on (file, libreria, canali TV) si può mettere in qualsiasi cartella.

**Nascosti.** Gli elementi nascosti spariscono da pagine e widget. Nascondere una cartella nasconde il contenuto senza cambiarlo. "Scegli cosa mostrare..." li riporta.

**Cestino.** Gli elementi eliminati restano 30 giorni; la pulizia avviene all'avvio di Kodi e all'apertura del cestino. Il ripristino rimette l'elemento al suo posto, o nella cartella principale se la sua cartella è ancora nel cestino. La voce Cestino compare solo se il cestino contiene qualcosa.

## Cartelle proposte dagli add-on

Un add-on propone le cartelle per una sua voce con la proprietà `favourites.folders` del `ListItem`, un testo JSON. Nome e formato sono **stabili**.

```python
item.setProperty("favourites.folders", '[{"id": "docs", "name": "Documentari"}, {"id": "kids", "name": "Bambini"}]')
```

| Campo | Contenuto |
|---|---|
| `id` | testo stabile, uguale in ogni lingua; al massimo 64 caratteri |
| `name` | nome già tradotto, usato solo quando la cartella viene creata; al massimo 100 caratteri |

Con la proprietà `favourites.image` l'add-on indica l'immagine del preferito, quando la miniatura della voce è solo un'icona. Senza, si usa la miniatura; per film e serie, prima la locandina.

La prima cartella è quella consigliata. Si leggono al massimo 20 cartelle e 8192 caratteri; ciò che non è valido viene ignorato, senza errori per l'utente e senza scrivere il valore nel log. Favourites Manager non conosce gli add-on né le loro categorie.

L'id della cartella è `uuid5(<id della sezione>, id)`, quindi è la stessa su ogni dispositivo:

| Stato della cartella proposta | Comportamento |
|---|---|
| non esiste | si crea nella sezione quando viene scelta |
| esiste, anche rinominata | compare una volta sola, con il nome attuale |
| spostata in un'altra cartella visibile | si usa dov'è; la voce mostra il percorso |
| nascosta | se viene scelta torna visibile, con il suo contenuto |
| nel cestino | se viene scelta torna vuota; il vecchio contenuto resta nel cestino |
| dentro una cartella nascosta o nel cestino | se viene scelta torna nella sezione; vuota se quella cartella è nel cestino |
| non visibile, ma la sezione ha una cartella con lo stesso nome | si usa quella cartella |

Due cartelle con lo stesso nome nello stesso livello compaiono una volta sola nella scelta; quella proposta ha la precedenza.

## Immagini che cambiano indirizzo

Un add-on le cui immagini cambiano indirizzo comunica dove si trovano adesso, con `RunPlugin` e la rotta `/image-folder`. Nome e parametri sono **stabili**. I valori vanno codificati per l'URL.

| Parametro | Contenuto |
|---|---|
| `targets` | lista JSON degli inizi degli URL `plugin://` aperti dai preferiti interessati, ognuno con la barra finale; da 1 a 20 |
| `folder` | indirizzo `http` o `https` attuale della cartella delle immagini, con la barra finale |

```python
query = urlencode({"targets": '["plugin://plugin.video.esempio/play/"]', "folder": "https://cdn.esempio.it/images/"})
xbmc.executebuiltin(f'RunPlugin("plugin://plugin.program.favourites.manager/image-folder?{query}")')
```

- Cambiano icona e sfondo dei soli preferiti interessati, e solo se l'immagine è in rete in una cartella con lo stesso percorso (`/images/`): il nome del file resta uguale. Le altre immagini, come quelle scelte dall'utente, restano.
- I preferiti nel cestino non cambiano.
- Se gli indirizzi sono già giusti non si scrive nulla.
- Con la sincronizzazione automatica accesa la libreria si sincronizza **prima** della modifica, perché una modifica vince su un'eliminazione: altrimenti tornerebbero i preferiti eliminati su un altro dispositivo. Se la sincronizzazione non riesce non cambia nulla. Il risultato arriva agli altri dispositivi con la sincronizzazione successiva.
- Il comando non chiede nulla; ciò che non è valido viene ignorato e finisce nel log, senza il valore.

## Backup e ripristino

La destinazione si sceglie nelle impostazioni. Una cartella (del dispositivo, Samba o NFS) deve già esistere: se manca, il disco o la condivisione è considerato non disponibile. La cartella sul server FTP, FTPS o SFTP si scrive a mano o si sceglie con *Scegli la cartella sul server...*; se manca, viene creata al primo uso. Senza `/` iniziale si trova dentro la cartella dell'utente.

**Senza destinazione.** I pulsanti che la richiedono sono disattivati. I comandi avviati da altri punti propongono di aprire le impostazioni, senza mostrare errori. Il ripristino resta disponibile per le copie di sicurezza locali.

**Scelta della cartella sul server.** L'add-on si collega con i dati già scritti: se il collegamento non riesce ne dice il motivo e riapre le impostazioni, altrimenti mostra le cartelle. *Nuova cartella...* aggiunge solo il nome al percorso.

**SFTP.** Python non ha un client SSH: l'add-on usa `vfs.sftp` attraverso Kodi e, se manca, propone di installarlo. Prima controlla che al server risponda SSH, perché Kodi non distingue un server spento da una password errata. La chiave del server viene accettata al primo collegamento; se poi cambia, l'accesso viene rifiutato.

Ogni backup è un file `favourites-manager_<dispositivo>_<id>_<AAAAMMGG-HHMMSS>.zip` con `library.json` e le immagini usate, mai le impostazioni né le credenziali. I backup contengono anche gli elementi nascosti e il cestino.

**Backup giornaliero.** Parte 30 secondi dopo l'avvio di Kodi, o a ogni uso dell'add-on, widget compresi. Non fa nulla se il backup di oggi di questo dispositivo esiste già, se non è stata scelta una destinazione o se la libreria è vuota. Se non riesce, ritenta dopo mezz'ora (al primo avvio o uso successivo) e mostra una sola notifica d'errore al giorno; il resto va nel log.

**Backup manuale.** *Esegui il backup ora* crea sempre un file nuovo.

Di ogni dispositivo si conservano gli ultimi 5 backup; quelli degli altri dispositivi non si toccano. Dopo una reinstallazione l'id del dispositivo cambia: i vecchi file si eliminano a mano.

**Ripristino.** L'elenco contiene i backup della destinazione e le copie di sicurezza locali. Lo zip viene controllato per intero prima di modificare la libreria: nomi e dimensioni dei file, formato di `library.json` e contenuto delle immagini. Si sceglie poi fra:

- **Sostituisci tutto con il backup**;
- **Aggiungi solo ciò che manca**: riporta anche gli elementi che sono nel cestino e ignora quelli che erano nel cestino del backup.

Prima di ogni ripristino viene salvata in `safety/` una copia di sicurezza della libreria, se non è vuota. Il ripristino funziona anche se la libreria locale è danneggiata.

## Sincronizzazione

È spenta finché non si attiva *Sincronizza i preferiti fra i dispositivi*, con la stessa destinazione, su ogni dispositivo. Comprende cartelle, preferiti, immagini, elementi nascosti e cestino; mai le impostazioni, le credenziali e i preferiti di Kodi.

**Quando.** All'avvio di Kodi (dopo 30 secondi), circa 10 secondi dopo una modifica, ogni 15 minuti e quando si cambiano le impostazioni. *Sincronizza ora*, nelle impostazioni e nella cartella principale, funziona anche con la sincronizzazione automatica spenta.

**Come.** Ogni dispositivo confronta la propria libreria e i preferiti condivisi con l'ultima versione comune (la base):

- modifiche a elementi diversi, o a campi diversi dello stesso elemento, restano tutte;
- se lo stesso campo è cambiato su due dispositivi vince la modifica più recente; l'altra va nel log;
- una modifica vince su un'eliminazione;
- senza base (primo uso, file persi, destinazione svuotata) le librerie si sommano e non si elimina nulla.

**Molte eliminazioni.** Se da un altro dispositivo ne arrivano almeno 10, o spariscono tutti gli elementi, prima di applicarle viene salvata una copia di sicurezza (*Copia di sicurezza* in *Ripristina un backup*) e una notifica dice quanti elementi sono spariti.

**Notifiche.** Quelle automatiche aspettano la fine della riproduzione. Un errore si mostra una sola volta, fino alla prima sincronizzazione riuscita; il resto va nel log.

**File nella destinazione**, accanto ai backup:

| File | Contenuto |
|---|---|
| `favourites-manager-sync.json` | preferiti condivisi: `{"format": 2, "revision": n, "history": [...], "library": {...}}` |
| `favourites-manager-sync.previous.json` | versione precedente, usata se una scrittura si interrompe |
| `favourites-manager-sync-<sha256>.<estensione>` | immagini |

`history` contiene gli id delle ultime 500 versioni. Le destinazioni non hanno blocchi affidabili: il documento si rilegge subito prima e subito dopo la scrittura e, se un altro dispositivo ha scritto nel frattempo, l'unione ricomincia (al massimo 5 volte). Se due dispositivi scrivono nello stesso istante, quello la cui versione è andata persa non la trova in `history` e unisce di nuovo le proprie modifiche alla sincronizzazione successiva.

Una volta al giorno ogni dispositivo elimina dalla destinazione le immagini e i file incompleti che vede inutilizzati da almeno un giorno.

**Versioni diverse dell'add-on.** Il formato 2 è nato con lo schema 3 della libreria. Il formato 1 si legge ancora e resta com'è finché un dispositivo aggiornato non modifica qualcosa. Da quel momento **un dispositivo con la versione vecchia non legge e non scrive più i preferiti condivisi finché non viene aggiornato**: mostra un errore, conserva i propri preferiti e alla prima sincronizzazione dopo l'aggiornamento unisce le modifiche. Conviene aggiornare tutti i dispositivi insieme. Anche i backup della versione nuova si ripristinano solo con la versione nuova.

**Documento danneggiato.** Se i preferiti condivisi non si leggono, la sincronizzazione si ferma senza cambiare nulla. Per ripartire si elimina `favourites-manager-sync.json` dalla destinazione: si riprende dalla versione precedente. Se è danneggiata anche quella si eliminano entrambi i file e i dispositivi li ricreano con le proprie librerie.

## Impostazioni

| Impostazione | Predefinito | Effetto |
|---|---|---|
| Apri l'addon con l'interfaccia a tutto schermo (`window_enabled`) | spenta | vedi [Interfaccia a tutto schermo](#interfaccia-a-tutto-schermo) |
| Mostra i comandi in fondo agli elenchi (`show_commands`) | attiva | Nuova cartella, Scegli cosa mostrare, Preferiti di Kodi, Sincronizza ora, Cestino e Impostazioni; mai nei widget |
| Tipo di destinazione (`remote_kind`) | Cartella (dispositivo, Samba, NFS) | tipo di destinazione: cartella, FTP (non cifrato), FTPS o SFTP |
| Scegli la cartella... (`remote_folder`) | vuoto | cartella dei backup e dei preferiti condivisi; solo con il tipo Cartella |
| Server (`ftp_host`) | vuoto | indirizzo del server FTP, FTPS o SFTP |
| Porta (`ftp_port`) | 21 | porta del server FTP o FTPS |
| Porta (`sftp_port`) | 22 | porta del server SFTP |
| Nome utente (`ftp_user`) | vuoto | utente del server |
| Password (`ftp_password`) | vuoto | password del server, nascosta nella finestra |
| Cartella sul server (`ftp_folder`) | vuoto | cartella dei backup e dei preferiti condivisi sul server |
| Scegli la cartella sul server... (`choose_server_folder`) | pulsante | si collega e fa scegliere fra le cartelle del server |
| Controlla il certificato del server (`ftps_verify`) | attiva | solo FTPS; si disattiva per un proprio server con certificato autofirmato |
| Prova la connessione (`test_connection`) | pulsante | scrive, rilegge ed elimina un piccolo file; con FTP semplice propone prima FTPS; mostra l'esito in una finestra e riapre le impostazioni |
| Sincronizza i preferiti fra i dispositivi (`sync_enabled`) | spenta | sincronizzazione automatica |
| Sincronizza ora (`sync_now`) | pulsante | sincronizza subito |
| Esegui il backup ora (`backup_now`) | pulsante | crea un backup nuovo |
| Ripristina un backup... (`restore`) | pulsante | ripristina un backup |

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

Lo stesso strumento pubblica le versioni nel sito di World Live TV (vedi [Pubblicazione](#pubblicazione)).

Il progetto Visual Studio è `src/plugin.program.favourites.manager.pyproj`: elenca tutti i file di `src/` e si apre dalla solution `plugin.kodi.slnx` della cartella superiore, che raccoglie gli add-on Kodi e non fa parte del repository. Il menu del progetto > Python > *Build addon zip* crea lo stesso pacchetto.

`tools\build.py --deploy` sostituisce l'add-on nella cartella di Kodi: va eseguito solo quando serve. Le prove da fare in Kodi sono in [docs/PROVE-MANUALI.md](docs/PROVE-MANUALI.md).

## Pubblicazione

Favourites Manager si installa e si aggiorna in Kodi dai repository di World Live TV. Pubblica la Action `.github/workflows/publish.yml`, al push di un tag `v*`; il push di un ramo non pubblica nulla.

| Versione in `src/addon.xml` | Tag | Cartelle del sito |
|---|---|---|
| `2.0.0~beta4` | `v2.0.0-beta4` | `repo_dev/` (canale beta) |
| `2.0.0` | `v2.0.0` | `repo/` (canale ufficiale) e `repo_dev/` |

Le versioni stabili vanno in entrambi i canali perché Kodi cerca una dipendenza solo nel repository dell'add-on che la richiede: World Live TV 2 beta e WLTV Ext leggono `repo_dev/`. Se `repo_dev/` contiene già una versione più nuova, quel canale resta com'è.

### Pubblicare una versione

1. Aggiornare versione e `<news>` in `src/addon.xml` e fare il commit in `develop`. Usare il testo di [Novità da pubblicare](#novità-da-pubblicare) e togliere quella sezione.
2. Creare il tag sul commit corrente:

   ```powershell
   git tag v2.0.0-beta4
   ```

3. Fare il push di ramo e tag insieme:

   ```powershell
   git push --atomic origin develop v2.0.0-beta4
   ```

4. In *Actions > Publish* attendere l'esito verde, poi controllare che `https://worldlivetv.github.io/repo_dev/addons.xml` (`repo/` per le stabili) contenga la versione. GitHub Pages impiega circa un minuto.

La Action esegue ruff, la compilazione con Python 3.8 e i test, aggiorna il sito con il commit `Publish plugin.program.favourites.manager <versione>` e crea la Release con lo zip. *Run workflow* su un tag esegue solo i controlli e l'anteprima. Se fallisce prima di *Commit and push the site*, il sito non è cambiato.

**Ordine di uscita.** Prima Favourites Manager, poi la versione di World Live TV 2 che lo richiede: la pubblicazione di World Live TV 2 si ferma se nel canale manca la versione richiesta.

### Novità da pubblicare

Testo per `<news>` della prima versione successiva alla `2.0.0~beta5`. L'avviso sulla sincronizzazione, nell'ultima riga, non va tolto.

```text
- New full screen interface, off by default: turn it on with the first setting
- Films and series are recognised when you add them, with their year and plot
- The folders of films and series offer the views with the posters
- New command "Content type..." for each folder, useful for the favourites that you already have
- When the library file is damaged its copy is always used, also with Kodi 21
- If you synchronize several devices, update all of them: a device with an older version stops synchronizing until you update it
```

### Preparare GitHub (una volta sola)

La Action usa due deploy key, una coppia di chiavi SSH ciascuna. La parte pubblica va in *Settings > Deploy keys* del repository da raggiungere, quella privata in *Settings > Secrets and variables > Actions* di questo repository:

| Segreto | Repository della chiave pubblica | Accesso |
|---|---|---|
| `PAGES_DEPLOY_KEY` | `WorldLiveTV/WorldLiveTV.github.io` | scrittura (*Allow write access*) |
| `WLTV_DEPLOY_KEY` | `WorldLiveTV/plugin.video.wltv` (privato: la Action ne riusa gli strumenti di pubblicazione, dal ramo `develop`) | sola lettura |

### Pubblicare dal PC (riserva)

Serve solo se la Action non è disponibile. Nella stessa cartella di questo repository devono esserci `plugin.video.wltv` e `WorldLiveTV.github.io`, e il tag deve essere sul commit corrente.

Anteprima e pubblicazione leggono `repo\` e `repo_dev\` del sito. Se nel clone è attivo lo sparse checkout, che le toglie dal PC, prima si riportano con `git -C ..\WorldLiveTV.github.io sparse-checkout disable`. Il comando per riattivarlo è nel `README.md` del sito.

1. Aggiornare il clone del sito:

   ```powershell
   git -C ..\WorldLiveTV.github.io pull --ff-only
   ```

2. Vedere l'anteprima, che non scrive nulla nel sito:

   ```powershell
   .venv\Scripts\python tools\build.py publish --pages-dir ..\WorldLiveTV.github.io --dry-run
   ```

3. Pubblicare nel clone:

   ```powershell
   .venv\Scripts\python tools\build.py publish --pages-dir ..\WorldLiveTV.github.io
   ```

4. Controllare le modifiche del sito e farne commit e push:

   ```powershell
   git -C ..\WorldLiveTV.github.io add repo repo_dev
   ```

   ```powershell
   git -C ..\WorldLiveTV.github.io commit -m "Publish plugin.program.favourites.manager 2.0.0~beta4"
   ```

   ```powershell
   git -C ..\WorldLiveTV.github.io push
   ```

Il comando si ferma prima di scrivere se l'albero non è pulito, se il tag manca o non è sul commit corrente, se un file Python ha errori di sintassi, se il canale ha già una versione più nuova o se la stessa versione è già pubblicata con file diversi. Ripeterlo senza modifiche non cambia nulla. In ogni canale restano le ultime 3 versioni; le voci degli altri add-on in `addons.xml` non cambiano.

| Modulo | Contenuto |
|---|---|
| `tools/publish_addon.py` | controlli, canali e file da scrivere |
| `.github/workflows/publish.yml` | Action che esegue i controlli e pubblica |
| `tools/wltv_tools.py` | unico aggancio agli strumenti di pubblicazione di World Live TV 2 |

## Limiti noti

- Un preferito di un add-on assente non si apre e l'add-on lo segnala.
- I canali della sezione TV di Kodi non hanno un add-on di origine nel comando, quindi si sceglie la cartella.
- I percorsi locali valgono solo sul dispositivo di origine.
- I widget si aggiornano quando la skin li ricarica.
- Nell'interfaccia a tutto schermo il menu contestuale ha solo i comandi di Favourites Manager, non quelli di Kodi e degli altri add-on.
- Nell'interfaccia a tutto schermo la colonna mostra il colore delle cartelle, non la loro icona, lo sfondo e la descrizione.
- Aprendo l'add-on dai Programmi, Estuary offre per film e serie solo List, WideList e Wall: Poster, Shift e InfoWall esistono solo nella finestra Video, quella usata quando la sezione si apre da un add-on video.
- "Sostituisci tutto" con un backup di una versione precedente toglie tipo, anno e tipo di contenuto, che quel backup non contiene.
- Due preferiti di Kodi con la stessa destinazione si copiano ma non si tolgono da Kodi.
- Un dispositivo riceve le modifiche degli altri solo mentre Kodi è in esecuzione.
- FTPS solo esplicito.
- SFTP dipende da `vfs.sftp`, che non esiste per ogni sistema, e usa nome utente e password; se sul dispositivo ci sono chiavi SSH, `vfs.sftp` prova prima quelle.
- Con SFTP una password errata e una chiave del server cambiata danno lo stesso messaggio.
- L'FTP semplice trasmette la password in chiaro.
- Kodi salva la password in chiaro nelle impostazioni dell'add-on.
