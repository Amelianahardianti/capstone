import os
import re
import sys
import shutil
import json
import time
import threading
from collections import deque

import paho.mqtt.client as mqtt

# ===============================================================
# Monitor NODE A & NODE B di terminal (lewat MQTT, tanpa kabel USB).
# Node A dan B tampil berdampingan:
#   - koneksi, fase siklus (IDLE / PREPARING / MERAH + sisa countdown / HIJAU), PJU
#   - PIEZO, ULTRASONIK, LDR: nilai sekarang vs threshold, terdeteksi / tidak
#   - hasil kalibrasi saat boot (retained, tetap tampil walau monitor dibuka belakangan)
#   - riwayat kejadian: deteksi sensor, push button, pergantian fase
# Siklus penyeberangan mulai kalau push button ditekan, atau piezo DAN ultrasonik terdeteksi bersamaan.
# LDR: ambang gelap/terang diatur potensiometer modul. Kalau pin AO modul disambung (PIN_LDR_AO di
# main.cpp), nilai AO tampil dan ambangnya diperkirakan dari nilai AO saat DO berubah.
#
# Pemakaian: python monitor_sensor.py      → node A & B
#            python monitor_sensor.py A    → hanya node A
# Syarat: hotspot laptop menyala & ESP sudah tersambung. Ctrl+C untuk berhenti.
# Tampilan menyesuaikan ukuran terminal (tabel sensor selalu di atas, riwayat mengisi sisa baris).
# ===============================================================

MQTT_BROKER  = "127.0.0.1"  # broker Mosquitto di laptop ini
MQTT_PORT    = 1883
NODE         = sys.argv[1].upper() if len(sys.argv) > 1 else None  # None = semua node
REFRESH_S    = 0.3          # tampilan digambar ulang tiap 0,3 s
DATA_BASI_S  = 3.0          # tidak ada data selama ini → node dianggap tidak mengirim
JUMLAH_RIWAYAT = 14
PIEZO_AMBANG_WAJAR = 1500   # threshold di atas ini = kalibrasi saat boot terganggu
LEBAR_ITEM, LEBAR_NODE = 13, 36   # LEBAR_NODE = maksimum, mengecil kalau terminal sempit

# Kategori log ESP yang ikut masuk riwayat (SENSOR, COUNTDOWN, dll. terlalu sering)
LOG_PENTING = ("TRIGGER", "LOLOS", "TAHAN", "BAHAYA", "PERINGATAN", "FASE", "BOOT", "WIFI")

os.system("")  # aktifkan warna ANSI di terminal Windows
HIJAU, MERAH, KUNING, ABU, TEBAL, RESET = "\033[92m", "\033[91m", "\033[93m", "\033[90m", "\033[1m", "\033[0m"

lock    = threading.Lock()
node    = {}                           # id node → data terbaru + penghitung
riwayat = deque(maxlen=JUMLAH_RIWAYAT)  # kejadian terbaru di depan
mulai   = time.time()


def warna(teks, lebar, kode=""):
    """Teks dipotong/dipadatkan ke lebar kolom DULU, baru diberi warna (kode ANSI tidak ikut terhitung)."""
    teks = teks[:lebar]
    return f"{kode}{teks:<{lebar}}{RESET}" if kode else f"{teks:<{lebar}}"


def data_node(nid):
    return node.setdefault(nid, {"live": None, "waktu": 0, "status": None, "online": None, "kalib": None,
                                 "piezo_n": 0, "ultra_n": 0, "dua_n": 0, "sebelum": {}, "ldr_ambang": None})


def catat(nid, teks):
    riwayat.appendleft(f"{time.strftime('%H:%M:%S')}  NODE {nid}  {teks}")


# ---------------- MQTT ----------------
def on_connect(client, userdata, *args):
    for jenis in ("sensor_live", "kalibrasi", "status", "online", "log"):
        client.subscribe(f"penyeberangan/node/{NODE or '+'}/{jenis}")


def on_message(client, userdata, msg):
    _, _, nid, jenis = msg.topic.split("/", 3)
    teks = msg.payload.decode("utf-8", "replace")
    with lock:
        n = data_node(nid)
        if jenis == "online":
            n["online"] = teks
        elif jenis == "kalibrasi":
            n["kalib"] = teks
        elif jenis == "log" and not msg.retain:
            proses_log(nid, teks)
        elif jenis in ("status", "sensor_live"):
            try:
                d = json.loads(teks)
            except ValueError:
                return
            if jenis == "status":
                n["status"] = d
            else:
                proses_sensor(nid, n, d)


def proses_log(nid, teks):
    """Baris log ESP "[A 00:01:41] TRIGGER   | Push button ditekan" → riwayat (hanya kategori penting)."""
    if "|" not in teks:
        return
    kepala, isi = teks.split("|", 1)
    tag, isi = kepala.split("]")[-1].strip(), " ".join(isi.split())
    if tag not in LOG_PENTING:
        return
    if tag == "FASE" and isi.startswith("siklus"):            # baris lanjutan PREPARING
        return
    if tag == "BOOT" and "ESP32 START" not in isi:
        return
    if tag == "WIFI" and not ("Terhubung" in isi or "Terputus" in isi):
        return
    catat(nid, f"{tag:<10} {isi}"[:90])


def proses_sensor(nid, n, d):
    sebelum = n["sebelum"]
    piezo_on, ultra_on = bool(d.get("piezo_aktif")), bool(d.get("ultra_aktif"))

    # Deteksi baru = status berubah dari tidak aktif → aktif
    if piezo_on and not sebelum.get("piezo"):
        n["piezo_n"] += 1
        catat(nid, f"PIEZO      terdeteksi: nilai {d['piezo']} (threshold > {d['piezo_ambang']:.0f})")
    if ultra_on and not sebelum.get("ultra"):
        n["ultra_n"] += 1
        catat(nid, f"ULTRASONIK terdeteksi: jarak {d['jarak']:.1f} cm (threshold < {d['jarak_batas']:.1f} cm)")
    if piezo_on and ultra_on and not (sebelum.get("piezo") and sebelum.get("ultra")):
        n["dua_n"] += 1
        catat(nid, "PIEZO + ULTRASONIK bersamaan -> memicu siklus (kalau IDLE)")

    # LDR berubah gelap <-> terang. Dengan AO: ambang ≈ tengah nilai AO sebelum & sesudah DO berubah
    # (node tanpa LDR tidak dicatat: nilainya hanya salinan LDR node lain)
    gelap = d.get("ldr_gelap") if d.get("ldr_ada", 1) else None
    ao = d.get("ldr_ao", -1)
    if gelap is not None and sebelum.get("ldr") is not None and gelap != sebelum["ldr"]:
        if ao >= 0 and sebelum.get("ldr_ao", -1) >= 0:
            n["ldr_ambang"] = (ao + sebelum["ldr_ao"]) / 2
        catat(nid, f"LDR        berubah ke {'GELAP' if gelap else 'TERANG'}" + (f" (AO {ao})" if ao >= 0 else ""))

    n.update(live=d, waktu=time.time(),
             sebelum={"piezo": piezo_on, "ultra": ultra_on, "ldr": gelap, "ldr_ao": ao})


# ---------------- Isi sel tabel: (teks, warna) ----------------
def sel_koneksi(n, now):
    umur = now - n["waktu"]
    if n["live"] is None:
        return ("OFFLINE (ESP mati/WiFi putus)", MERAH) if n["online"] == "offline" else ("menunggu data...", KUNING)
    if umur > DATA_BASI_S:
        return f"TIDAK ADA DATA {umur:.0f} s", MERAH
    return f"ONLINE (data {umur:.1f} s lalu)", HIJAU


def segar(n, now):
    return n["live"] is not None and now - n["waktu"] <= DATA_BASI_S


def sel_fase(n, now):
    st = n["status"]
    if not st:
        return "-", ABU
    fase = st.get("fase", "?")
    if not segar(n, now):  # status retained dari sebelum ESP mati, bukan kondisi sekarang
        return f"(terakhir: {'MERAH' if fase == 'TIMER' else fase})", ABU
    pju = f", PJU {'ON' if st.get('pju') else 'OFF'}"
    if fase == "TIMER":
        return f"MERAH  sisa {st.get('sisa', '?')} s{pju}", MERAH
    if fase == "PREPARING":
        return "PREPARING (buzzer panjang)", KUNING
    if fase == "HIJAU":
        return f"HIJAU  (menyeberang){pju}", HIJAU
    return "IDLE   (kuning kedip, layar 00)", ""


def sel_sensor(n):
    """Sel sensor: piezo, ultrasonik, LDR, ambang LDR. Nilai, threshold & status dalam satu baris."""
    d = n["live"]
    if d is None:
        return [("menunggu data...", ABU)] * 4

    status = lambda aktif: "TERDETEKSI" if aktif else "tidak"
    warna_status = lambda aktif: MERAH if aktif else HIJAU
    hasil = [(f"{d['piezo']:>4} / >{d['piezo_ambang']:<5.0f} {status(d.get('piezo_aktif'))}",
              warna_status(d.get("piezo_aktif")))]

    # echo_isr 0 = pin ECHO tidak menerima pulsa sama sekali → masalah kabel / daya SRF05
    if d.get("echo_isr", 1) == 0:
        hasil.append(("TIDAK MEMBALAS - cek kabel/5V", KUNING))
    else:
        jarak = ">400 cm" if d["jarak"] >= 400 else f"{d['jarak']:.0f} cm"
        hasil.append((f"{jarak:>7} / <{d['jarak_batas']:.0f} cm  {status(d.get('ultra_aktif'))}",
                      warna_status(d.get("ultra_aktif"))))

    if "ldr_gelap" not in d:
        hasil += [("firmware lama, upload ulang", KUNING), ("-", ABU)]
    elif not d.get("ldr_ada", 1):
        # Node tanpa LDR: PJU ikut kondisi LDR yang dikirim node lain
        g = d["ldr_gelap"]
        hasil += [("tanpa LDR, data node lain belum ada", KUNING) if g < 0 else
                  (f"ikut node lain: {'GELAP -> PJU ON' if g else 'TERANG -> PJU OFF'}", KUNING if g else HIJAU),
                  ("- (tanpa LDR)", ABU)]
    else:
        ao, do = d.get("ldr_ao", -1), "HIGH" if d.get("ldr_do") else "LOW"
        nilai = f"AO {ao}" if ao >= 0 else f"DO {do}"
        hasil.append((f"GELAP  ({nilai}) -> PJU ON", KUNING) if d["ldr_gelap"]
                     else (f"TERANG ({nilai}) -> PJU OFF", HIJAU))
        if ao < 0:
            hasil.append(("potensiometer di modul", ""))
        elif n["ldr_ambang"] is not None:
            hasil.append((f"~{n['ldr_ambang']:.0f} (AO saat DO berubah)", ""))
        else:
            hasil.append(("menunggu DO berubah...", ABU))
    return hasil


def sel_kalibrasi(n):
    """Teks kalibrasi "PIEZO: ... | ULTRA: ... | LDR: ..." → 3 sel ringkas."""
    k = n["kalib"]
    if not k:
        return [("-", ABU)] * 3
    m1 = re.search(r"diam (\S+), noise (\S+), lonjakan maks (\S+) -> ambang (\S+)", k)
    m2 = re.search(r"latar (\S+) cm -> terdeteksi jika < (\S+) cm", k)
    m3 = re.search(r"LDR: ([^|]+?)(?: saat boot)?\s*$", k)  # "GELAP" / "tidak ada (ikut node lain)"
    piezo = (f"diam {m1[1]}, noise {m1[2]} -> >{m1[4]}", "") if m1 else (k, "")
    if m2:
        ultra = (f"latar {m2[1]} cm -> <{m2[2]} cm", KUNING if float(m2[2]) < 10 else "")
    else:
        ultra = ("-", ABU)
    ldr = (m3[1], "") if m3 else ("-", ABU)
    return [piezo, ultra, ldr]


def peringatan(nid, n, now):
    d, out = n["live"], []
    if d and now - n["waktu"] <= DATA_BASI_S:
        if d["piezo_ambang"] > PIEZO_AMBANG_WAJAR:
            out.append(f"NODE {nid}: threshold piezo terlalu tinggi = kalibrasi terganggu. "
                       f"Tekan EN tanpa menyentuh papan/kabel piezo.")
        if d["jarak_batas"] < 10:
            out.append(f"NODE {nid}: ada benda dekat ultrasonik saat kalibrasi -> ultrasonik tidak akan "
                       f"mendeteksi. Kosongkan depan sensor, tekan EN.")
        if d.get("echo_isr", 1) == 0:
            out.append(f"NODE {nid}: ultrasonik tidak membalas (echo 0) -> cek kabel ECHO/TRIG & daya 5V SRF05.")
    return out


# ---------------- Tampilan ----------------
def gambar():
    now = time.time()
    with lock:
        daftar = sorted(node.items()) if NODE else sorted({**{"A": None, "B": None}, **node}.items())
        daftar = [(nid, n or data_node(nid)) for nid, n in daftar]
        hist = list(riwayat)

    # Ukuran terminal dibaca tiap gambar: tabel menyesuaikan lebar, riwayat mengisi sisa tinggi.
    # Tampilan tidak boleh lebih tinggi/lebar dari terminal, kalau tidak layar menggulung dan tabel
    # sensor di atas hilang dari pandangan.
    kolom, tinggi = shutil.get_terminal_size((100, 30))
    lebar = max(20, min(LEBAR_NODE, (kolom - 1 - LEBAR_ITEM - 4) // len(daftar) - 3))
    potong = lambda teks: teks[:kolom - 1]

    garis = "+" + "-" * (LEBAR_ITEM + 2) + ("+" + "-" * (lebar + 2)) * len(daftar) + "+"

    def baris(item, sel):
        isi = " | ".join(warna(t, lebar, c) for t, c in sel)
        return f"| {item:<{LEBAR_ITEM}} | {isi} |"

    sensor = [sel_sensor(n) for _, n in daftar]
    kalib = [sel_kalibrasi(n) for _, n in daftar]

    out = [f"{TEBAL}MONITOR NODE A & B{RESET}  jam {time.strftime('%H:%M:%S')}  |  Ctrl+C berhenti",
           garis,
           baris("", [(f"NODE {nid}", TEBAL) for nid, _ in daftar]),
           garis,
           baris("Koneksi", [sel_koneksi(n, now) for _, n in daftar]),
           baris("Fase", [sel_fase(n, now) for _, n in daftar]),
           baris("Piezo", [s[0] for s in sensor]),
           baris("Ultrasonik", [s[1] for s in sensor]),
           baris("LDR", [s[2] for s in sensor]),
           baris("Piezo+Ultra", [(("YA -> siklus dimulai", MERAH) if n["live"] and n["live"].get("piezo_aktif")
                                  and n["live"].get("ultra_aktif") else ("tidak", "")) for _, n in daftar]),
           garis,
           baris("Kalib piezo", [k[0] for k in kalib]),
           baris("Kalib ultra", [k[1] for k in kalib]),
           baris("LDR saat boot", [k[2] for k in kalib]),
           baris("Ambang LDR", [s[3] for s in sensor]),
           baris("Deteksi", [(f"piezo {n['piezo_n']}x, ultra {n['ultra_n']}x, dua {n['dua_n']}x", "")
                             for _, n in daftar]),
           garis]

    out.extend(f"{KUNING}{potong('! ' + p)}{RESET}" for nid, n in daftar for p in peringatan(nid, n, now))

    # Riwayat hanya sebanyak baris yang masih muat
    muat = tinggi - len(out) - 2
    if muat > 0:
        out.append(f"{TEBAL}RIWAYAT KEJADIAN (terbaru di atas){RESET}")
        out.extend(f"{potong('  ' + h)}" for h in hist[:muat]) if hist else \
            out.append(f"  {ABU}belum ada kejadian{RESET}")

    # Kembali ke pojok kiri atas & timpa layar lama (tanpa kedip), sisa baris lama dihapus
    sys.stdout.write("\033[H" + "\n".join(b + "\033[K" for b in out) + "\033[J")
    sys.stdout.flush()


def main():
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt >= 2.0
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    else:
        client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
    except OSError as e:
        print(f"[ERROR] Tidak bisa ke broker {MQTT_BROKER}:{MQTT_PORT} ({e}). Service Mosquitto jalan?")
        sys.exit(1)
    client.loop_start()

    sys.stdout.write("\033[2J")  # bersihkan layar sekali di awal
    try:
        while True:
            gambar()
            time.sleep(REFRESH_S)
    except KeyboardInterrupt:
        print("\nBerhenti.")
    finally:
        client.loop_stop()


if __name__ == "__main__":
    main()
