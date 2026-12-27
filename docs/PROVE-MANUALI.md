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
| 21 | Importazione dei vecchi dati, ripetuta due volte | La prima importa, la seconda non aggiunge nulla; i vecchi dati non cambiano | | |
| 22 | Lingua inglese e italiana | Tutti i testi sono tradotti | | |
| 23 | Comandi in fondo agli elenchi disattivati | Restano solo cartelle e preferiti | | |
| 24 | Chiusura di Kodi durante l'uso | Al riavvio i dati sono intatti | | |
