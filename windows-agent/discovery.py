"""Descubrimiento en la red local: escaneo de dispositivos y aviso de vinculación entre agentes KRAI."""
import concurrent.futures as cf
import ipaddress
import json
import os
import re
import socket
import subprocess
import threading

PORT = 47800
PROBE_PORTS = {80: "web", 443: "web", 445: "windows", 3389: "escritorio remoto", 22: "ssh", 62078: "iphone",
               8009: "chromecast", 8008: "chromecast", 9100: "impresora", 631: "impresora", 1400: "sonos",
               8060: "roku", 4070: "echo", 55443: "echo", 8443: "web", 5353: "mdns"}
VENDORS = {"F0:27:2D": "Amazon", "68:54:FD": "Amazon", "FC:65:DE": "Amazon", "44:65:0D": "Amazon", "74:C2:46": "Amazon",
           "A4:08:01": "Amazon", "0C:47:C9": "Amazon", "38:F7:3D": "Amazon", "F4:F5:D8": "Google", "54:60:09": "Google",
           "3C:5A:B4": "Google", "DC:A6:32": "Raspberry Pi", "B8:27:EB": "Raspberry Pi", "00:1A:11": "Google",
           "3C:22:FB": "Apple", "F0:18:98": "Apple", "A4:83:E7": "Apple", "AC:BC:32": "Apple", "8C:85:90": "Apple",
           "FC:FB:FB": "Cisco", "00:50:56": "VMware", "00:15:5D": "Microsoft", "28:6C:07": "Xiaomi", "64:09:80": "Xiaomi",
           "5C:F3:70": "Samsung", "8C:79:F5": "Samsung", "F8:04:2E": "Samsung", "3C:2E:FF": "Apple", "00:17:88": "Philips Hue",
           "EC:FA:BC": "Espressif (IoT)", "24:0A:C4": "Espressif (IoT)", "30:AE:A4": "Espressif (IoT)", "B0:BE:76": "TP-Link",
           "50:C7:BF": "TP-Link", "C0:25:E9": "TP-Link", "00:11:32": "Synology", "3C:84:6A": "TP-Link", "9C:8E:CD": "Amcrest"}


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    finally:
        s.close()


def _ping(ip):
    flag = ["-n", "1", "-w", "400"] if os.name == "nt" else ["-c", "1", "-W", "1"]
    try:
        return subprocess.run(["ping", *flag, ip], capture_output=True, timeout=3,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except Exception:
        return False


def _ports(ip):
    found = []
    for port in PROBE_PORTS:
        if port == 5353:
            continue
        try:
            with socket.create_connection((ip, port), timeout=0.25):
                found.append(port)
        except OSError:
            pass
    return found


def _arp_table():
    out = {}
    try:
        txt = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=5,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:
        return out
    for line in txt.splitlines():
        m = re.search(r"(\d+\.\d+\.\d+\.\d+)\)?\s+(?:at\s+)?([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})", line)
        if m:
            out[m.group(1)] = m.group(2).replace("-", ":").upper()
    return out


def _hostname(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        return ""


def _guess(vendor, ports, host):
    h = (host or "").lower()
    if vendor == "Amazon" or 4070 in ports or 55443 in ports or "echo" in h or "alexa" in h:
        return "alexa"
    if 62078 in ports or vendor == "Apple" and "iphone" in h:
        return "movil"
    if 8009 in ports or 8008 in ports:
        return "tv"
    if 9100 in ports or 631 in ports:
        return "impresora"
    if 445 in ports or 3389 in ports:
        return "pc"
    if vendor in ("Samsung", "Xiaomi") or "android" in h or "phone" in h:
        return "movil"
    if vendor.startswith("Espressif") or vendor in ("Philips Hue", "TP-Link"):
        return "iot"
    return "desconocido"


def discover_agents(timeout=1.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.3)
    agents = {}
    try:
        s.sendto(json.dumps({"krai": "discover"}).encode(), ("255.255.255.255", PORT))
        end = threading.Event()
        threading.Timer(timeout, end.set).start()
        while not end.is_set():
            try:
                data, addr = s.recvfrom(4096)
                msg = json.loads(data)
                if msg.get("krai") == "agent":
                    agents[addr[0]] = msg
            except (socket.timeout, ValueError):
                continue
    finally:
        s.close()
    return agents


def scan_network(_):
    me = local_ip()
    net = ipaddress.ip_network(f"{me}/24", strict=False)
    hosts = [str(h) for h in net.hosts()]
    with cf.ThreadPoolExecutor(64) as ex:
        alive = {ip for ip, ok in zip(hosts, ex.map(_ping, hosts)) if ok}
    arp = _arp_table()
    alive |= {ip for ip in arp if ipaddress.ip_address(ip) in net}
    agents = discover_agents()
    alive |= set(agents)
    ips = sorted(alive, key=lambda x: ipaddress.ip_address(x))
    with cf.ThreadPoolExecutor(32) as ex:
        ports = dict(zip(ips, ex.map(_ports, ips)))
        names = dict(zip(ips, ex.map(_hostname, ips)))
    out = []
    for ip in ips:
        mac = arp.get(ip, "")
        vendor = VENDORS.get(mac[:8], "") if mac else ""
        ag = agents.get(ip)
        out.append({"ip": ip, "mac": mac, "hostname": names.get(ip) or (ag or {}).get("hostname", ""), "vendor": vendor,
                    "ports": [{"port": p, "service": PROBE_PORTS[p]} for p in ports.get(ip, [])],
                    "kind": "pc" if ag else _guess(vendor, ports.get(ip, []), names.get(ip)),
                    "is_self": ip == me, "krai": ag})
    return {"network": str(net), "self_ip": me, "devices": out}


def invite_pairing(p):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(3)
    try:
        s.sendto(json.dumps({"krai": "invite", "server": p["server"], "code": p["code"], "from": p.get("from", "")}).encode(), (p["ip"], PORT))
        data, _ = s.recvfrom(4096)
        return json.loads(data)
    except socket.timeout:
        return {"status": "no_response"}
    finally:
        s.close()


class Responder(threading.Thread):
    """Responde a búsquedas de otros agentes y recibe invitaciones de vinculación (solo si este PC no está vinculado)."""

    def __init__(self, name, paired):
        super().__init__(daemon=True)
        self.name_, self.paired = name, paired
        self.invite = None
        self.on_invite = None

    def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("", PORT))
        except OSError as e:
            print(f"Aviso: búsqueda en red desactivada ({e})")
            return
        while True:
            try:
                data, addr = s.recvfrom(4096)
                msg = json.loads(data)
            except (OSError, ValueError):
                continue
            if msg.get("krai") == "discover":
                s.sendto(json.dumps({"krai": "agent", "hostname": socket.gethostname(), "name": self.name_,
                                     "paired": self.paired}).encode(), addr)
            elif msg.get("krai") == "invite":
                if self.paired:
                    s.sendto(json.dumps({"status": "already_paired"}).encode(), addr)
                    continue
                self.invite = msg
                s.sendto(json.dumps({"status": "shown"}).encode(), addr)
                if self.on_invite:
                    self.on_invite(msg)
