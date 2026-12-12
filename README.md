# ABObservatory GPS NTP Server

Trasforma un **Raspberry Pi 3** in un server orario per la rete locale. Il GPS fornisce l’ora UTC e il segnale PPS, un impulso al secondo, aiuta il Raspberry a sincronizzarsi con precisione. Gli altri dispositivi possono usare il Raspberry come server NTP.

## 1. Prepara il Raspberry Pi

Servono un **Raspberry Pi 3 A+, B o B+**, una microSD, un alimentatore e un modulo GPS **NEO-7M** con antenna e uscita PPS accessibile. Per l’installazione serve una connessione a Internet.

Con [Raspberry Pi Imager](https://www.raspberrypi.com/software/) installa **Raspberry Pi OS Lite (64 bit), Trixie**. Nelle impostazioni di Imager scegli un nome utente, una password e il nome host `serverntp`. Configura il Wi-Fi oppure collega un cavo Ethernet. Abilita SSH se vuoi usare il terminale da un altro computer.

## 2. Collega il GPS

Spegni il Raspberry e scollega l’alimentazione. Nella tabella, **pin fisico** indica la posizione sul connettore a 40 pin.

| Sul modulo GPS | Sul Raspberry Pi | Pin fisico |
| --- | --- | --- |
| GND | Massa | 6 |
| TX | GPIO15 (RXD) | 10 |
| PPS | GPIO18 | 12 |
| RX (opzionale) | GPIO14 (TXD) | 8 |
| VCC | Alimentazione secondo la scheda del modulo | 1 per 3,3 V oppure 2 per 5 V |

Verifica la tensione richiesta dalla tua scheda GPS prima di collegare VCC. Usa un solo pin di alimentazione. Gli ingressi GPIO del Raspberry accettano segnali a **3,3 V**. Se il modulo fornisce segnali a 5 V, usa un adattatore di livello. Posiziona l’antenna dove ha una buona visuale del cielo.

## 3. Installa da GitHub

Accendi il Raspberry e apri il suo terminale. Se usi SSH, dal tuo computer esegui `ssh utente@serverntp.local` sostituendo `utente` con il nome scelto in Imager. Se il nome non si risolve, usa l’indirizzo IP assegnato dal router.

Esegui questi comandi sul Raspberry.

```bash
sudo apt update && sudo apt install -y git python3
cd ~
git clone https://github.com/abrosio/Astronomy-ServerNTP-GPS.git ServerNTP
cd ~/ServerNTP
python3 ServerNTP.py verifica
```

Il comando `verifica` controlla il modello e mostra le modifiche previste. Se termina senza errori, avvia l’installazione.

```bash
sudo python3 ServerNTP.py installa
```

Digita `INSTALLA` quando richiesto e conferma l’installazione dei pacchetti. Lo script configura la porta GPS a 9600 baud, il PPS e il servizio NTP. Al termine riavvia con `sudo reboot`.

## 4. Controlla che funzioni

Dopo il riavvio attendi qualche minuto per l’aggancio del GPS, poi esegui sul Raspberry.

```bash
cd ~/ServerNTP
python3 ServerNTP.py stato
```

Il server usa il GPS quando lo stato riporta **PPS selezionato, impulsi presenti e Stratum 1**. Se compare una sorgente di rete, sta usando un riferimento orario via Internet. Se compare Stratum 10 con riferimento locale, sta fornendo un’ora stimata.

Se il PPS non viene selezionato, controlla il fix con `cgps -s` (esci con `q`), gli impulsi con `sudo ppstest /dev/pps0` (esci con Ctrl+C) e il cablaggio sul pin 12. Per maggiori dettagli esegui `python3 ServerNTP.py diagnosi`.

## 5. Usa il server in rete

Imposta `serverntp.local` o l’IP del Raspberry come indirizzo NTP sui dispositivi della tua rete. Il servizio usa **UDP 123** e autorizza le reti IPv4 private. Evita di inoltrare questa porta dal router verso Internet.

Per scaricare gli aggiornamenti del codice, esegui `git -C ~/ServerNTP pull --ff-only`. Le eventuali modifiche alla configurazione si applicano seguendo le istruzioni della nuova versione.

## Licenza

[MIT](LICENSE)
# ABObservatory GPS NTP Server

Trasforma un **Raspberry Pi 3** in un server orario per la rete locale. Il GPS fornisce l’ora UTC e il segnale PPS, un impulso al secondo, aiuta il Raspberry a sincronizzarsi con precisione. Gli altri dispositivi possono usare il Raspberry come server NTP.

## 1. Prepara il Raspberry Pi

Servono un **Raspberry Pi 3 A+, B o B+**, una microSD, un alimentatore e un modulo GPS **NEO-7M** con antenna e uscita PPS accessibile. Per l’installazione serve una connessione a Internet.

Con [Raspberry Pi Imager](https://www.raspberrypi.com/software/) installa **Raspberry Pi OS Lite (64 bit), Trixie**. Nelle impostazioni di Imager scegli un nome utente, una password e il nome host `serverntp`. Configura il Wi-Fi oppure collega un cavo Ethernet. Abilita SSH se vuoi usare il terminale da un altro computer.

## 2. Collega il GPS

Spegni il Raspberry e scollega l’alimentazione. Nella tabella, **pin fisico** indica la posizione sul connettore a 40 pin.

| Sul modulo GPS | Sul Raspberry Pi | Pin fisico |
| --- | --- | --- |
| GND | Massa | 6 |
| TX | GPIO15 (RXD) | 10 |
| PPS | GPIO18 | 12 |
| RX (opzionale) | GPIO14 (TXD) | 8 |
| VCC | Alimentazione secondo la scheda del modulo | 1 per 3,3 V oppure 2 per 5 V |

Verifica la tensione richiesta dalla tua scheda GPS prima di collegare VCC. Usa un solo pin di alimentazione. Gli ingressi GPIO del Raspberry accettano segnali a **3,3 V**. Se il modulo fornisce segnali a 5 V, usa un adattatore di livello. Posiziona l’antenna dove ha una buona visuale del cielo.

## 3. Installa da GitHub

Accendi il Raspberry e apri il suo terminale. Se usi SSH, dal tuo computer esegui `ssh utente@serverntp.local` sostituendo `utente` con il nome scelto in Imager. Se il nome non si risolve, usa l’indirizzo IP assegnato dal router.

Esegui questi comandi sul Raspberry.

```bash
sudo apt update && sudo apt install -y git python3
cd ~
git clone https://github.com/abrosio/Astronomy-ServerNTP-GPS.git ServerNTP
cd ~/ServerNTP
python3 ServerNTP.py verifica
```

Il comando `verifica` controlla il modello e mostra le modifiche previste. Se termina senza errori, avvia l’installazione.

```bash
sudo python3 ServerNTP.py installa
```

Digita `INSTALLA` quando richiesto e conferma l’installazione dei pacchetti. Lo script configura la porta GPS a 9600 baud, il PPS e il servizio NTP. Al termine riavvia con `sudo reboot`.

## 4. Controlla che funzioni

Dopo il riavvio attendi qualche minuto per l’aggancio del GPS, poi esegui sul Raspberry.

```bash
cd ~/ServerNTP
python3 ServerNTP.py stato
```

Il server usa il GPS quando lo stato riporta **PPS selezionato, impulsi presenti e Stratum 1**. Se compare una sorgente di rete, sta usando un riferimento orario via Internet. Se compare Stratum 10 con riferimento locale, sta fornendo un’ora stimata.

Se il PPS non viene selezionato, controlla il fix con `cgps -s` (esci con `q`), gli impulsi con `sudo ppstest /dev/pps0` (esci con Ctrl+C) e il cablaggio sul pin 12. Per maggiori dettagli esegui `python3 ServerNTP.py diagnosi`.

## 5. Usa il server in rete

Imposta `serverntp.local` o l’IP del Raspberry come indirizzo NTP sui dispositivi della tua rete. Il servizio usa **UDP 123** e autorizza le reti IPv4 private. Evita di inoltrare questa porta dal router verso Internet.

Per scaricare gli aggiornamenti del codice, esegui `git -C ~/ServerNTP pull --ff-only`. Le eventuali modifiche alla configurazione si applicano seguendo le istruzioni della nuova versione.

## Licenza

[MIT](LICENSE)
