# Prove manuali in Kodi

Creare il pacchetto con `tools\build.py --zip` e compilare le due colonne di esito.

| N. | Prova | Risultato atteso | Kodi 21 | Kodi 22 |
|---|---|---|---|---|
| 1 | Installazione da zip | L'add-on si installa e compare tra i programmi con icona e sfondo | | |
| 2 | Creazione di una cartella e di una sottocartella | Compaiono nell'elenco e si aprono | | |
| 3 | Aggiunta dal menu contestuale di un video | Il preferito compare nella cartella scelta | | |
| 4 | Aggiunta di un album | Il preferito compare nella cartella scelta | | |
| 5 | Aggiunta di una cartella di un add-on | Il preferito compare nella cartella scelta | | |
| 6 | Aggiunta di un canale TV | Il preferito compare nella cartella scelta | | |
| 7 | Aggiunta di uno script | Il preferito compare nella cartella scelta | | |
| 8 | Aggiunta di una voce della finestra Preferiti | Il preferito compare nella cartella scelta | | |
| 9 | Apertura di ognuno dei preferiti aggiunti | Si apre lo stesso contenuto dell'originale | | |
| 10 | Apertura degli stessi preferiti da un widget della skin | Si aprono come dall'add-on | | |
| 11 | Rinomina | Il nuovo nome resta anche dopo il riavvio | | |
| 12 | Spostamento e copia in un'altra cartella | L'elemento è nella cartella scelta (e, per la copia, anche in quella di origine) | | |
| 13 | Sposta su, sposta giù e cambia posizione | L'ordine cambia come richiesto | | |
| 14 | Cambio di ordinamento | L'elenco è alfabetico o manuale secondo la scelta | | |
| 15 | Eliminazione di un preferito e di una cartella piena | Viene chiesta conferma con il numero degli elementi e tutto sparisce | | |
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
