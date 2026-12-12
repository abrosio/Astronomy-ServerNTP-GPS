# ABObservatory GPS NTP Server

**Versione 1.2 · Raspberry Pi 3 Model B+ · Raspberry Pi OS Lite 64 bit (Trixie)**

Un server orario per la rete locale basato su GPS e Chrony. Il ricevitore comunica data e ora UTC tramite la porta seriale (NMEA). Il segnale PPS genera un impulso al secondo che permette a Chrony di individuare con precisione l'inizio di ogni secondo. I computer della rete possono interrogare il Raspberry Pi via NTP sulla porta **UDP 123**.

Con il GPS agganciato e il PPS selezionato, il server opera a **Stratum 1**. Se il GPS manca, Chrony può selezionare una sorgente Internet. La modalità locale a Stratum 10 può continuare a distribuire un'ora stimata in assenza di riferimenti validi. Per applicazioni che richiedono UTC verificato, controlla sempre la sorgente attiva.

[Hardware](#1-hardware-e-collegamenti) · [Installazione](#3-installazione-da-git) · [GPS e PPS](#5-verifica-del-gps-e-del-pps) · [Collaudo NTP](#6-collaudo-ntp-sul-raspberry-pi) · [Problemi](#7-risoluzione-dei-problemi)

## 1. Hardware e collegamenti

### Configurazione di riferimento

| Componente | Configurazione rilevata sul Raspberry Pi |
| --- | --- |
| Scheda | Raspberry Pi 3 Model B+ Rev 1.4, connettore a 40 pin |
| Sistema | Trixie (Debian 13), arm64 |
| Ricevitore GPS | NMEA su UART a 9600 baud, uscita PPS separata |
| Seriale | `/dev/serial0` collegata a `/dev/ttyS0` |
| Impulso di sincronizzazione | GPIO18 (BCM), pin fisico 12, `/dev/pps0` |
| Servizi | GPSD per NMEA, Chrony per la sincronizzazione e il servizio NTP |
| Nome in rete | `serverntp.local` |

### Materiale necessario

- Raspberry Pi 3 Model B+, microSD dedicata, alimentatore adatto e rete Ethernet consigliata.
- Ricevitore GPS con antenna, uscita NMEA su UART a **9600 baud** e uscita **1 PPS**. Un ricevitore solo USB richiede una configurazione diversa.
- Accesso a Internet per scaricare Git, il progetto e i pacchetti di sistema.

### Cablaggio del ricevitore GPS

Spegni il Raspberry e scollega l'alimentazione prima di cablare. La numerazione GPIO è BCM. I numeri fisici si riferiscono al connettore a 40 pin.

| Segnale sul GPS | Raspberry Pi | Pin fisico |
| --- | --- | --- |
| GND | Massa comune | 6, ad esempio |
| TX, uscita NMEA | GPIO15, RXD | 10 |
| PPS, uscita a 1 Hz | GPIO18 | 12 |
| RX, opzionale per inviare comandi al GPS | GPIO14, TXD | 8 |
| VCC | Solo se il modulo accetta 3,3 V e il suo assorbimento è compatibile | 1 oppure 17 |
| VCC | Solo se la scheda richiede 5 V e ha uscite logiche compatibili a 3,3 V | 2 oppure 4 |

Le due righe VCC sono alternative. **Collega una sola alimentazione**, dopo aver controllato la scheda tecnica del ricevitore. Il collegamento GPS TX → Raspberry RX basta per ricevere le frasi NMEA. Per il PPS usa il **pin fisico 12**, perché il numero 18 nel file di avvio è il numero BCM.

**Usa segnali logici a 3,3 V.** Controlla separatamente la tensione di alimentazione e i livelli di TX e PPS. Se le uscite sono a 5 V serve un adattatore di livello. Con una scheda HAT verifica che il PPS sia instradato su GPIO18 prima di procedere. Posiziona l'antenna con una buona visuale del cielo.

## 2. Preparazione del Raspberry Pi

1. Con [Raspberry Pi Imager](https://www.raspberrypi.com/software/) scrivi Raspberry Pi OS Lite **Trixie a 64 bit** su una microSD dedicata. Conserva una copia della scheda precedente.
2. Nelle personalizzazioni imposta nome host `serverntp`, utente e credenziali, abilita SSH e configura la rete. Evita due dispositivi con lo stesso nome o indirizzo IP sulla LAN.
3. Avvia il Raspberry. Se lavori direttamente sul Raspberry, apri il terminale e passa alla verifica della piattaforma. Per lavorare via SSH esegui il comando seguente sostituendo `utente` con il nome scelto. Se il nome locale non si risolve, usa l'IP assegnato dal router.

```bash
ssh utente@serverntp.local
```

Esegui tutti i comandi successivi sul Raspberry Pi. Verifica piattaforma e sistema.

```bash
cat /proc/device-tree/model && echo
grep VERSION_CODENAME /etc/os-release
dpkg --print-architecture
```

Devono comparire `Raspberry Pi 3 Model B Plus`, `trixie` e `arm64`. Per altri modelli o sistemi verifica la compatibilità dell'installer prima di proseguire.

## 3. Installazione da Git

L'installazione modifica la configurazione di avvio, la console seriale, il nome host e i servizi orari. Usa SSH via rete o una tastiera con monitor. Annota il percorso del backup mostrato dall'installer.

```bash
sudo apt update
sudo apt install -y git python3 less nano
cd ~
git clone https://github.com/abrosio/ServerNTP.git
cd ~/ServerNTP
git log -1 --oneline
less ServerNTP.py
```

Premi `q` per uscire dalla lettura. Dopo aver verificato il codice, avvia l'installazione.

```bash
sudo python3 ServerNTP.py installa
```

Digita **INSTALLA** quando richiesto e conferma i pacchetti proposti da APT dopo aver controllato eventuali sostituzioni. Lo script prepara UART, PPS, GPSD, Chrony e la risoluzione del nome locale tramite Avahi. Se compare un errore, risolvilo prima di proseguire. A installazione conclusa riavvia.

```bash
sudo reboot
```

La sessione SSH si chiude. Attendi il riavvio e ricollegati dal PC con `ssh utente@serverntp.local`.

## 4. Configurazione della rete e delle sorgenti

### Verifica della configurazione hardware

L’installer configura la seriale e il PPS. Dopo il riavvio controlla le impostazioni effettive prima di intervenire sui file.

```bash
grep -E '^(enable_uart=|init_uart_baud=|dtoverlay=pps-gpio)' /boot/firmware/config.txt
readlink -f /dev/serial0
cat /sys/class/pps/pps0/name
grep -E '^(DEVICES|GPSD_OPTIONS)=' /etc/default/gpsd
```

Sul sistema di riferimento le tre righe di avvio sono le seguenti. Evita di aggiungerle una seconda volta.

```ini
enable_uart=1
init_uart_baud=9600
dtoverlay=pps-gpio,gpiopin=18
```

La seriale risolve a `/dev/ttyS0`. In `/etc/default/gpsd` verifica queste impostazioni.

```ini
DEVICES="/dev/serial0 /dev/pps0"
GPSD_OPTIONS="-n"
```

Se compare anche `/dev/pps1`, identifica il dispositivo collegato al GPIO con `grep . /sys/class/pps/pps*/name`. Sul Raspberry di riferimento è `pps0` (`pps@12.-1`). Il secondo dispositivo può essere associato alla seriale.

### Accesso dalla rete locale

Riserva nel router un indirizzo DHCP stabile per il Raspberry. Gli esempi seguenti usano `192.168.1.50` su `192.168.1.0/24`. Sostituiscili con i valori della tua rete.

```bash
ip -4 addr show
ip -4 route
cat /etc/default/gpsd
sudo chronyd -p | grep -E '^(allow|deny|pool|server|refclock|local)'
```

Controlla che GPSD legga `/dev/serial0` e `/dev/pps0` e che Chrony abbia una sorgente NMEA e una PPS agganciata a NMEA. Per limitare il servizio alla LAN, apri la configurazione.

```bash
sudo cp -a /etc/chrony/chrony.conf /etc/chrony/chrony.conf.prima-lan
sudo nano /etc/chrony/chrony.conf
```

Sostituisci eventuali direttive permissive come `allow all` o `allow` senza argomenti con la rete dei client. Rimuovi eventuali altre autorizzazioni non necessarie.

```conf
allow 192.168.1.0/24
```

Se vuoi che i client riconoscano la perdita della sincronizzazione esterna, commenta la direttiva `local stratum 10` anteponendo `#`. Lasciandola attiva, i client possono ricevere un'ora stimata anche quando GPS e Internet mancano. Salva con Ctrl+O, Invio ed esci con Ctrl+X.

```bash
sudo chronyd -p > /dev/null && sudo systemctl restart chrony
systemctl is-active chrony gpsd avahi-daemon
sudo ss -lunp | grep ':123 '
```

Consenti UDP 123 solo dalle reti autorizzate nel firewall, anche per IPv6. Evita l'inoltro della porta dal router verso Internet. Mantieni GPSD e i comandi di amministrazione locali.

## 5. Verifica del GPS e del PPS

```bash
cd ~/ServerNTP
python3 ServerNTP.py stato
ls -l /dev/serial0 /dev/pps0
cgps -s
```

Attendi un fix valido, preferibilmente 3D, con data e ora UTC corrette. Il primo aggancio può richiedere diversi minuti. Esci con `q`. Verifica poi gli impulsi.

```bash
sudo ppstest /dev/pps0
```

La sequenza `assert` deve aumentare di circa un'unità al secondo. Interrompi con Ctrl+C. Dopo alcuni minuti controlla quale sorgente disciplina l'orologio.

```bash
chronyc sources -v
chronyc tracking
```

| Indicazione | Interpretazione |
| --- | --- |
| `#* PPS` | Chrony ha selezionato il PPS locale. |
| `#? NMEA` | Può essere normale con `noselect`. Verifica che arrivino campioni tramite `Reach` e `LastRx`. |
| `^*` accanto a un server | Il riferimento attivo è un server NTP di rete. |
| `Reach 377` | Le ultime otto interrogazioni hanno avuto successo. |
| `Stratum 10` con riferimento locale | Ora stimata, senza conferma del GPS. |

**Collaudo riuscito** quando `sources` mostra `#* PPS`, `tracking` riporta il riferimento PPS, `Stratum 1` e `Leap status: Normal` e il test locale del paragrafo seguente riceve una risposta valida. La precisione dichiarata nella configurazione del PPS non garantisce la stessa accuratezza sui client. Latenza, asimmetria della rete e sistema operativo influenzano la misura.

## 6. Collaudo NTP sul Raspberry Pi

Dal terminale del Raspberry verifica il servizio senza modificare l’orologio. Controlla gli indirizzi in ascolto e individua l’IPv4 del Raspberry sulla LAN. Nel test Python sostituisci `192.168.1.50` con questo indirizzo, incluso nella rete autorizzata.

```bash
sudo ss -lunp | grep ':123 '
hostname -I
python3 - <<'PY'
import socket
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.settimeout(3)
    sock.connect(("192.168.1.50", 123))
    sock.send(bytes([0x23]) + bytes(47))
    try:
        data = sock.recv(512)
    except socket.timeout:
        raise SystemExit("Timeout. Controlla Chrony e la rete autorizzata.")
if len(data) < 48 or (data[0] & 7) != 4:
    raise SystemExit("Risposta NTP non valida")
if (data[0] >> 6) == 3 or not 1 <= data[1] <= 15:
    raise SystemExit("Sorgente non sincronizzata o richiesta rifiutata")
print("Stratum", data[1], "RefID", data[12:16].hex())
if data[1] == 1 and data[12:16] == b"PPS" + bytes(1):
    print("OK - NTP locale sincronizzato con PPS")
else:
    print("NTP attivo. Verifica la sorgente con chronyc sources -v")
PY
```

Il test locale verifica il servizio sulla scheda. La raggiungibilità dagli altri dispositivi dipende anche dal firewall e dalla rete. Per controllare dal Raspberry se arrivano richieste dalla LAN, esegui `sudo chronyc clients` dopo che un dispositivo ha interrogato il server.

## 7. Risoluzione dei problemi

Esegui sul Raspberry la diagnostica e consulta i log dell'avvio corrente.

```bash
cd ~/ServerNTP
python3 ServerNTP.py diagnosi
sudo journalctl -b -u gpsd -u chrony -u avahi-daemon -n 100 --no-pager
grep -E 'enable_uart|init_uart_baud|pps-gpio' /boot/firmware/config.txt
cat /boot/firmware/cmdline.txt
```

| Sintomo | Cosa controllare |
| --- | --- |
| Nome `.local` irraggiungibile | Prova l'IP assegnato dal router al Raspberry, verifica Avahi e la disponibilità di mDNS sulla stessa LAN. |
| `cgps` senza dati | Controlla TX del GPS verso pin 10, massa comune, 9600 baud e UART attiva. Cerca una console seriale ancora assegnata alla UART in `cmdline.txt`. |
| Dati presenti ma nessun fix | Controlla antenna, alimentazione e visibilità del cielo. |
| `/dev/pps0` assente | Verifica `dtoverlay=pps-gpio,gpiopin=18` e il riavvio. |
| PPS presente ma senza impulsi | Verifica pin fisico 12, fix GPS e abilitazione dell'uscita PPS sul ricevitore. |
| PPS mai selezionato | Controlla `ntpshmmon`, ora NMEA, `Reach` e `LastRx`. Un impulso da solo non identifica il secondo UTC. |
| Timeout dal client | Verifica indirizzo, rete `allow`, firewall UDP 123 e isolamento tra client Wi-Fi. |

## 8. Aggiornamento e reinstallazione

### Reinstallazione su una nuova microSD

1. Conserva la vecchia scheda e annota il nome utente, la prenotazione DHCP, la rete autorizzata e le eventuali modifiche a Chrony.
2. Mantieni il cablaggio della sezione 1. Prepara la nuova scheda seguendo la sezione 2.
3. Ripeti la sezione 3 per scaricare il progetto da GitHub e installarlo. Se devi riprodurre una revisione precisa, prima di eseguire l’installer usa `git checkout --detach HASH` sostituendo `HASH` con il codice del commit salvato in precedenza.
4. Ripristina la rete autorizzata e la politica di fallback della sezione 4. Ripeti le verifiche delle sezioni 5 e 6.

Per annotare il commit della versione funzionante esegui `git -C ~/ServerNTP rev-parse HEAD` e conserva il risultato fuori dalla microSD.

### Aggiornamento di una copia già installata

```bash
cd ~/ServerNTP
git status --short
git pull --ff-only
git log -1 --oneline
python3 ServerNTP.py stato
```

Git aggiorna i sorgenti. Le configurazioni attive restano invariate finché non vengono modificate o reinstallate. Prima di ripetere l'installazione salva le personalizzazioni, in particolare la rete `allow` e la modalità `local`. Dopo ogni modifica ripeti il collaudo.

Per tornare alla situazione precedente conserva il backup indicato dall'installer. Controlla le opzioni disponibili con `python3 ServerNTP.py` prima di procedere. Per recuperare anche pacchetti, servizi e stato di avvio usa l'immagine completa della microSD salvata prima dell'installazione.

## Documentazione tecnica

- [Raspberry Pi · UART e GPIO](https://www.raspberrypi.com/documentation/computers/configuration.html#configure-uarts)
- [Chrony · configurazione delle sorgenti e accesso alla rete](https://chrony-project.org/doc/4.6/chrony.conf.html)
- [Chrony · lettura di sources e tracking](https://chrony-project.org/doc/4.6/chronyc.html)
- [Raspberry Pi · posizione del GPIO18 sul connettore](https://pinout.xyz/pinout/pin12_gpio18/)
