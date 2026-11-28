"""
Bagian bersama untuk cek_sensor.py dan cek_komunikasi.py:
koneksi MQTT, warna terminal, tabel, dan loop gambar ulang layar.
"""
import argparse
import os
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime

import paho.mqtt.client as mqtt

# Aktifkan kode warna ANSI di terminal Windows (cmd / PowerShell)
if os.name == "nt":
    os.system("")

HIJAU, MERAH, KUNING, BIRU, ABU, TEBAL, RESET = (
    "\x1b[92m", "\x1b[91m", "\x1b[93m", "\x1b[96m", "\x1b[90m", "\x1b[1m", "\x1b[0m")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")

NODE_WAJIB = ("A", "B")


def ok(t):    return f"{HIJAU}{t}{RESET}"
def gagal(t): return f"{MERAH}{t}{RESET}"
def awas(t):  return f"{KUNING}{t}{RESET}"
def info(t):  return f"{BIRU}{t}{RESET}"
def redup(t): return f"{ABU}{t}{RESET}"
def tebal(t): return f"{TEBAL}{t}{RESET}"


def panjang(t):
    return len(_ANSI.sub("", t))


def pad(t, lebar):
    """Rata kiri sesuai panjang yang terlihat (kode warna tidak dihitung); dipotong jika kepanjangan."""
    if panjang(t) > lebar:
        polos = _ANSI.sub("", t)
        return polos[: lebar - 1] + "~"
    return t + " " * (lebar - panjang(t))


def jam(t=None):
    return datetime.fromtimestamp(t or time.time()).strftime("%H:%M:%S")


def umur(t):
    """'0.4 s lalu' / '3 mnt lalu' dari timestamp, atau '-' jika belum pernah."""
    if not t:
        return "-"
    d = time.time() - t
    if d < 60:
        return f"{d:.1f} s lalu"
    if d < 3600:
        return f"{d / 60:.0f} mnt lalu"
    return f"{d / 3600:.1f} jam lalu"


def urut_node(kumpulan):
    """A dan B selalu tampil (walau belum ada data), node lain menyusul."""
    lain = sorted(n for n in kumpulan if n not in NODE_WAJIB)
    return list(NODE_WAJIB) + lain


def tabel(judul_kolom, baris, lebar_label=20, lebar_kolom=40):
    """baris = [(label, [isi_node_A, isi_node_B, ...]), ...]; label None = garis pemisah."""
    keluar = [tebal(pad(judul_kolom[0], lebar_label)) +
              "".join(tebal(pad(j, lebar_kolom)) for j in judul_kolom[1:])]
    keluar.append(redup("-" * (lebar_label + lebar_kolom * (len(judul_kolom) - 1))))
    for label, isi in baris:
        if label is None:
            keluar.append("")
            continue
        keluar.append(pad(label, lebar_label) + "".join(pad(s, lebar_kolom) for s in isi))
    return keluar


class Monitor:
    """Koneksi MQTT + loop gambar ulang. Subclass mengisi topik(), pesan() dan layar()."""

    JUDUL = "MONITOR"
    INTERVAL_GAMBAR = 0.5

    def __init__(self):
        p = argparse.ArgumentParser(description=self.JUDUL)
        p.add_argument("--host", default="127.0.0.1",
                       help="alamat broker MQTT (default 127.0.0.1 = Mosquitto di laptop ini)")
        p.add_argument("--port", type=int, default=1883)
        self.tambah_argumen(p)
        self.args = p.parse_args()

        self.kunci = threading.Lock()
        self.terhubung = False
        self.waktu_hubung = None
        self.putus_hitung = 0
        self.kejadian = deque(maxlen=12)
        self.mulai = time.time()

        self.klien = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                 client_id=f"cek-{self.__class__.__name__.lower()}-{os.getpid()}")
        self.klien.on_connect = self._on_connect
        self.klien.on_disconnect = self._on_disconnect
        self.klien.on_message = self._on_message
        self.klien.reconnect_delay_set(1, 5)

    # ---- untuk di-override ----
    def tambah_argumen(self, parser): pass
    def topik(self): return []
    def pesan(self, topik, isi, retain): pass
    def layar(self): return []
    def tiap_detik(self): pass

    # ---- MQTT ----
    def _on_connect(self, klien, userdata, flags, rc, properties=None):
        if rc == 0:
            with self.kunci:
                self.terhubung = True
                self.waktu_hubung = time.time()
                self.catat_kejadian("LAPTOP", ok(f"Terhubung ke broker {self.args.host}:{self.args.port}"))
            for t in self.topik():
                klien.subscribe(t, qos=0)
        else:
            with self.kunci:
                self.catat_kejadian("LAPTOP", gagal(f"Broker menolak koneksi: {rc}"))

    def _on_disconnect(self, klien, userdata, flags, rc, properties=None):
        with self.kunci:
            if self.terhubung:
                self.putus_hitung += 1
                self.catat_kejadian("LAPTOP", gagal(f"Terputus dari broker ({rc})"))
            self.terhubung = False

    def _on_message(self, klien, userdata, msg):
        try:
            isi = msg.payload.decode("utf-8", errors="replace")
        except Exception:
            return
        with self.kunci:
            try:
                self.pesan(msg.topic, isi, msg.retain)
            except Exception as e:  # satu pesan rusak tidak boleh menghentikan monitor
                self.catat_kejadian("MONITOR", awas(f"Pesan {msg.topic} tidak terbaca: {e}"))

    def catat_kejadian(self, sumber, teks):
        self.kejadian.append(f"{redup(jam())} {pad(sumber, 7)} {teks}")

    def baris_broker(self):
        alamat = f"{self.args.host}:{self.args.port}"
        if self.terhubung:
            s = ok(f"TERHUBUNG ke broker {alamat}") + redup(f"  (sejak {jam(self.waktu_hubung)})")
        else:
            s = gagal(f"TIDAK TERHUBUNG ke broker {alamat}") + \
                awas("  -> cek Mosquitto jalan / IP benar")
        if self.putus_hitung:
            s += awas(f"  putus {self.putus_hitung}x")
        return s

    # ---- loop utama ----
    def jalankan(self):
        try:
            self.klien.connect_async(self.args.host, self.args.port, keepalive=10)
        except Exception as e:
            print(gagal(f"Gagal menghubungi broker {self.args.host}:{self.args.port}: {e}"))
            sys.exit(1)
        self.klien.loop_start()
        sys.stdout.write("\x1b[2J\x1b[?25l")  # bersihkan layar, sembunyikan kursor
        terakhir_detik = 0
        try:
            while True:
                if time.time() - terakhir_detik >= 1:
                    terakhir_detik = time.time()
                    with self.kunci:
                        self.tiap_detik()
                with self.kunci:
                    isi = self.layar()
                kepala = [tebal(info(f"=== {self.JUDUL} ===")) +
                          redup(f"   {jam()}   (Ctrl+C untuk keluar)"), self.baris_broker(), ""]
                teks = "\n".join(baris + "\x1b[K" for baris in kepala + isi)
                sys.stdout.write("\x1b[H" + teks + "\n\x1b[J")
                sys.stdout.flush()
                time.sleep(self.INTERVAL_GAMBAR)
        except KeyboardInterrupt:
            pass
        finally:
            sys.stdout.write("\x1b[?25h" + RESET + "\n")
            self.klien.loop_stop()
            self.klien.disconnect()
