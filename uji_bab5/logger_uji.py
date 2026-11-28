"""
Logger pengujian Bab 5 (Skenario 5 & 6) - Smart Safe Walking Path.

Satu perintah mencatat SEKALIGUS, semuanya memakai jam laptop yang sama:
  serial_A.log / serial_B.log : semua baris Serial Node A & B (timestamp ms saat baris diterima)
  mqtt.log                    : semua pesan MQTT sistem (penyeberangan/#, jalan/status)
  rtt_mqtt.csv                : RTT MQTT laptop -> broker -> ESP -> broker -> laptop (ping/pong)
  espnow.csv                  : statistik RTT ESP-NOW yang dihitung ESP (topik node/<id>/latensi)
  catatan.csv                 : catatan operator (ketik lalu Enter) + kejadian otomatis logger
  info.txt                    : label, waktu, port, versi, commit git
Saat dihentikan (Ctrl+C atau --durasi habis), analisis_uji.py dijalankan otomatis
(ringkasan.txt, tabel_*.csv, kronologi.txt).

Contoh (jalankan dari folder repo):
  python uji_bab5\\logger_uji.py --label S5_rtt --port-a COM15 --port-b COM16 --reset --durasi 300
  python uji_bab5\\logger_uji.py --label S5_sinkron --port-a COM15 --port-b COM16
  python uji_bab5\\logger_uji.py --label S6_lokal --port-a COM15 --port-b COM16

Butuh: paho-mqtt dan pyserial (pip install paho-mqtt pyserial).
Port Serial yang sedang dipakai logger TIDAK bisa dipakai untuk upload firmware: hentikan logger dulu.
"""
import argparse
import csv
import json
import os
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt

try:
    import serial
except ImportError:
    serial = None

DIR_SINI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DIR_SINI)
sys.path.insert(0, DIR_SINI)

TOPIK_PING = "penyeberangan/ping"
AWALAN_PING = "L5"                 # payload "L5:<seq>", agar tidak tertukar dengan alat ukur lain
TAG_DIAM = ("SENSOR", "COUNTDOWN")  # tetap dicatat ke file, tidak ditampilkan di layar


def jam():
    return datetime.now().isoformat(timespec="milliseconds")


class FileBaris:
    """Penulis file teks thread-safe, flush tiap baris (aman jika laptop mati mendadak)."""

    def __init__(self, path):
        self.f = open(path, "a", encoding="utf-8", newline="")
        self.kunci = threading.Lock()

    def tulis(self, teks):
        with self.kunci:
            self.f.write(teks + "\n")
            self.f.flush()

    def tutup(self):
        with self.kunci:
            self.f.close()


class FileCsv(FileBaris):
    def __init__(self, path, kolom):
        baru = not os.path.exists(path)
        super().__init__(path)
        self.w = csv.writer(self.f)
        if baru:
            self.baris(kolom)

    def baris(self, nilai):
        with self.kunci:
            self.w.writerow(nilai)
            self.f.flush()


class Logger:
    def __init__(self, args):
        self.args = args
        self.berhenti = threading.Event()
        stempel = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.folder = os.path.join(args.hasil, f"{stempel}_{args.label}")
        os.makedirs(self.folder, exist_ok=True)

        self.f_mqtt = FileBaris(os.path.join(self.folder, "mqtt.log"))
        self.f_rtt = FileCsv(os.path.join(self.folder, "rtt_mqtt.csv"), ["waktu", "jalur", "seq", "rtt_ms"])
        self.f_now = FileCsv(os.path.join(self.folder, "espnow.csv"),
                             ["waktu", "node", "now_kirim", "now_balas", "now_total_us", "now_min_us",
                              "now_maks_us", "now_terakhir_us"])
        self.f_cat = FileCsv(os.path.join(self.folder, "catatan.csv"), ["waktu", "sumber", "catatan"])

        self.kunci = threading.Lock()
        self.tertunda = {}            # seq -> perf_counter saat ping dikirim
        self.seq = 0
        self.n_kirim = 0
        self.n_pong = {}              # node -> jumlah pong
        self.t_jalan_status = None    # time.time() pesan jalan/status terakhir
        self.serial_ok = {}

        cid = f"logger_uji_{os.getpid()}"
        if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt >= 2.0
            self.mqtt = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        else:
            self.mqtt = mqtt.Client(client_id=cid)
        self.mqtt.on_connect = self._on_connect
        self.mqtt.on_disconnect = self._on_disconnect
        self.mqtt.on_message = self._on_message
        self.mqtt.reconnect_delay_set(1, 5)

    # ------------------------------------------------------------ catatan
    def otomatis(self, teks):
        self.f_cat.baris([jam(), "logger", teks])
        print(f"{jam()[11:]} [LOGGER] {teks}")

    # ------------------------------------------------------------ MQTT
    def _on_connect(self, client, userdata, *args):
        client.subscribe([("penyeberangan/#", 0), ("jalan/status", 0)])
        self.otomatis(f"MQTT logger terhubung ke broker {self.args.broker}:{self.args.port}")

    def _on_disconnect(self, client, userdata, *args):
        if not self.berhenti.is_set():
            self.otomatis("MQTT logger TERPUTUS dari broker (mencoba lagi tiap 1-5 s)")

    def _on_message(self, client, userdata, msg):
        tiba = time.perf_counter()
        t = jam()
        topik = msg.topic
        isi = msg.payload.decode("utf-8", errors="replace")

        if topik == TOPIK_PING or topik.endswith("/pong"):
            bagian = isi.split(":")
            if len(bagian) != 2 or bagian[0] != AWALAN_PING:
                return
            try:
                seq = int(bagian[1])
            except ValueError:
                return
            with self.kunci:
                t0 = self.tertunda.get(seq)
            if t0 is None:
                return
            if topik == TOPIK_PING:
                jalur = "Laptop-Broker"
            else:
                node = topik.split("/")[2]
                jalur = f"Laptop-ESP_{node}"
                with self.kunci:
                    self.n_pong[node] = self.n_pong.get(node, 0) + 1
            self.f_rtt.baris([t, jalur, seq, f"{(tiba - t0) * 1000:.3f}"])
            return

        if topik.endswith("/latensi"):
            try:
                d = json.loads(isi)
                self.f_now.baris([t, topik.split("/")[2], d["now_kirim"], d["now_balas"], d["now_total_us"],
                                  d["now_min_us"], d["now_maks_us"], d["now_terakhir_us"]])
            except (ValueError, KeyError):
                pass
            return

        if topik == "jalan/status":
            self.t_jalan_status = time.time()
        self.f_mqtt.tulis(f"{t}\t{topik}\t{1 if msg.retain else 0}\t{isi}")

    def _pinger(self):
        while not self.berhenti.wait(self.args.ping):
            if not self.mqtt.is_connected():
                continue
            with self.kunci:
                self.seq += 1
                seq = self.seq
                self.tertunda[seq] = time.perf_counter()
                # buang ping lama (> 30 s tanpa balasan dianggap hilang)
                batas = time.perf_counter() - 30
                for s in [s for s, t0 in self.tertunda.items() if t0 < batas]:
                    del self.tertunda[s]
            info = self.mqtt.publish(TOPIK_PING, f"{AWALAN_PING}:{seq}", qos=0)
            if info.rc == mqtt.MQTT_ERR_SUCCESS:
                self.f_rtt.baris([jam(), "KIRIM", seq, ""])
                with self.kunci:
                    self.n_kirim += 1
            else:
                with self.kunci:
                    self.tertunda.pop(seq, None)

    # ------------------------------------------------------------ Serial
    def _serial(self, node, port, reset):
        out = FileBaris(os.path.join(self.folder, f"serial_{node}.log"))
        ser = None
        gagal_dicatat = False
        sisa = b""
        while not self.berhenti.is_set():
            if ser is None:
                try:
                    ser = serial.Serial()
                    ser.port, ser.baudrate, ser.timeout = port, 115200, 0.2
                    ser.dtr = False   # jangan memicu reset / mode download saat port dibuka
                    ser.rts = False
                    ser.open()
                    self.serial_ok[node] = True
                    gagal_dicatat = False
                    self.otomatis(f"Serial Node {node} ({port}) terbuka")
                    if reset:
                        ser.rts = True          # EN = LOW -> ESP32 reset
                        time.sleep(0.15)
                        ser.rts = False
                        reset = False
                        self.otomatis(f"Node {node} di-reset lewat USB (RTS)")
                except Exception as e:  # noqa: BLE001
                    self.serial_ok[node] = False
                    if not gagal_dicatat:
                        self.otomatis(f"Serial Node {node} ({port}) GAGAL dibuka: {e}. Dicoba lagi tiap 2 s")
                        gagal_dicatat = True
                    ser = None
                    self.berhenti.wait(2)
                    continue
            try:
                data = ser.read(ser.in_waiting or 1)
            except Exception as e:  # noqa: BLE001
                self.otomatis(f"Serial Node {node} ({port}) terputus: {e}")
                self.serial_ok[node] = False
                try:
                    ser.close()
                except Exception:  # noqa: BLE001
                    pass
                ser = None
                continue
            if not data:
                continue
            sisa += data
            while b"\n" in sisa:
                baris, sisa = sisa.split(b"\n", 1)
                t = jam()   # timestamp saat baris LENGKAP diterima laptop
                teks = baris.decode("utf-8", errors="replace").rstrip("\r")
                out.tulis(f"{t}\t{teks}")
                if not any(f"] {tag}" in teks for tag in TAG_DIAM):
                    print(f"{t[11:]} [{node}] {teks}")
        if ser is not None:
            ser.close()
        out.tutup()

    # ------------------------------------------------------------ input operator
    def _input(self):
        while not self.berhenti.is_set():
            try:
                s = input()
            except (EOFError, KeyboardInterrupt):
                return
            s = s.strip()
            if s:
                self.f_cat.baris([jam(), "operator", s])
                print(f"{jam()[11:]} [CATATAN] disimpan: {s}")

    def _status(self):
        while not self.berhenti.wait(30):
            with self.kunci:
                pong = ", ".join(f"{n} {c}" for n, c in sorted(self.n_pong.items())) or "belum ada"
                kirim = self.n_kirim
            umur = f"{time.time() - self.t_jalan_status:.1f} s lalu" if self.t_jalan_status else "belum ada"
            ser = ", ".join(f"{n} {'OK' if ok else 'GAGAL'}" for n, ok in sorted(self.serial_ok.items())) or "-"
            print(f"{jam()[11:]} [STATUS] MQTT {'OK' if self.mqtt.is_connected() else 'PUTUS'} | ping {kirim}, "
                  f"pong: {pong} | jalan/status terakhir: {umur} | Serial: {ser}")

    # ------------------------------------------------------------ info
    def _tulis_info(self, mulai, selesai):
        try:
            import catat_versi
            versi = catat_versi.ringkas()
        except Exception as e:  # noqa: BLE001
            versi = f"(gagal mencatat versi: {e})"
        with open(os.path.join(self.folder, "info.txt"), "w", encoding="utf-8") as f:
            f.write(f"Label        : {self.args.label}\n")
            f.write(f"Mulai        : {mulai}\n")
            f.write(f"Selesai      : {selesai}\n")
            f.write(f"Port Serial  : A={self.args.port_a or '-'}  B={self.args.port_b or '-'}"
                    f"  reset={'ya' if self.args.reset else 'tidak'}\n")
            f.write(f"Broker       : {self.args.broker}:{self.args.port}  ping tiap {self.args.ping} s\n")
            import paho.mqtt as paho_pkg
            f.write(f"Python       : {sys.version.split()[0]}  paho-mqtt {getattr(paho_pkg, '__version__', '?')}"
                    f"  pyserial {getattr(serial, '__version__', '-') if serial else '-'}\n")
            f.write(versi + "\n")

    # ------------------------------------------------------------ utama
    def jalankan(self):
        mulai = jam()
        print(f"Folder hasil: {self.folder}")
        threads = []
        port = {"A": self.args.port_a, "B": self.args.port_b}
        for node, p in port.items():
            if p:
                threads.append(threading.Thread(target=self._serial, args=(node, p, self.args.reset), daemon=True))
        if self.args.ping > 0:
            threads.append(threading.Thread(target=self._pinger, daemon=True))
        threads.append(threading.Thread(target=self._status, daemon=True))
        threading.Thread(target=self._input, daemon=True).start()

        self.mqtt.connect_async(self.args.broker, self.args.port, 30)
        self.mqtt.loop_start()
        for t in threads:
            t.start()

        print("-" * 78)
        print("Logger berjalan. Ketik catatan lalu Enter (mis. 'siklus 1 tombol A', 'broker dimatikan').")
        print("Berhenti: Ctrl+C" + (f" atau otomatis setelah {self.args.durasi:.0f} s" if self.args.durasi else ""))
        print("-" * 78)
        batas = time.time() + self.args.durasi if self.args.durasi else None
        try:
            while not self.berhenti.wait(0.5):
                if batas and time.time() >= batas:
                    self.otomatis(f"Durasi {self.args.durasi:.0f} s tercapai")
                    break
        except KeyboardInterrupt:
            pass
        self.otomatis("Logger dihentikan")
        self.berhenti.set()   # hentikan ping baru
        time.sleep(1.5)       # beri waktu pong terakhir tiba
        self.mqtt.loop_stop()
        self.mqtt.disconnect()
        for t in threads:
            t.join(timeout=3)
        self._tulis_info(mulai, jam())
        for f in (self.f_mqtt, self.f_rtt, self.f_now, self.f_cat):
            f.tutup()

        import analisis_uji
        print()
        print(analisis_uji.analisis(self.folder))
        print(f"\nSemua file ada di: {self.folder}")


def main():
    ap = argparse.ArgumentParser(description="Logger pengujian Bab 5 (Serial A/B + MQTT + RTT)")
    ap.add_argument("--label", required=True, help="nama sesi, mis. S5_rtt, S5_sinkron, S5_broker, S6_lokal")
    ap.add_argument("--port-a", help="port COM Node A, mis. COM15")
    ap.add_argument("--port-b", help="port COM Node B, mis. COM16")
    ap.add_argument("--reset", action="store_true", help="reset kedua ESP saat logger mulai")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--ping", type=float, default=1.0, help="jeda ping MQTT (s), 0 = tanpa ping")
    ap.add_argument("--durasi", type=float, default=0, help="berhenti otomatis setelah N detik (0 = Ctrl+C)")
    ap.add_argument("--hasil", default=os.path.join(DIR_SINI, "hasil"), help="folder induk hasil")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    if (args.port_a or args.port_b) and serial is None:
        print("pyserial belum terpasang. Jalankan: python -m pip install pyserial")
        sys.exit(1)
    if args.port_a and args.port_a == args.port_b:
        print("Port A dan B tidak boleh sama.")
        sys.exit(1)
    Logger(args).jalankan()


if __name__ == "__main__":
    main()
