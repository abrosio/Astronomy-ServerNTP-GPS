#!/usr/bin/env python3
"""ABObservatory GPS NTP Server 1.3.1 - Raspberry Pi 3 / Raspberry Pi OS Trixie arm64.
python3 ServerNTP.py verifica
python3 ServerNTP.py stato
python3 ServerNTP.py diagnosi
py ServerNTP.py test-pc serverntp.local
sudo python3 ServerNTP.py installa
sudo python3 ServerNTP.py ripristina /var/backups/ServerNTP-...
Il ripristino riguarda i file, non i pacchetti o lo stato dei servizi.
"""
import os, re, sys, shutil, tempfile, subprocess, time, json, socket
from pathlib import Path
from datetime import datetime
CHRONY = """# Welcome to the chrony configuration file. See chrony.conf(5) for more
# ---------- Sorgenti NTP Internet (fallback) ----------
pool pool.ntp.org iburst
pool it.pool.ntp.org iburst

# ---------- GPS NMEA + PPS ----------
# Dati NMEA da gpsd (SHM 0)
refclock SHM 0 refid NMEA offset 0.0 precision 1e-3 poll 0 noselect

# PPS come sorgente primaria, agganciato a NMEA
refclock PPS /dev/pps0 refid PPS lock NMEA precision 1e-7 poll 3 prefer trust

# ---------- Comportamento di server LAN ----------
 # Reti autorizzate
allow all

# Se perdi tutte le sorgenti, continua a servire tempo stimato
local stratum 10

# ---------- Opzioni consigliate ----------
# Correggi subito se l’orologio è sballato
makestep 1.0 3

# File di drift e log
driftfile /var/lib/chrony/chrony.drift
logdir /var/log/chrony
log tracking measurements statistics

rtcsync
leapsectz right/UTC

# Consenti i comandi chronyc solo in locale (consigliato)
bindcmdaddress 127.0.0.1
bindcmdaddress ::1
cmdallow 127.0.0.1
cmdallow ::1
"""
GPSD = """# Devices gpsd should collect to at boot time.

START_DAEMON="true"
USBAUTO="true"
DEVICES="/dev/serial0 /dev/pps0"
GPSD_OPTIONS="-n -s 9600"
"""
AVAHI = """<?xml version="1.0" standalone="no"?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name>Server NTP</name>
  <service><type>_ntp._udp</type><port>123</port></service>
</service-group>
"""
import argparse
import ipaddress

def read(p):
    p = Path(p)
    return p.read_text(encoding="utf-8") if p.exists() else ""

def capture(cmd):
    try:
        return subprocess.run(cmd.split(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=8, text=True, errors="replace",
                              env=dict(os.environ, LC_ALL="C")).stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)

def profile(model, compatible, arch):
    model = model.strip("\0 \n")
    if not re.fullmatch(r"Raspberry Pi 3 Model (?:A Plus|B(?: Plus)?)(?: Rev [0-9.]+)?", model):
        raise ValueError("Richiesto Raspberry Pi 3 Model A+, B o B+.")
    if arch != "arm64":
        raise ValueError("Richiesto Raspberry Pi OS a 64 bit (arm64).")
    return "classic", "/dev/serial0"


def boot_path():
    for parent in (Path("/boot/firmware"), Path("/boot")):
        if all((parent / name).is_file() for name in ("config.txt","cmdline.txt")):
            return parent / "config.txt"
    return Path("/boot/firmware/config.txt")

boot = boot_path()
cmdline = boot.with_name("cmdline.txt")
hosts = Path("/etc/hosts")
chrony = Path("/etc/chrony/chrony.conf")
gpsd = Path("/etc/default/gpsd")
avahi = Path("/etc/avahi/services/abobservatory-ntp.service")
configs = {chrony:CHRONY, gpsd:GPSD, avahi:AVAHI}
files = [boot,cmdline,hosts,Path("/etc/hostname"),Path("/etc/machine-info"),*configs]
START = "# BEGIN ServerNTP"
END = "# END ServerNTP"

def patch_boot(s, family, gpio):
    if s.count(START) != s.count(END) or s.count(START)>1:
        raise ValueError("Blocco ServerNTP incompleto in config.txt")
    if START in s:
        if s.index(END)<s.index(START):
            raise ValueError("Blocco ServerNTP invertito")
        s = s[:s.index(START)] + s[s.index(END)+len(END):].lstrip("\r\n")
    wanted = ["dtoverlay=pps-gpio,gpiopin="+str(gpio)]
    if family == "rp1":
        wanted.append("dtoverlay=uart0-pi5")
    else:
        wanted.extend(["enable_uart=1","init_uart_baud=9600"])
    remaining = list(wanted)
    section = "all"
    for line in s.splitlines():
        item = re.sub(r"\s+", "", line.partition("#")[0])
        if item.startswith("["):
            section = item.strip("[]").lower()
        if item in ("dtparam=uart0=on","dtparam=uart0","dtoverlay=uart0") and family=="rp1":
            item = "dtoverlay=uart0-pi5"
        for setting in wanted:
            key = setting.split(",")[0] if setting.startswith("dtoverlay=") else setting.split("=")[0]+"="
            if item.startswith(key):
                if item != setting or section != "all" or item not in remaining:
                    raise ValueError("Configurazione duplicata, condizionale o incompatibile: "+line)
                remaining.remove(setting)
        if family=="rp1" and item in ("dtparam=uart0=off","enable_rp1_uart=1"):
            raise ValueError("Verificare UART0: "+line)
    if not remaining:
        return s
    return s.rstrip()+"\n\n" + "\n".join([START,"[all]"]+remaining+[END])+"\n"

def patch_cmd(s, family):
    if len(s.strip().splitlines())!=1:
        raise ValueError("cmdline.txt deve contenere una sola riga")
    names = ("ttyAMA0",) if family=="rp1" else ("serial0","ttyS0","ttyAMA0")
    return " ".join(x for x in s.split() if x.split(",")[0] not in
                    {"console="+name for name in names})+"\n"

def pps_device():
    match = re.search(r"(?m)^\s*refclock\s+PPS\s+/dev/(pps\d+)\b",read(chrony))
    return match.group(1) if match else "pps0"

def classify(sources, tracking, pulses):
    if re.search(r"(?m)^#\*\s+PPS\s",sources):
        if not pulses:
            return "ATTENZIONE: impulsi PPS recenti non verificati."
        if re.search(r"(?m)^Stratum\s*:\s*1\s*$",tracking) and re.search(
            r"(?m)^Leap status\s*:\s*Normal\s*$",tracking):
            return "OK: PPS selezionato, impulsi presenti e Stratum 1."
        return "PPS selezionato. Verificare Stratum e Leap status."
    if re.search(r"(?m)^\^\*",sources):
        return "ATTENZIONE: sorgente NTP di rete selezionata. PPS non in uso."
    if re.search(r"(?m)^Stratum\s*:\s*10\s*$",tracking):
        return "ATTENZIONE: Stratum 10, possibile ora locale stimata."
    return "PPS non confermato. Controllare i servizi e il fix GPS."

def status():
    print("Indirizzi:",capture("hostname -I"))
    path=Path("/sys/class/pps")/pps_device()
    name=read(path/"name").strip()
    first=read(path/"assert").strip()
    time.sleep(2.2)
    last=read(path/"assert").strip()
    print(path.name,name or "assente",first,"->",last)
    sources=capture("chronyc -n sources")
    tracking=capture("chronyc -n tracking")
    print(sources,tracking,sep="\n")
    verdict=classify(sources,tracking,bool(first and last and first!=last and
                                           name.startswith(("pps@","pps-gpio"))))
    print(verdict)
    return verdict.startswith("OK:")

def diagnostic():
    for cmd in ['ethtool -T eth0','chronyc -n serverstats','hostnamectl --static','hostnamectl --pretty','uptime -p',
                'systemctl is-active chrony gpsd gpsd.socket avahi-daemon serial-getty@ttyS0.service serial-getty@ttyAMA0.service',
                'systemctl show gpsd -p ExecStart -p DropInPaths',
                'ls -l /dev/serial0 /dev/ttyAMA0 /dev/pps0 /dev/pps1','chronyc -n tracking',
                'chronyc -n sources -v','chronyc -n sourcestats','chronyc -n selectdata',
                'dpkg-query -W chrony gpsd gpsd-clients gpsd-tools pps-tools avahi-daemon']:
        print('\n$',cmd,'\n',capture(cmd))
    print('Console:',[v for v in read('/proc/cmdline').split() if v.startswith('console=')])
    print('Boot:',[l for l in read(boot).splitlines() if re.search('uart|pps|bluetooth',l,re.I)])
    for p in list(configs)[:2]:
        print(p,[x for x in read(p).splitlines() if x.startswith(("DEVICES","GPSD_OPTIONS","refclock","allow","local"))])
    for p in Path('/etc/avahi/services').glob('*.service'):
        if '_ntp._udp' in read(p): print('Servizio NTP:',p,re.findall(r'<name.*?>(.*?)</name>',read(p)))
    for i in range(2):
        for p in sorted(Path('/sys/class/pps').glob('pps*')):
            print(p.name,read(p/'name').strip(),read(p/'assert').strip())
        if not i: time.sleep(2.2)
    try:
        with socket.create_connection(('127.0.0.1',2947),timeout=3) as sock:
            sock.sendall(b'?WATCH={"enable":true,"json":true};\n')
            end=time.monotonic()+7
            with sock.makefile('rb') as stream:
                while time.monotonic()<end:
                    sock.settimeout(max(.1,end-time.monotonic()))
                    line=stream.readline()
                    if not line: break
                    d=json.loads(line)
                    if d.get('class') in ['TPV','SKY','PPS','TOFF','DEVICE']:
                        print({k:d[k] for k in ['class','mode','time','nSat','uSat','path','bps','real_sec'] if k in d})
    except Exception as e: print('GPSD:',e)
    print(capture('chronyc -n sources'))
def patch_hosts(s):
    if re.search(r'(?m)^127\.0\.1\.1[ \t]+',s):
        return re.sub(r'(?m)^(127\.0\.1\.1[ \t]+)\S+',r'\g<1>serverntp',s)
    return s.rstrip()+'\n127.0.1.1\tserverntp\n'
def run(*args):
    subprocess.run(args,check=True)
def write(p,data):
    if p.is_symlink(): raise ValueError(str(p)+' è un link')
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data.encode())
    tmp=Path(f.name)
    if p.parent!=boot.parent:
        tmp.chmod(0o644)
        if p.exists():
            st=p.stat()
            os.chown(tmp,st.st_uid,st.st_gid)
            tmp.chmod(st.st_mode & 0o777)
    tmp.replace(p)
def restore(b):
    if not os.path.ismount(boot.parent) or not (b/boot.relative_to('/')).is_file() or not (b/cmdline.relative_to('/')).is_file():
        raise ValueError("Partizione di avvio o backup non corrispondente")
    if b.parent!=Path('/var/backups') or not b.name.startswith('ServerNTP-') or not (b/'completo').is_file():
        raise ValueError('Backup non valido')
    for p in files:
        q=b/p.relative_to('/')
        if q.exists():
            write(p,read(q))
            if p.parent!=boot.parent:
                os.chown(p,q.stat().st_uid,q.stat().st_gid)
                shutil.copymode(q,p)
        elif p in configs or p==Path('/etc/machine-info'): p.unlink() if p.exists() else None
    print('File ripristinati. Pacchetti e abilitazioni dei servizi invariati. Riavviare.')
def plan(args):
    model=read("/proc/device-tree/model").rstrip("\0\n")
    arch=capture("dpkg --print-architecture")
    family, serial=profile(model,read("/proc/device-tree/compatible"),arch)
    if not re.search(r'^VERSION_CODENAME="?trixie"?$', read("/etc/os-release"), re.M):
        raise ValueError("Richiesto Raspberry Pi OS Trixie.")
    print(model,arch, family, boot)
    print("Sistema:", next((x for x in read("/etc/os-release").splitlines()
                             if x.startswith("PRETTY_NAME=")), "sconosciuto"))
    if not os.path.ismount(boot.parent):
        raise ValueError("Verificare il montaggio della partizione di avvio in "+str(boot.parent))
    if not all(p.is_file() for p in (boot,cmdline,hosts)) or any(p.is_symlink() for p in files):
        raise ValueError("Controllare config.txt, cmdline.txt, hosts e link simbolici.")
    if not Path("/run/systemd/system").is_dir():
        raise ValueError("Richiesto Raspberry Pi OS con systemd attivo")
    for tool in ("apt-get","systemctl","hostnamectl","dpkg"):
        if not shutil.which(tool):
            raise ValueError("Comando assente: "+tool)
    for name in (["pps-gpio","uart0-pi5"] if family=="rp1" else ["pps-gpio"]):
        overlay=boot.parent/"overlays"/(name+".dtbo")
        if not overlay.is_file():
            raise ValueError("Overlay mancante: "+str(overlay))
    gpio=args.pps_gpio
    if gpio in (14,15) or not 2<=gpio<=27:
        raise ValueError("Scegli un GPIO BCM libero da 2 a 27, esclusi 14 e 15")
    if not 0<=args.pps_index<=255:
        raise ValueError("Indice PPS non valido")
    pps="/dev/pps"+str(args.pps_index)
    networks=[ipaddress.ip_network(x) for x in args.lan] if args.lan else [
        ipaddress.ip_network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
    access="\n".join("allow "+str(n) for n in networks)
    print("GPS NMEA:",serial,"9600 baud | PPS GPIO",gpio,pps)
    print("Accesso NTP:\n"+access)
    print("Usare una scheda dedicata. Verificare che UART e GPIO siano liberi.")
    if "Compute Module" in model:
        print("Verificare sulla carrier board la disponibilità di GPIO14, GPIO15 e GPIO"+str(gpio))
    changes={boot:patch_boot(read(boot),family,gpio),cmdline:patch_cmd(read(cmdline),family),
             hosts:patch_hosts(read(hosts)),avahi:AVAHI,
             chrony:CHRONY.replace("/dev/pps0",pps).replace("allow all",access),
             gpsd:GPSD.replace("/dev/serial0",serial).replace("/dev/pps0",pps)}
    for path in (boot,cmdline):
        import difflib
        print("".join(difflib.unified_diff(read(path).splitlines(True),changes[path].splitlines(True),
                                             str(path),"proposta",n=0)))
    return changes

def install(args):
    changes=plan(args)
    if args.action=="verifica":
        print("Verifica preliminare completata. Nessun file modificato.")
        return
    print("Nome serverntp / Server NTP. Scollegare il vecchio server.")
    print("Le configurazioni GPSD e Chrony saranno sostituite. APT può sostituire il servizio orario.")
    print("local stratum 10 può fornire ora stimata senza sorgenti valide.")
    if input("Per procedere digita INSTALLA: ")!="INSTALLA":
        return
    b=Path("/var/backups")/datetime.now().strftime("ServerNTP-%Y%m%d-%H%M%S")
    b.mkdir(mode=0o700,parents=True)
    def save(p):
        q=b/p.relative_to("/")
        if p.is_symlink():
            raise ValueError("Link simbolico inatteso: "+str(p))
        if p.exists() and not q.exists():
            q.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,q)
            os.chown(q,p.stat().st_uid,p.stat().st_gid)
    for p in files:
        save(p)
    (b/"completo").touch()
    print("Ripristino dei file: sudo python3 ServerNTP.py ripristina",b,flush=True)
    run("apt-get","update")
    packages=["chrony","gpsd","gpsd-clients","pps-tools","python3-gps","avahi-daemon","ethtool"]
    if re.search(r"(?m)^Package: gpsd-tools$",capture("apt-cache show gpsd-tools")):
        packages.append("gpsd-tools")
    run("apt-get","install",*packages)
    for p in configs:
        save(p)
    check=b/"chrony-check.conf"
    check.write_text(changes[chrony],encoding="utf-8")
    run("chronyd","-p","-f",str(check))
    try:
        for p,data in changes.items():
            write(p,data)
        run("chronyd","-p","-f",str(chrony))
        run("hostnamectl","--static","set-hostname","serverntp")
        run("hostnamectl","--pretty","set-hostname","Server NTP")
        run("systemctl","enable","gpsd.socket","gpsd.service","chrony.service","avahi-daemon.service")
    except (OSError,ValueError,subprocess.CalledProcessError):
        print("Errore di configurazione. Ripristino dei file dal backup",b)
        restore(b)
        raise
    print("Installazione terminata. Riavvia con sudo reboot, poi python3 ServerNTP.py stato")

import struct, statistics, math
from datetime import timezone

def measure(host, ip, direct, port=123):
    # Modalità standard: stessa posizione dei timestamp del client originale.
    packet=bytearray(48)
    packet[0]=0x23
    def stamp():
        t=datetime.now(timezone.utc).timestamp()
        struct.pack_into('!Q',packet,40,int((t+2208988800)*2**32)%(2**64))
        return t
    if not direct: t1=stamp()
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(1.5)
        if direct:
            sock.connect((ip,port))
            t1=stamp()
            sock.send(packet)
        else:
            sock.sendto(packet,(host,port))
        data,peer=sock.recvfrom(512)
        t4=datetime.now(timezone.utc).timestamp()
    if peer!=(ip,port) or len(data)<48 or data[0]&7!=4 or data[24:32]!=packet[40:48]:
        raise ValueError('Risposta non corrispondente')
    if not data[1]: raise RuntimeError('Richieste rifiutate dal server')
    if data[0]>>6==3 or data[1]>=16: raise RuntimeError('Server non sincronizzato')
    def unix(pos):
        raw=struct.unpack_from('!Q',data,pos)[0]
        if not raw: raise ValueError('Timestamp nullo')
        t=raw/2**32-2208988800
        return t+round((t1-t)/2**32)*2**32
    t2,t3=unix(32),unix(40)
    rtt=(t4-t1)-(t3-t2)
    if not 0<=rtt<=.250 or t3<t2: raise ValueError('Campione fuori soglia')
    return rtt*1000,((t1-t2)+(t4-t3))*500,data[1],data[12:16]

def bench(host,port=123):
    ip=socket.gethostbyname(host)
    print('Server',host,ip,'- sola lettura. Tempi in ms. Offset positivo = PC avanti.')
    groups=[[],[]]
    refs=set()
    errors={}
    for i in range(30):
        for k in (i%2,1-i%2):
            try:
                delay,off,stratum,ref=measure(host,ip,k,port)
                groups[k].append((delay,off))
                refs.add((stratum,ref))
            except (OSError,ValueError) as e:
                errors[str(e)]=errors.get(str(e),0)+1
                if i>=2 and not any(groups): raise RuntimeError('Nessuna misura valida: '+str(errors))
        time.sleep(.1)
    for st,r in sorted(refs):
        print('Stratum',st,'RefID',r)
    if refs!={(1,b'PPS\x00')}:
        print('PPS stratum 1 non confermato per tutta la prova. Verificare chronyc sources.')
    if errors: print('Campioni scartati',errors)
    for name,g in zip(['Metodo standard','IP risolto e socket pronto prima di t1'],groups):
        print(name,len(g),'/30')
        if len(g)<8:
            print('Campioni insufficienti')
            continue
        delays=sorted(d for d,o in g)
        offsets=[o for d,o in sorted(g,key=lambda x:x[0])[:8]]
        med=statistics.median
        print('RTT min %.4f, mediano %.4f, p95 %.4f, mediana migliori 8 %.4f' %
              (delays[0],med(delays),delays[math.ceil(.95*len(g))-1],med(delays[:8])))
        print('Offset mediano migliori 8 %+.4f, deviazione assoluta mediana %.4f' %
              (med(offsets),med(abs(x-med(offsets)) for x in offsets)))
    print('Confronto relativo al Raspberry, non misura assoluta UTC.')

def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=parser.add_subparsers(dest="action")
    for mode in ("verifica","installa"):
        p=sub.add_parser(mode)
        p.add_argument("--pps-gpio",type=int,default=18,help="Numero BCM, predefinito 18")
        p.add_argument("--pps-index",type=int,default=0,help="Indice di /dev/ppsN")
        p.add_argument("--lan",action="append",help="Rete CIDR autorizzata, ripetibile")
    sub.add_parser("stato")
    sub.add_parser("diagnosi")
    sub.add_parser("test-pc").add_argument("host",nargs="?",default="serverntp.local")
    sub.add_parser("ripristina").add_argument("backup",type=Path)
    args=parser.parse_args()
    if not args.action:
        parser.print_help()
        return
    if args.action=="test-pc":
        return bench(args.host)
    if sys.platform!="linux":
        sys.exit("Richiesto Raspberry Pi OS")
    if args.action=="stato":
        return 0 if status() else 1
    if args.action=="diagnosi":
        return diagnostic()
    if args.action!="verifica" and os.geteuid()!=0:
        sys.exit("Richiesto sudo")
    if args.action=="ripristina":
        if input("Per sostituire le configurazioni correnti digita RIPRISTINA: ")=="RIPRISTINA":
            restore(args.backup.resolve())
        return
    install(args)

if __name__=="__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, OSError, subprocess.CalledProcessError, EOFError) as exc:
        sys.exit("Operazione interrotta: "+str(exc))
