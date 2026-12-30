# Prove manuali in Kodi

Creare il pacchetto con `tools\build.py --zip` e compilare le due colonne di esito.

| N. | Prova | Risultato atteso | Kodi 21 | Kodi 22 |
|---|---|---|---|---|
| 1 | Installazione da zip | L'add-on si installa e compare tra i programmi con icona e sfondo | | |
| 2 | Creazione di una cartella e di una sottocartella | Compaiono nell'elenco e si aprono | | |
| 3 | Aggiunta dal menu contestuale di un video | Il preferito compare nella cartella scelta | | |
| 4 | Aggiunta di un album | Il preferito compare nella cartella scelta | | |
| 5 | Aggiunta di una cartella di un add-on | Viene chiesta la cartella e il preferito compare nella sezione dell'add-on | | |
| 6 | Aggiunta di un canale TV | Il preferito compare nella cartella scelta | | |
| 7 | Aggiunta di uno script | Il preferito compare nella cartella scelta | | |
| 8 | Aggiunta di una voce della finestra Preferiti | Il preferito compare nella cartella scelta | | |
| 9 | Apertura di ognuno dei preferiti aggiunti | Si apre lo stesso contenuto dell'originale | | |
| 10 | Apertura degli stessi preferiti da un widget della skin | Si aprono come dall'add-on | | |
| 11 | Rinomina | Il nuovo nome resta anche dopo il riavvio | | |
| 12 | Spostamento e copia in un'altra cartella | L'elemento è nella cartella scelta (e, per la copia, anche in quella di origine) | | |
| 13 | Sposta su, sposta giù e cambia posizione | L'ordine cambia come richiesto | | |
| 14 | Cambio di ordinamento | L'elenco è alfabetico o manuale secondo la scelta | | |
| 15 | Eliminazione di un preferito e di una cartella piena | Viene chiesta conferma con il numero degli elementi e tutto passa nel cestino | | |
| 16 | Icona da disco e da un add-on | L'icona compare | | |
| 17 | Sfondo, colore e descrizione | Si vedono nella skin | | |
| 18 | Copia da Preferiti di Kodi, poi riavvio | La voce è in entrambi i posti | | |
| 19 | Spostamento da Preferiti di Kodi, poi riavvio | La voce è solo nell'add-on | | |
| 20 | Apertura di un preferito di un add-on disinstallato | Compare la notifica che indica l'add-on mancante | | |
| 21 | Lingua inglese e italiana | Tutti i testi sono tradotti | | |
| 22 | Comandi in fondo agli elenchi disattivati | Restano solo cartelle e preferiti | | |
| 23 | Chiusura di Kodi durante l'uso | Al riavvio i dati sono intatti | | |
| 24 | Scelta della destinazione nelle impostazioni | I campi cambiano secondo il tipo scelto e la password è nascosta | | |
| 25 | Prova di connessione su cartella locale, Samba e NFS | Compare "La connessione funziona" e non resta nessun file | | |
| 26 | Prova di connessione su FTP | Viene proposto FTPS; se funziona, l'impostazione cambia | | |
| 27 | Prova di connessione su FTPS con vsftpd e con FileZilla Server | Funziona; con un certificato autofirmato solo dopo aver disattivato il controllo | | |
| 28 | Password errata e server spento | Messaggi distinti e nessuna credenziale in `kodi.log` | | |
| 29 | Riavvio di Kodi con la destinazione scelta | Dopo circa 30 secondi compare il backup di oggi; un secondo riavvio non ne crea altri | | |
| 30 | Uso dell'add-on il giorno dopo senza riavviare Kodi | Compare il backup del giorno | | |
| 31 | "Esegui il backup ora" due volte | Due file nuovi; dal sesto restano gli ultimi 5 del dispositivo | | |
| 32 | Backup da due dispositivi nella stessa cartella | Ognuno elimina solo i propri | | |
| 33 | Ripristino con "Sostituisci tutto" | Preferiti e immagini come nel backup | | |
| 34 | Ripristino con "Aggiungi solo ciò che manca" | Le modifiche successive al backup restano | | |
| 35 | Ripristino della copia "Prima di un ripristino" con la destinazione spenta | Torna lo stato precedente | | |
| 36 | Icona, sfondo e iconcine in elenchi e widget | Si vedono in ogni skin provata | | |
| 37 | "Nascondi" su un preferito e su una cartella piena | Spariscono da pagine e widget | | |
| 38 | "Scegli cosa mostrare..." | Le spunte indicano ciò che si vede; annullare non cambia nulla | | |
| 39 | Ripristino dal cestino di un preferito e di una cartella piena | Tornano al loro posto con il contenuto | | |
| 40 | Ripristino di un preferito la cui cartella è nel cestino | Compare nella cartella principale | | |
| 41 | "Elimina più elementi..." | Una sola conferma con il numero totale | | |
| 42 | "Svuota il cestino" ed eliminazione definitiva | Chiedono conferma; la voce Cestino sparisce quando è vuoto | | |
| 43 | Aggiunta da due add-on diversi | Due sezioni con nome e icona degli add-on; ogni volta viene chiesta la cartella | | |
| 44 | Sezione rinominata e spostata, poi nuova aggiunta | L'elemento entra nella stessa sezione | | |
| 45 | Sezione con sottocartelle | Si sceglie fra sottocartelle, "Nuova cartella..." e "Salva qui"; una cartella con sottocartelle si apre | | |
| 46 | Sezione nascosta o nel cestino, poi nuova aggiunta | La sezione torna visibile | | |
| 47 | Widget con `plugin://plugin.program.favourites.manager/addon/<id>` prima e dopo la prima aggiunta | Prima vuoto senza errori, poi con il contenuto | | |
| 48 | Aggiornamento da una versione con i preferiti già salvati | Tutti i preferiti restano al loro posto | | |
| 49 | Installazione dal repository beta di World Live TV | L'add-on è nell'elenco con icona, descrizione e novità, e si installa | | |
| 50 | Pubblicazione di una beta successiva | Kodi propone l'aggiornamento e i preferiti restano | | |
| 51 | Installazione di una versione di World Live TV 2 che richiede l'add-on | Kodi installa da solo Favourites Manager | | |
| 52 | Sincronizzazione spenta, con e senza destinazione | Nessuna notifica e nessun file `favourites-manager-sync` nella destinazione | | |
| 53 | Attivazione su due dispositivi con preferiti diversi, prima con una cartella Samba e poi con FTP | Entro pochi minuti entrambi hanno tutti i preferiti, con immagini, nascosti e cestino | | |
| 54 | Modifica di un preferito su un dispositivo | Dopo circa 10 secondi arriva nella destinazione; l'altro dispositivo la riceve entro 15 minuti o con "Sincronizza ora" | | |
| 55 | Modifica del nome su un dispositivo e del colore dello stesso preferito sull'altro | Restano entrambe | | |
| 56 | Modifica del nome dello stesso preferito su entrambi | Resta la più recente e l'altra è nel log | | |
| 57 | Eliminazione e ripristino di un preferito | L'altro dispositivo fa lo stesso | | |
| 58 | Eliminazione di oltre 10 preferiti, con un film in riproduzione sull'altro dispositivo | Le eliminazioni arrivano; la notifica compare alla fine del film e "Ripristina un backup" elenca la copia di sicurezza | | |
| 59 | Destinazione spenta durante l'uso | Una sola notifica d'errore; quando la destinazione torna, le modifiche partono da sole | | |
| 60 | Kodi chiuso durante una sincronizzazione | Kodi si chiude in pochi secondi; al riavvio i preferiti sono completi | | |
| 61 | Modifica della destinazione con Kodi aperto | La sincronizzazione usa subito quella nuova | | |
| 62 | Pagina dell'add-on aperta mentre arrivano modifiche | L'elenco si aggiorna da solo; le pagine degli altri add-on non cambiano | | |
| 63 | Password sbagliata, preferiti con credenziali nell'indirizzo | Nessuna credenziale in `kodi.log` | | |
| 64 | Aggiornamento da `2.0.0~beta1` a `2.0.0~beta2` | Kodi propone l'aggiornamento e i preferiti restano | | |
| 65 | "Aggiungi a Favourites Manager" su una voce con la proprietà `favourites.folders`, da una pagina dell'add-on, dalla stessa pagina riaperta e da un widget | Le cartelle proposte sono le prime dell'elenco, con la prima selezionata | | |
| 66 | Scelta di una cartella proposta, poi seconda aggiunta | La cartella si crea alla prima scelta e poi compare una volta sola | | |
| 67 | Cartella proposta rinominata, nascosta o nel cestino, poi nuova aggiunta | Compare con il nome attuale; se era nascosta torna visibile, se era nel cestino torna vuota | | |
| 68 | "Nuova cartella..." nella sezione e in una sua sottocartella | La cartella si crea nel livello in cui ci si trova e contiene il preferito | | |
| 69 | Annullamento in ogni elenco e nella tastiera, anche alla prima aggiunta da un add-on | Non restano sezione, cartelle o preferiti | | |
| 70 | Voce di un add-on senza la proprietà o con un valore errato | L'elenco non ha cartelle proposte; nessun errore e nessun valore in `kodi.log` | | |
| 71 | Copia e spostamento da Preferiti di Kodi di una voce di un add-on | Viene chiesta la cartella della sezione, senza proposte | | |
| 72 | Stessa cartella proposta scelta su due dispositivi, poi sincronizzazione | Resta una sola cartella con i preferiti di entrambi | | |
| 73 | Impostazioni *Backup e sync* senza destinazione, in italiano e in inglese | Tre gruppi con titolo; Prova la connessione, Sincronizza ora ed Esegui il backup ora sono disattivati, Ripristina un backup no | | |
| 74 | Scelta della cartella, poi cancellazione del server o cambio del tipo di destinazione | I pulsanti si attivano e si disattivano subito, senza chiudere le impostazioni | | |
| 75 | "Sincronizza ora" dalla cartella principale e "Ripristina un backup" senza destinazione né copie di sicurezza | Una domanda propone di aprire le impostazioni sulla pagina *Backup e sync*; nessun errore | | |
| 76 | Ripristino di una copia di sicurezza senza destinazione | Si ripristina senza messaggi di errore | | |
| 77 | "Scegli la cartella sul server..." con FTP, FTPS e SFTP | Le cartelle si aprono, si può salire di livello e la scelta compare nelle impostazioni riaperte | | |
| 78 | Come sopra con password errata, server spento e certificato non attendibile | Un messaggio distinto per ogni caso, poi le impostazioni si riaprono | | |
| 79 | SFTP senza l'add-on "SFTP support" | Viene proposta l'installazione; dopo, la prova di connessione funziona | | |
| 80 | SFTP con una password che contiene `@`, `/`, `#` e `:` | Prova di connessione, backup, ripristino e sincronizzazione funzionano; nessuna password in `kodi.log` | | |
| 81 | Aggiornamento da `2.0.0~beta2` a `2.0.0~beta3` con una destinazione già scelta | La destinazione resta quella di prima e i backup continuano | | |
| 82 | Dal pulsante delle impostazioni, "Scegli la cartella sul server...", una cartella, "Usa questa cartella"; poi OK e riapertura delle impostazioni | La cartella scelta compare e resta salvata | | |
| 83 | "Prova la connessione" con una cartella in cui non si può scrivere, poi con una valida | L'esito compare in una finestra che resta aperta, poi si torna alle impostazioni | | |
| 84 | Aggiunta di un film e di una serie da World Live TV 2, WLTV Ext e XPlayer, dai menu e dalle interfacce a tutto schermo | Entrano nella cartella proposta con locandina, anno e trama | | |
| 85 | Viste di una cartella con soli film, con sole serie, con film e serie, con una sottocartella o altro, aperta da un add-on video | Viste con le locandine nei primi tre casi; nell'ultimo la pagina resta un elenco semplice | | |
| 86 | Stesse cartelle aprendo l'add-on dai Programmi | Con Estuary, List, WideList e Wall | | |
| 87 | "Tipo di contenuto..." su una cartella con preferiti salvati da una versione precedente, poi di nuovo Automatico | Le viste cambiano subito e le locandine si vedono; con Automatico torna l'elenco semplice | | |
| 88 | Nuova aggiunta di un film già salvato da una versione precedente | Resta un solo preferito, che riceve tipo, anno e trama; nome e descrizione scritti a mano non cambiano | | |
| 89 | Apertura di un film e di una serie da una cartella con le viste dei film e da un widget | Si aprono come dall'add-on di origine | | |
| 90 | Aggiunta di un brano musicale, poi apertura dell'originale nella stessa pagina | L'originale si apre ancora come musica | | |
| 91 | Sincronizzazione fra un dispositivo aggiornato e uno con `2.0.0~beta5` | Dopo una modifica sul primo, il secondo mostra un errore e tiene i suoi preferiti; una volta aggiornato riceve tutto | | |
| 92 | Prima impostazione attivata dalla pagina principale, poi disattivata dalla finestra | La finestra si apre subito; disattivandola si torna alla pagina classica, che non riapre la finestra | | |
| 93 | Ingresso nell'add-on da Programmi, da Video e dai Preferiti di Kodi con l'interfaccia attiva; Indietro | Si apre la finestra; Indietro porta alla home | | |
| 94 | Widget della cartella principale e di una cartella, sezione aperta da un altro add-on, con l'interfaccia attiva | Mostrano le loro voci e la finestra non si apre | | |
| 95 | Dalla finestra: apertura, rinomina, spostamento, cambio immagine ed eliminazione di un preferito | Ogni comando funziona e la selezione resta sul preferito, o sul successivo se è stato tolto | | |
| 96 | Dalla finestra: nuova cartella, anche dentro una sottocartella, e ripristino dal cestino | La cartella nuova viene selezionata; l'elemento torna al suo posto | | |
| 97 | Dalla finestra: sezione nascosta, poi "Scegli cosa mostrare..." su *Senza cartella* | La sezione sparisce e poi ritorna | | |
| 98 | Ricerca con risultati, senza risultati e annullata; Indietro | La scheda mostra la cartella; Indietro torna alla cartella di prima, poi chiude | | |
| 99 | Preferito che apre una pagina e uno che avvia un video, con OK premuto due volte; ritorno | Si apre una volta sola e si torna allo stesso preferito | | |
| 100 | Finestra con telecomando, tastiera, mouse e tocco, anche con un clic in un punto vuoto | Ogni parte si raggiunge e i tasti rispondono sempre | | |
| 101 | Finestra con Estuary e con un'altra skin, in italiano e in inglese, a 720p, 1080p e 4K | Testi interi o scorrevoli, nessuna sovrapposizione | | |
| 102 | Cambio di skin o di lingua e sincronizzazione con la finestra aperta | La finestra resta utilizzabile; le modifiche arrivate compaiono al primo tasto | | |
| 103 | Chiusura di Kodi con la finestra aperta | Kodi si chiude senza attese | | |
