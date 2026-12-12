#!/usr/bin/env python3
"""ABObservatory GPS NTP Server 1.2 - Raspberry Pi 3 B+ / Trixie arm64.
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
# Permetti ai client sulla rete 192.168.1.x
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
GPSD_OPTIONS="-n"
"""
AVAHI = """<?xml version="1.0" standalone="no"?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name>Server NTP</name>
  <service><type>_ntp._udp</type><port>123</port></service>
</service-group>
"""
boot = Path('/boot/firmware/config.txt')
cmdline = boot.with_name('cmdline.txt')
hosts = Path('/etc/hosts')
configs = {Path('/etc/chrony/chrony.conf'):CHRONY, Path('/etc/default/gpsd'):GPSD,
           Path('/etc/avahi/services/abobservatory-ntp.service'):AVAHI}
files = [boot,cmdline,hosts,Path('/etc/hostname'),Path('/etc/machine-info'),*configs]
def read(p):
    return Path(p).read_text(errors='replace') if Path(p).exists() else ''
def capture(cmd):
    try:
        return subprocess.run(cmd.split(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              timeout=8,text=True,errors='replace').stdout.strip()
    except Exception as e:
        return str(e)
def classify(sources,tracking,pulses):
    if re.search(r'(?m)^#\*\s+PPS\s',sources):
        if not pulses:
            return 'ATTENZIONE: PPS selezionato ma impulsi recenti su pps0 non verificati.'
        if re.search(r'(?m)^Stratum\s*:\s*1\s*$',tracking) and re.search(r'(?m)^Leap status\s*:\s*Normal\s*$',tracking):
            return 'OK: PPS selezionato, impulsi presenti e Stratum 1.'
        return 'PPS selezionato. Verificare Stratum e Leap status.'
    if re.search(r'(?m)^\^\*',sources):
        return 'ATTENZIONE: sorgente NTP di rete selezionata. PPS non in uso.'
    if re.search(r'(?m)^Stratum\s*:\s*10\s*$',tracking):
        return 'ATTENZIONE: Stratum 10, possibile ora locale stimata. PPS non in uso.'
    return 'PPS non confermato. Controllare i servizi e il fix GPS.'

def status():
    print('Indirizzi:',capture('hostname -I'))
    path=Path('/sys/class/pps/pps0')
    name=read(path/'name').strip()
    first=read(path/'assert').strip()
    time.sleep(2.2)
    last=read(path/'assert').strip()
    print('pps0:',name or 'assente',first,'->',last)
    sources=capture('chronyc -n sources')
    tracking=capture('chronyc -n tracking')
    print(sources,tracking,sep='\n')
    verdict=classify(sources,tracking,bool(first and last and first!=last and name.startswith('pps@')))
    print(verdict)
    return verdict.startswith('OK:')

def diagnostic():
    for cmd in ['ethtool -T eth0','chronyc -n serverstats','hostnamectl --static','hostnamectl --pretty','uptime -p',
                'systemctl is-active chrony gpsd gpsd.socket avahi-daemon serial-getty@ttyS0.service',
                'systemctl show gpsd -p ExecStart -p DropInPaths',
                'ls -l /dev/serial0 /dev/pps0 /dev/pps1','chronyc -n tracking',
                'chronyc -n sources -v','chronyc -n sourcestats','chronyc -n selectdata',
                'dpkg-query -W chrony gpsd gpsd-clients gpsd-tools pps-tools avahi-daemon']:
        print('\n$',cmd,'\n',capture(cmd))
    print('Console:',[v for v in read('/proc/cmdline').split() if v.startswith('console=')])
    print('Boot:',[l for l in read(boot).splitlines() if re.search('uart|pps|bluetooth',l,re.I)])
    for p in list(configs)[:2]:
        print(p,'uguale al testo recuperato:',read(p).strip()==configs[p].strip())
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
def patch_boot(s):
    s=re.sub(r'(?m)^([ \t]*enable_uart=)0([ \t]*(?:#.*)?)$',r'\g<1>1\2',s)
    for key,value in [('dtoverlay=pps-gpio','dtoverlay=pps-gpio,gpiopin=18'),
                      ('enable_uart=','enable_uart=1'),('init_uart_baud=','init_uart_baud=9600')]:
        lines=[l.split('#')[0].strip() for l in s.splitlines() if l.strip().startswith(key)]
        if lines and lines!=[value]: raise ValueError('Controllare prima '+str(lines))
        if not lines:
            if '# ABObservatory GPS + PPS' not in s: s=s.rstrip()+'\n\n[all]\n# ABObservatory GPS + PPS\n'
            s=s.rstrip()+'\n'+value+'\n'
    return s
def patch_hosts(s):
    if re.search(r'(?m)^127\.0\.1\.1[ \t]+',s):
        return re.sub(r'(?m)^(127\.0\.1\.1[ \t]+)\S+',r'\g<1>serverntp',s)
    return s.rstrip()+'\n127.0.1.1\tserverntp\n'
def patch_cmd(s):
    if len(s.strip().splitlines())!=1: raise ValueError('cmdline.txt anomalo')
    return ' '.join(x for x in s.split() if not re.match(r'^console=(serial0|ttyS0|ttyAMA0)(,|$)',x))+'\n'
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
    if b.stat().st_uid!=0 or b.stat().st_mode & 0o022 or b.parent!=Path('/var/backups') or not b.name.startswith('ServerNTP-') or not (b/'completo').is_file():
        raise ValueError('Backup non valido')
    for p in files:
        q=b/p.relative_to('/')
        if q.exists():
            write(p,read(q))
            if p.parent!=boot.parent:
                os.chown(p,q.stat().st_uid,q.stat().st_gid)
                shutil.copymode(q,p)
        elif p in configs or p==Path('/etc/machine-info'): p.unlink(missing_ok=True)
    print('File ripristinati. Pacchetti e abilitazioni dei servizi invariati. Riavviare.')
def install():
    if 'Raspberry Pi 3 Model B Plus' not in read('/proc/device-tree/model') or 'VERSION_CODENAME=trixie' not in read('/etc/os-release') or capture('dpkg --print-architecture')!='arm64':
        raise ValueError('Richiesto Raspberry Pi 3 B+ Trixie arm64')
    if not os.path.ismount(boot.parent):
        raise ValueError('Montare la partizione di avvio in /boot/firmware prima di procedere')
    if not boot.is_file() or not hosts.is_file() or any(p.is_symlink() for p in files):
        raise ValueError('Controllare i file di sistema')
    changes={boot:patch_boot(read(boot)),cmdline:patch_cmd(read(cmdline)),hosts:patch_hosts(read(hosts)),**configs}
    print('Solo su nuova SD dedicata. Nome serverntp / Server NTP. Scollegare il vecchio server.')
    print('Come in origine, allow all consente NTP a tutte le reti raggiungibili. Usare solo su LAN isolata da Internet in ingresso.')
    print('local stratum 10 può fornire ora stimata senza sorgenti valide. APT può sostituire il servizio orario.')
    if input('Per procedere digita INSTALLA: ')!='INSTALLA': return
    b=Path('/var/backups')/datetime.now().strftime('ServerNTP-%Y%m%d-%H%M%S')
    b.mkdir(mode=0o700,parents=True)
    for p in files:
        if p.exists():
            q=b/p.relative_to('/')
            q.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,q)
            os.chown(q,p.stat().st_uid,p.stat().st_gid)
    (b/'completo').touch()
    print('Per ripristinare i file: sudo python3 ServerNTP.py ripristina',b)
    print('Backup configurazioni:',b,flush=True)
    run('apt-get','update')
    run('apt-get','install','chrony','gpsd','gpsd-clients','gpsd-tools','pps-tools','python3-gps','avahi-daemon','ethtool')
    # Su un sistema vergine conservare anche i file forniti dai pacchetti.
    for p in configs:
        q=b/p.relative_to('/')
        if p.exists() and not q.exists():
            q.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,q)
            os.chown(q,p.stat().st_uid,p.stat().st_gid)
    apply_config(changes,b)

def apply_config(changes,b):
    # Verifica di sintassi prima di sostituire i file di sistema.
    check=b/'chrony-check.conf'
    check.write_text(CHRONY, encoding='utf-8')
    run('chronyd','-p','-f',str(check))
    for p,data in changes.items(): write(p,data)
    run('chronyd','-p','-f','/etc/chrony/chrony.conf')
    run('hostnamectl','--static','set-hostname','serverntp')
    run('hostnamectl','--pretty','set-hostname','Server NTP')
    run('systemctl','enable','gpsd.socket','gpsd.service','chrony.service','avahi-daemon.service')
    print('Installazione terminata. Riavvia con sudo reboot. Dopo il fix GPS esegui python3 ServerNTP.py diagnosi')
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
    for name,g in zip(['Metodo precedente','Metodo ottimizzato'],groups):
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

if __name__=='__main__':
    args=sys.argv[1:]
    if args[:1]==['test-pc'] and len(args)<=2:
        try: bench(args[1] if len(args)==2 else 'serverntp.local')
        except (RuntimeError,OSError) as exc: sys.exit(str(exc)+' | Controllare indirizzo IPv4 e UDP 123.')
    elif args==['stato'] and sys.platform=='linux': sys.exit(0 if status() else 1)
    elif args==['diagnosi'] and sys.platform=='linux': diagnostic()
    elif not args: print(__doc__)
    elif sys.platform!='linux' or os.geteuid()!=0: sys.exit('Richiesti Linux e sudo')
    elif args==['installa']:
        try: install()
        except (ValueError,OSError,subprocess.CalledProcessError) as exc:
            sys.exit('Installazione interrotta. Verificare prima di riavviare. '+str(exc))
    elif len(args)==2 and args[0]=='ripristina':
        if input('Per sostituire le configurazioni correnti digita RIPRISTINA: ')=='RIPRISTINA':
            restore(Path(args[1]).resolve())
    else: sys.exit(__doc__)
