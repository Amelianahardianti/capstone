"""
Alat bantu Skenario 6 (khusus jaringan UGM, saat CV + kamera berjalan).

1) Bukti transport (tidak perlu Administrator):
     python uji_bab5\\kamera_uji.py transport --label S6_ugm
   Mendaftar koneksi TCP dan endpoint UDP milik proses testvid_fixed.py.
   RTSPS dengan rtsp_transport=tcp -> harus ada TCP "Established" ke kamera dan tidak ada UDP.

2) Putus HANYA lalu lintas kamera selama N detik, lalu sambung lagi otomatis
   (PowerShell "Run as Administrator"):
     python uji_bab5\\kamera_uji.py putus --detik 30 --label S6_ugm
   Cara kerja: rute /32 sementara ke IP kamera diarahkan ke adapter VirtualBox Host-Only
   (jalan buntu). Wi-Fi, hotspot, dan ESP32 TIDAK disentuh. Rute dihapus otomatis.
   Cek tanpa mengubah apa pun:  python uji_bab5\\kamera_uji.py putus --coba

3) Darurat (jika jendela putus tertutup paksa sebelum rute dihapus):
     python uji_bab5\\kamera_uji.py sambung        (Administrator)
   Rute ini juga hilang sendiri setelah laptop restart (ActiveStore).

IP kamera dibaca dari comvis/test_finetune/rtsp_url.txt dan TIDAK pernah ditampilkan.
"""
import argparse
import ctypes
import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import urlsplit

DIR_SINI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DIR_SINI)
RTSP_FILE = os.path.join(REPO, "comvis", "test_finetune", "rtsp_url.txt")


def jam():
    return datetime.now().isoformat(timespec="milliseconds")


def ps(skrip):
    """Jalankan PowerShell, kembalikan stdout (str). Gagal -> RuntimeError berisi stderr."""
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", skrip],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or r.stdout.strip())
    return r.stdout.strip()


def kamera():
    """(ip, port) kamera dari rtsp_url.txt."""
    with open(RTSP_FILE) as f:
        u = urlsplit(f.read().strip())
    return socket.gethostbyname(u.hostname), u.port


def admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def file_hasil(label, jenis):
    folder = os.path.join(DIR_SINI, "hasil")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{datetime.now():%Y%m%d_%H%M%S}_{label}_{jenis}.txt")


def daftar(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


# ------------------------------------------------------------------ transport
def cmd_transport(args):
    ip_kam, port_kam = kamera()
    data = ps(r"""
$ids = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
       Where-Object { $_.CommandLine -match 'testvid_fixed' } | Select-Object -ExpandProperty ProcessId
$hasil = @()
foreach ($id in $ids) {
  $tcp = @(Get-NetTCPConnection -OwningProcess $id -ErrorAction SilentlyContinue |
           Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, @{n='State';e={$_.State.ToString()}})
  $udp = @(Get-NetUDPEndpoint -OwningProcess $id -ErrorAction SilentlyContinue | Select-Object LocalAddress, LocalPort)
  $hasil += [pscustomobject]@{ pid = $id; tcp = $tcp; udp = $udp }
}
ConvertTo-Json -InputObject @($hasil) -Depth 4
""")
    proses = daftar(json.loads(data) if data else [])
    out = [f"Waktu  : {jam()}", "Tujuan : bukti transport RTSPS kamera -> laptop (proses testvid_fixed.py)"]
    if not proses:
        out.append("HASIL  : proses testvid_fixed.py TIDAK ditemukan. Jalankan CV dulu (jalankan_cv.py).")
    for p in proses:
        tcp, udp = daftar(p.get("tcp")), daftar(p.get("udp"))
        ke_kamera = [c for c in tcp if c["RemoteAddress"] == ip_kam]
        est = [c for c in ke_kamera if c["State"] == "Established"]
        out.append(f"\nProses CV (PID {p['pid']}):")
        out.append(f"  Koneksi TCP ke kamera : {len(ke_kamera)} (Established: {len(est)}), "
                   f"port kamera {sorted({c['RemotePort'] for c in ke_kamera}) or '-'} (port di URL: {port_kam})")
        out.append(f"  Endpoint UDP proses   : {len(udp)}")
        for u in udp:
            out.append(f"    UDP lokal port {u['LocalPort']}")
        out.append("  Semua koneksi TCP proses (alamat laptop & kamera disamarkan):")
        for c in tcp:
            remote = "<KAMERA>" if c["RemoteAddress"] == ip_kam else c["RemoteAddress"]
            lokal = c["LocalAddress"] if c["LocalAddress"] in ("127.0.0.1", "192.168.137.1", "0.0.0.0", "::") \
                else "<IP laptop>"
            out.append(f"    {lokal}:{c['LocalPort']} -> {remote}:{c['RemotePort']}  {c['State']}")
        out.append("  Bacaan: TCP Established ke kamera + 0 endpoint UDP = media tidak lewat UDP.")
    teks = "\n".join(out)
    path = file_hasil(args.label, "transport")
    with open(path, "w", encoding="utf-8") as f:
        f.write(teks + "\n")
    print(teks)
    print(f"\nDisimpan: {path}")


# ------------------------------------------------------------------ putus / sambung
def adapter_buntu(nama=None):
    """(ifIndex, alias, nexthop) adapter jalan buntu, default VirtualBox Host-Only."""
    filt = f"$_.Name -eq '{nama}'" if nama else "$_.InterfaceDescription -match 'Host-Only'"
    data = ps(rf"""
$a = Get-NetAdapter | Where-Object {{ {filt} -and $_.Status -eq 'Up' }} | Select-Object -First 1
if (-not $a) {{ exit 0 }}
$ip = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1
ConvertTo-Json @{{ idx = $a.ifIndex; alias = $a.Name; ip = $ip.IPAddress; prefix = $ip.PrefixLength }}
""")
    if not data:
        return None
    d = json.loads(data)
    if not d.get("ip"):
        return None
    net = ipaddress.ip_network(f"{d['ip']}/{d['prefix']}", strict=False)
    nexthop = net.broadcast_address - 1
    if str(nexthop) == d["ip"]:
        nexthop = net.broadcast_address - 2
    return d["idx"], d["alias"], str(nexthop)


def jalur_kamera(ip):
    return ps(f"(Find-NetRoute -RemoteIPAddress '{ip}' | Select-Object -First 1).InterfaceAlias")


def hapus_rute(ip):
    ps(f"Get-NetRoute -DestinationPrefix '{ip}/32' -ErrorAction SilentlyContinue | "
       f"Remove-NetRoute -Confirm:$false -ErrorAction SilentlyContinue")


def cmd_putus(args):
    ip_kam, _ = kamera()
    ad = adapter_buntu(args.adapter)
    if not ad:
        print("Adapter jalan buntu tidak ditemukan (VirtualBox Host-Only, status Up).")
        print("Pakai --adapter <nama adapter lain yang tidak terhubung ke apa pun>, atau lewati uji putus kamera.")
        sys.exit(1)
    idx, alias, nexthop = ad
    print(f"Rencana: rute kamera/32 -> adapter '{alias}' (next hop {nexthop}, tidak ada perangkat) "
          f"selama {args.detik} s. Jalur kamera sekarang lewat: {jalur_kamera(ip_kam)}")
    if args.coba:
        print("--coba: tidak ada yang diubah.")
        return
    if not admin():
        print("Perlu PowerShell 'Run as Administrator'.")
        sys.exit(1)

    path = file_hasil(args.label, "kamera_putus")
    with open(path, "w", encoding="utf-8") as f:
        def catat(teks):
            baris = f"{jam()}\t{teks}"
            f.write(baris + "\n")
            f.flush()
            print(baris)
        try:
            ps(f"New-NetRoute -DestinationPrefix '{ip_kam}/32' -InterfaceIndex {idx} -NextHop '{nexthop}' "
               f"-PolicyStore ActiveStore -RouteMetric 1 -ErrorAction Stop | Out-Null")
            catat(f"KAMERA DIPUTUS (rute ke adapter '{alias}'). Jalur kamera sekarang: {jalur_kamera(ip_kam)}")
            akhir = time.time() + args.detik
            while time.time() < akhir:
                time.sleep(min(5, max(0.1, akhir - time.time())))
                print(f"   ... sisa {max(0, akhir - time.time()):.0f} s")
        except KeyboardInterrupt:
            catat("Dihentikan Ctrl+C sebelum waktunya")
        finally:
            hapus_rute(ip_kam)
            catat(f"KAMERA DISAMBUNG LAGI (rute dihapus). Jalur kamera sekarang: {jalur_kamera(ip_kam)}")
    print(f"Disimpan: {path}")


def cmd_sambung(args):
    ip_kam, _ = kamera()
    if not admin():
        print("Perlu PowerShell 'Run as Administrator'.")
        sys.exit(1)
    hapus_rute(ip_kam)
    print(f"Rute sementara kamera dihapus. Jalur kamera sekarang: {jalur_kamera(ip_kam)}")


def main():
    ap = argparse.ArgumentParser(description="Alat bantu Skenario 6 (transport TCP & putus kamera)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("transport")
    a.add_argument("--label", default="S6")
    b = sub.add_parser("putus")
    b.add_argument("--detik", type=int, default=30)
    b.add_argument("--label", default="S6")
    b.add_argument("--adapter", help="nama adapter jalan buntu (default: VirtualBox Host-Only)")
    b.add_argument("--coba", action="store_true", help="hanya tampilkan rencana, tidak mengubah apa pun")
    sub.add_parser("sambung")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if not os.path.exists(RTSP_FILE):
        print(f"rtsp_url.txt tidak ditemukan: {RTSP_FILE}")
        sys.exit(1)
    {"transport": cmd_transport, "putus": cmd_putus, "sambung": cmd_sambung}[args.cmd](args)


if __name__ == "__main__":
    main()
