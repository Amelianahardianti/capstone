"""
SERIAL MONITOR LEWAT MQTT - pengganti Serial Monitor saat ESP32 tidak bisa dicolok ke laptop.

Firmware mengirim SETIAP baris log (yang juga tampil di Serial) ke topik
penyeberangan/node/<id>/log. Skrip ini menampilkannya seperti Serial Monitor
dengan "Show Timestamp":

  13:45:01.123 -> [A 00:01:23.456] FASE      | MERAH     : countdown 15 s, PJU ON   (+6003 ms)
  ^ jam laptop     ^ jam ESP (sejak menyala, ms)                                    ^ selisih dari FASE sebelumnya

Selisih antar FASE dihitung dari jam ESP (bukan jam laptop), jadi tetap akurat
walau pesan MQTT sempat tertunda.

Contoh (dari folder repo):
  python cek_sistem\\serial_mqtt.py                    # semua node
  python cek_sistem\\serial_mqtt.py --node A           # hanya Node A
  python cek_sistem\\serial_mqtt.py --tanpa-sensor     # sembunyikan baris SENSOR tiap 0,5 s
  python cek_sistem\\serial_mqtt.py --tag FASE,TAHAN   # hanya tag tertentu
Semua baris juga disimpan ke cek_sistem/log_serial/serial_<waktu>.txt (tanpa warna).
"""
import argparse
import os
import re
import sys
import time
from datetime import datetime

import paho.mqtt.client as mqtt

if os.name == "nt":
    os.system("")  # aktifkan warna ANSI di cmd / PowerShell

RE_LOG = re.compile(r"^\[(\S+) (\d+):(\d\d):(\d\d)(?:\.(\d{3}))?\]\s+(\S+)\s*\|\s?(.*)$")
RESET = "\x1b[0m"
WARNA_TAG = {
    "FASE": "\x1b[96m", "COUNTDOWN": "\x1b[36m", "SIKLUS": "\x1b[1;97m", "TRIGGER": "\x1b[92m",
    "LOLOS": "\x1b[1;92m", "FILTER": "\x1b[93m", "TAHAN": "\x1b[1;91m", "CV": "\x1b[95m",
    "LDR": "\x1b[94m", "SYNC": "\x1b[35m", "SENSOR": "\x1b[90m", "PERINGATAN": "\x1b[91m",
    "DIAG": "\x1b[91m", "BOOT": "\x1b[1;97m",
}
WARNA_NODE = {"A": "\x1b[1;33m", "B": "\x1b[1;34m"}
DIR_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "log_serial")


def main():
    p = argparse.ArgumentParser(description="Serial Monitor ESP32 lewat MQTT")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--node", help="hanya node ini, mis. A atau B (default: semua)")
    p.add_argument("--tanpa-sensor", action="store_true", help="sembunyikan baris SENSOR (tiap 0,5 s)")
    p.add_argument("--tag", help="hanya tag ini, dipisah koma, mis. FASE,TAHAN,COUNTDOWN")
    p.add_argument("--tanpa-simpan", action="store_true", help="jangan simpan ke file")
    a = p.parse_args()
    tag_saja = {t.strip().upper() for t in a.tag.split(",")} if a.tag else None

    os.makedirs(DIR_LOG, exist_ok=True)
    nama_file = os.path.join(DIR_LOG, f"serial_{a.node or 'AB'}_{datetime.now():%Y%m%d_%H%M%S}.txt")
    berkas = None if a.tanpa_simpan else open(nama_file, "a", encoding="utf-8")
    fase_terakhir = {}  # node -> ms ESP saat FASE terakhir

    def on_connect(klien, userdata, flags, rc, properties=None):
        topik = f"penyeberangan/node/{a.node or '+'}/log"
        klien.subscribe(topik)
        print(f"\x1b[90m--- Terhubung ke broker {a.host}:{a.port}, mendengarkan {topik} ---{RESET}")

    def on_disconnect(klien, userdata, flags, rc, properties=None):
        print(f"\x1b[91m--- Terputus dari broker ({rc}), menyambung ulang... ---{RESET}")

    def on_message(klien, userdata, msg):
        baris = msg.payload.decode("utf-8", errors="replace").rstrip()
        m = RE_LOG.match(baris)
        tag = m.group(6) if m else ""
        if a.tanpa_sensor and tag == "SENSOR":
            return
        if tag_saja and tag not in tag_saja:
            return

        jam_laptop = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        tambahan = ""
        if m and tag == "FASE" and m.group(7).strip() and not m.group(7).startswith(" "):
            nid = m.group(1)
            ms = ((int(m.group(2)) * 60 + int(m.group(3))) * 60 + int(m.group(4))) * 1000 + int(m.group(5) or 0)
            if nid in fase_terakhir:
                tambahan = f"   (+{ms - fase_terakhir[nid]} ms dari fase sebelumnya)"
            fase_terakhir[nid] = ms

        if berkas:
            berkas.write(f"{jam_laptop} -> {baris}{tambahan}\n")
            berkas.flush()

        if m:
            nid = m.group(1)
            awal = baris[: baris.index("]") + 1]
            sisa = baris[len(awal):]
            wn, wt = WARNA_NODE.get(nid, ""), WARNA_TAG.get(tag, "")
            teks = f"{wn}{awal}{RESET}{wt}{sisa}{RESET}\x1b[1;97m{tambahan}{RESET}"
        else:
            teks = baris
        print(f"\x1b[90m{jam_laptop} ->{RESET} {teks}")

    klien = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"serial-mqtt-{os.getpid()}")
    klien.on_connect, klien.on_disconnect, klien.on_message = on_connect, on_disconnect, on_message
    klien.reconnect_delay_set(1, 5)
    judul = f"SERIAL MONITOR (MQTT) - NODE {a.node or 'A + B'}"
    if os.name == "nt":
        os.system(f"title {judul}")
    print(f"\x1b[1;96m=== {judul} ===   Ctrl+C untuk keluar{RESET}")
    if berkas:
        print(f"\x1b[90mDisimpan ke: {nama_file}{RESET}")
    try:
        klien.connect(a.host, a.port, keepalive=10)
        klien.loop_forever(retry_first_connection=True)
    except KeyboardInterrupt:
        pass
    except OSError as e:
        print(f"\x1b[91mGagal menghubungi broker {a.host}:{a.port}: {e}{RESET}")
        sys.exit(1)
    finally:
        if berkas:
            berkas.close()


if __name__ == "__main__":
    main()
