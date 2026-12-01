import os
import re
import json
import time
import threading
from collections import deque
from functools import lru_cache

import cv2
import numpy as np
import paho.mqtt.client as mqtt
from PIL import Image, ImageDraw, ImageFont

# ===============================================================
# TAMPILAN LAYAR BESAR (HDMI) — Smart Safe Walking Path
# Satu jendela Full HD (1920x1080, ikut diskalakan ke ukuran layar):
#   - kiri  : video kamera + hasil computer vision (kotak kendaraan, kecepatan, NGEBUT)
#             dan ringkasan CV di bawahnya (kepadatan, kecepatan, jatah menyeberang)
#   - kanan : NODE A & NODE B — lampu sensor PIEZO, ULTRASONIK, TOMBOL (+ LDR di node A) yang
#             MENYALA saat sensor mendeteksi sesuatu. Fase lampu tidak ditampilkan: sudah terlihat di hardware.
# Data sensor dibaca dari MQTT (topik yang sama dengan monitor_sensor.py), jadi tidak perlu kabel USB.
#
# Dipakai otomatis oleh testvid_fixed.py. Bisa juga dijalankan sendiri tanpa kamera/YOLO:
#   python layar_besar.py      → hanya panel sensor (untuk cek ESP sebelum kamera siap)
#
# Ke layar besar: geser jendela ke layar HDMI lalu tekan F (layar penuh, F lagi untuk keluar),
# atau pilih "Duplicate" / "Second screen only" di Windows (Win+P). Q atau tombol X = keluar.
#
# Halaman ADMIN (tombol A, klik mouse): ubah batas kecepatan NGEBUT & rentang durasi menyeberang
# (minimum–maksimum) saat program jalan, model tidak berhenti. Untuk demo ke pengunjung (mis. batas diturunkan agar kendaraan
# CCTV Teknik yang pelan tetap terhitung NGEBUT). Nilai kembali ke awal saat program dijalankan ulang.
# ===============================================================

NAMA_JENDELA = "Smart Safe Walking Path"
LEBAR, TINGGI = 1920, 1080        # ukuran kanvas, OpenCV menskalakannya ke ukuran jendela/layar
LAYAR_PENUH_SAAT_MULAI = False    # True = langsung layar penuh saat dibuka

MQTT_BROKER = "127.0.0.1"         # broker Mosquitto di laptop ini (sama dengan monitor_sensor.py)
MQTT_PORT   = 1883
NODE_TAMPIL = ("A", "B")
NODE_DENGAN_LDR = ("A",)          # LDR hanya terpasang di node A (platformio.ini: ADA_LDR=1)

DATA_BASI_S      = 3.0   # tidak ada sensor_live selama ini → node dianggap tidak mengirim
KAMERA_BASI_S    = 2.0   # tidak ada frame selama ini → kamera dianggap terputus
LAMPU_TAHAN_S    = 1.0   # lampu sensor tetap menyala sesaat setelah deteksi agar sempat terlihat
TOMBOL_TAHAN_S   = 3.0   # lampu TOMBOL menyala selama ini setelah push button ditekan
INTERVAL_PANEL_S = 0.2   # panel teks (~45 ms) digambar ulang tiap 0,2 s di thread sendiri, bukan tiap frame

# Tata letak (piksel kanvas)
M = 24
KOTAK_VIDEO = (M, 148, 1280, 720)        # x, y, lebar, tinggi area video
X_KANAN     = M + 1280 + M               # kolom kartu node
LEBAR_KANAN = LEBAR - X_KANAN - M

# Halaman ADMIN: (kunci, judul, keterangan, satuan, langkah, minimum, maksimum)
PENGATURAN_ADMIN = [
    ("batas_kecepatan", "Batas kecepatan", "kendaraan di atas batas ini dianggap NGEBUT", "km/h", 5, 5, 120),
    ("timer_min", "Durasi menyeberang minimum", "saat jalan paling sepi menurut data", "detik", 1, 5, 98),
    ("timer_max", "Durasi menyeberang maksimum", "saat jalan paling ramai menurut data", "detik", 1, 6, 99),
]
ADMIN_KIRI  = (M, 104, 920, TINGGI - 104 - M)                       # kartu pengaturan: x, y, lebar, tinggi
ADMIN_KANAN = (2 * M + 920, 104, LEBAR - 3 * M - 920, TINGGI - 104 - M)  # kartu pratinjau
KOTAK_VIDEO_ADMIN = (ADMIN_KANAN[0] + 16, 168, ADMIN_KANAN[2] - 32, (ADMIN_KANAN[2] - 32) * 9 // 16)
ADMIN_Y_BARIS, ADMIN_TINGGI_BARIS = 214, 200
ADMIN_X_KURANG = ADMIN_KIRI[0] + ADMIN_KIRI[2] - 32 - 84 - 160 - 84  # tombol −, kotak nilai 160, tombol +
ADMIN_X_TAMBAH = ADMIN_X_KURANG + 84 + 160
TOMBOL_RESET   = (M + 32, 952, M + 332, 1024)
TOMBOL_KEMBALI = (M + 356, 952, M + 920 - 32, 1024)

# Warna RGB (PIL). Untuk OpenCV dibalik ke BGR. Tema terang: latar putih kebiruan, kartu putih.
LATAR  = (236, 241, 247)
KARTU  = (255, 255, 255)
GARIS  = (218, 225, 234)
TEKS   = (24, 33, 47)
REDUP  = (98, 110, 128)
MATI   = (184, 193, 206)
MERAH  = (229, 57, 70)
KUNING = (245, 158, 11)
HIJAU  = (16, 170, 96)
BIRU   = (14, 165, 233)   # warna "terdeteksi" (sengaja bukan merah/kuning/hijau lampu lalu lintas)
LAMPU_PADAM = (241, 244, 248)  # isi lampu sensor yang tidak menyala
LATAR_VIDEO = (225, 231, 239)  # area video saat kamera belum tersambung / sisi kosong video


def status_kecepatan(info):
    """Tampilkan status AMAN/NGEBUT yang sama dengan keluaran CV ke mikrokontroler."""
    return "NGEBUT" if info["status"] == "NGEBUT" else "AMAN"


def keterangan_durasi(info):
    """Dasar jatah menyeberang: lebih ramai dari berapa persen data rekaman, dan dari kondisi live atau
    pola jam (cadangan sesaat setelah program nyala / kamera tersambung ulang)."""
    k = info.get("keputusan")
    if not k or k["p"] is None:
        return "belum ada rekaman → durasi minimum"
    return f"lebih ramai dari {k['p'] * 100:.0f}% rekaman  •  {k['dasar']}"


def pudar(warna, kadar):
    """Campur warna dengan putih (kadar 0 = warna asli, 1 = putih), untuk pendar lampu."""
    return tuple(int(c + (255 - c) * kadar) for c in warna)


def gelapkan(warna, kadar=0.25):
    """Versi lebih gelap, agar teks kecil berwarna tetap terbaca di atas putih."""
    return tuple(int(c * (1 - kadar)) for c in warna)


DIR_FONT = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


@lru_cache(maxsize=None)
def font(ukuran, tebal=False):
    """Segoe UI (Windows), cadangan Arial / DejaVu, terakhir font bawaan PIL."""
    nama = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if tebal else \
           ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
    for n in nama:
        for path in (os.path.join(DIR_FONT, n), n):
            try:
                return ImageFont.truetype(path, ukuran)
            except OSError:
                pass
    return ImageFont.load_default(ukuran)


def _node_baru():
    return {"live": None, "t_live": 0.0, "online": None,
            "t_deteksi": {"piezo": 0.0, "ultra": 0.0, "tombol": 0.0},
            "kejadian": deque(maxlen=2)}


class LayarBesar:
    def __init__(self, pakai_kamera=True, pengaturan=None, broker=MQTT_BROKER, port=MQTT_PORT):
        """pengaturan: nilai awal halaman ADMIN {"batas_kecepatan", "timer_min", "timer_max"}.
        testvid_fixed.py membaca layar.pengaturan tiap frame. None = halaman ADMIN tidak tersedia."""
        self.pakai_kamera = pakai_kamera
        self.pengaturan      = dict(pengaturan) if pengaturan else None
        self.pengaturan_awal = dict(pengaturan) if pengaturan else None
        self.halaman = "utama"  # "utama" / "admin", diganti dengan tombol A
        self.lock    = threading.Lock()
        self.node    = {nid: _node_baru() for nid in NODE_TAMPIL}
        self.info    = None    # ringkasan CV terbaru dari testvid_fixed.py
        self.t_frame = 0.0     # kapan frame kamera terakhir diterima
        self.layar_penuh   = LAYAR_PENUH_SAAT_MULAI
        self.jendela_dibuat = False

        if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt >= 2.0
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        else:
            self.client = mqtt.Client()
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.connect_async(broker, port, 60)  # tidak memblokir walau broker belum nyala
        self.client.loop_start()

        self.panel = self._gambar_panel(time.time())
        self.jalan = True
        self.thread = threading.Thread(target=self._loop_panel, daemon=True)
        self.thread.start()

    # ---------------- MQTT ----------------
    def _on_connect(self, client, userdata, *args):
        for jenis in ("sensor_live", "online", "log"):
            client.subscribe(f"penyeberangan/node/+/{jenis}")

    def _on_message(self, client, userdata, msg):
        bagian = msg.topic.split("/")
        if len(bagian) != 4:
            return
        nid, jenis = bagian[2], bagian[3]
        teks = msg.payload.decode("utf-8", "replace")
        now = time.time()
        with self.lock:
            n = self.node.setdefault(nid, _node_baru())
            if jenis == "online":
                n["online"] = teks
            elif jenis == "log":
                if not msg.retain:
                    self._proses_log(n, teks)
            elif jenis == "sensor_live":
                try:
                    d = json.loads(teks)
                except ValueError:
                    return
                n["live"], n["t_live"] = d, now
                if d.get("piezo_aktif"):
                    n["t_deteksi"]["piezo"] = now
                if d.get("ultra_aktif"):
                    n["t_deteksi"]["ultra"] = now

    def _proses_log(self, n, teks):
        """Baris log ESP "[A 00:01:41] TRIGGER   | Push button ditekan" → lampu TOMBOL & riwayat kejadian."""
        if "|" not in teks:
            return
        kepala, isi = teks.split("|", 1)
        tag, isi = kepala.split("]")[-1].strip(), " ".join(isi.split())
        jam = time.strftime("%H:%M:%S")
        if tag == "TRIGGER":
            if isi.startswith("Push button"):
                n["t_deteksi"]["tombol"] = time.time()
                n["kejadian"].appendleft(f"{jam}   Tombol ditekan → siklus mulai")
            else:
                n["kejadian"].appendleft(f"{jam}   Pejalan kaki terdeteksi → siklus mulai")
        elif tag == "SYNC" and isi.startswith("Ikut siklus"):
            asal = re.search(r"dari node (\S+)", isi)
            n["kejadian"].appendleft(f"{jam}   Ikut siklus dari node {asal[1] if asal else '?'}")
        elif tag == "TAHAN":
            n["kejadian"].appendleft(f"{jam}   " + ("Kendaraan ngebut → lampu ditahan"
                                                     if isi.startswith("Kendaraan") else "Penahanan dilepas"))
        elif tag == "BOOT" and "ESP32 START" in isi:
            n["kejadian"].appendleft(f"{jam}   ESP menyala ulang (kalibrasi)")

    # ---------------- Panel (thread sendiri) ----------------
    def _loop_panel(self):
        while self.jalan:
            t0 = time.time()
            self.panel = self._gambar_panel(t0)  # ganti referensi = atomik, loop CV tinggal menyalin
            time.sleep(max(0.0, INTERVAL_PANEL_S - (time.time() - t0)))

    def _salin_node(self):
        with self.lock:
            return {nid: dict(n, t_deteksi=dict(n["t_deteksi"]), kejadian=list(n["kejadian"]))
                    for nid, n in self.node.items() if nid in NODE_TAMPIL}

    def _gambar_panel(self, now):
        """(halaman, kanvas BGR) — halaman ikut disimpan agar video ditempel di kotak yang sesuai."""
        halaman = self.halaman
        img = Image.new("RGB", (LEBAR, TINGGI), LATAR)
        g = ImageDraw.Draw(img)
        if halaman == "admin":
            self._gambar_kepala(g, now, "ADMIN")
            self._gambar_admin(g, self.info)
        else:
            self._gambar_kepala(g, now, "SMART SAFE WALKING PATH")
            self._gambar_kartu_video(g)
            self._gambar_ringkasan_cv(g, self.info)
            nodes = self._salin_node()
            tinggi_kartu = (TINGGI - 104 - M - M) // 2
            for i, nid in enumerate(NODE_TAMPIL):
                self._gambar_node(g, X_KANAN, 104 + i * (tinggi_kartu + M), LEBAR_KANAN, tinggi_kartu,
                                  nid, nodes[nid], now)
        return halaman, np.ascontiguousarray(np.asarray(img)[:, :, ::-1])  # RGB → BGR untuk OpenCV

    def _chip(self, g, x_kanan, y, teks, warna):
        """Label kecil berbulatan dengan titik warna, rata kanan di x_kanan. Mengembalikan x kirinya."""
        f = font(22, True)
        lebar = int(g.textlength(teks, font=f)) + 56
        x = x_kanan - lebar
        g.rounded_rectangle((x, y, x_kanan, y + 40), radius=20, fill=KARTU, outline=GARIS, width=2)
        g.ellipse((x + 16, y + 13, x + 30, y + 27), fill=warna)
        g.text((x + 40, y + 20), teks, font=f, fill=TEKS, anchor="lm")
        return x

    def _gambar_kepala(self, g, now, judul):
        g.text((M, 54), judul, font=font(44, True), fill=TEKS, anchor="lm")

        x = LEBAR - M
        g.text((x, 30), time.strftime("%H:%M:%S", time.localtime(now)), font=font(44, True),
               fill=TEKS, anchor="rt")
        x -= 190
        broker = self.client.is_connected()
        x = self._chip(g, x, 34, "BROKER" if broker else "BROKER TERPUTUS", HIJAU if broker else MERAH) - 12
        if self.pakai_kamera:
            if now - self.t_frame <= KAMERA_BASI_S:
                self._chip(g, x, 34, "KAMERA LIVE", HIJAU)
            else:
                self._chip(g, x, 34, "MENUNGGU KAMERA" if self.t_frame == 0 else "KAMERA TERPUTUS", MERAH)

    def _gambar_kartu_video(self, g):
        x, y, w, h = KOTAK_VIDEO
        g.rounded_rectangle((x - 2, y - 44, x + w + 2, y + h + 2), radius=14, fill=KARTU, outline=GARIS, width=2)
        g.text((x + 14, y - 22), "Live Kamera", font=font(22, True), fill=TEKS, anchor="lm")
        self._gambar_kosong_video(g, KOTAK_VIDEO)

    def _gambar_kosong_video(self, g, kotak):
        x, y, w, h = kotak
        g.rectangle((x, y, x + w - 1, y + h - 1), fill=LATAR_VIDEO)
        if self.pakai_kamera and time.time() - self.t_frame <= KAMERA_BASI_S:
            return  # video sedang tampil: tanpa tulisan (tidak mengintip di sisi video yang lebih sempit)
        # Tertutup video kalau frame ada; terlihat saat kamera belum/tidak tersambung
        if not self.pakai_kamera:
            pesan, sub = "Mode sensor saja", "jalankan testvid_fixed.py untuk menampilkan kamera"
        elif self.t_frame == 0:
            pesan, sub = "Menyambung ke kamera...", "pastikan laptop terhubung ke Wi-Fi kamera"
        else:
            pesan, sub = "Kamera terputus", "menyambung ulang otomatis..."
        g.text((x + w // 2, y + h // 2 - 22), pesan, font=font(40, True), fill=REDUP, anchor="mm")
        g.text((x + w // 2, y + h // 2 + 26), sub, font=font(24), fill=MATI, anchor="mm")

    def _gambar_ringkasan_cv(self, g, info):
        y = KOTAK_VIDEO[1] + KOTAK_VIDEO[3] + M
        h = TINGGI - M - y
        lebar = (KOTAK_VIDEO[2] - 2 * 16) // 3
        if info:
            v = info.get("kecepatan_maks")
            kartu = [
                ("KEPADATAN JALAN", info["kategori"], TEKS, keterangan_durasi(info)),
                ("KECEPATAN", status_kecepatan(info), TEKS,
                 f"tertinggi {v if v is not None else '-'} km/h  •  batas {info['batas_kecepatan']} km/h"),
                ("JATAH MENYEBERANG", f"{info['timer']} detik", TEKS,
                 "dikirim ke lampu penyeberangan" if info["mqtt_cv"] else "MQTT CV belum tersambung!"),
            ]
        else:
            kartu = [(judul, "-", MATI, "data computer vision belum ada") for judul in
                     ("KEPADATAN JALAN", "KECEPATAN", "JATAH MENYEBERANG")]
        for i, (judul, nilai, warna, sub) in enumerate(kartu):
            x = M + i * (lebar + 16)
            g.rounded_rectangle((x, y, x + lebar, y + h), radius=14, fill=KARTU, outline=GARIS, width=2)
            g.text((x + 20, y + 18), judul, font=font(22, True), fill=REDUP, anchor="lt")
            g.text((x + 20, y + 52), nilai, font=font(56, True), fill=warna, anchor="lt")
            g.text((x + 20, y + h - 22), sub, font=font(18), fill=REDUP if info else MATI, anchor="lb")

    def _gambar_node(self, g, x0, y0, w, h, nid, n, now):
        segar = n["live"] is not None and now - n["t_live"] <= DATA_BASI_S
        g.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=14, fill=KARTU, outline=GARIS, width=2)
        g.text((x0 + 24, y0 + 22), f"NODE {nid}", font=font(32, True), fill=TEKS, anchor="lt")

        if segar:
            koneksi, warna_koneksi = "TERHUBUNG", HIJAU
        elif n["online"] == "offline":
            koneksi, warna_koneksi = "OFFLINE", MERAH
        elif n["live"] is None:
            koneksi, warna_koneksi = "MENUNGGU DATA", KUNING
        else:
            koneksi, warna_koneksi = "TIDAK ADA DATA", MERAH
        self._chip(g, x0 + w - 20, y0 + 20, koneksi, warna_koneksi)
        g.line((x0 + 24, y0 + 84, x0 + w - 24, y0 + 84), fill=GARIS, width=2)

        # ---- Lampu sensor: MENYALA saat sensor mendeteksi sesuatu ----
        d = n["live"] if segar else None
        ada_ldr = nid in NODE_DENGAN_LDR
        sensor = [("PIEZO", "-", False), ("ULTRASONIK", "-", False), ("TOMBOL", "-", False)]
        if ada_ldr:
            sensor.append(("LDR", "-", False))
        if d:
            piezo = now - n["t_deteksi"]["piezo"] <= LAMPU_TAHAN_S
            ultra = now - n["t_deteksi"]["ultra"] <= LAMPU_TAHAN_S
            if d.get("echo_isr", 1) == 0:
                jarak = "tidak membalas"
            else:
                jarak = ">400 cm" if d["jarak"] >= 400 else f"{d['jarak']:.0f} cm"
            sensor[0] = ("PIEZO", "terinjak" if piezo else f"nilai {d['piezo']}", piezo)
            sensor[1] = ("ULTRASONIK", jarak, ultra)
            if ada_ldr and "ldr_gelap" in d:
                gelap = d["ldr_gelap"] == 1  # terdeteksi = gelap → PJU menyala saat menyeberang
                sensor[3] = ("LDR", "terdeteksi" if gelap else "-", gelap)
        if n["online"] != "offline":
            tombol = now - n["t_deteksi"]["tombol"] <= TOMBOL_TAHAN_S
            sensor[2] = ("TOMBOL", "ditekan" if tombol else "-", tombol)

        kolom = (w - 48) / len(sensor)
        cy = (2 * y0 + 84 + h - 94) // 2 - 34  # tengah ruang antara garis judul & garis kejadian
        for i, (nama, nilai, aktif) in enumerate(sensor):
            cx = int(x0 + 24 + kolom * (i + 0.5))
            if aktif:
                g.ellipse((cx - 62, cy - 62, cx + 62, cy + 62), fill=pudar(BIRU, 0.75))  # pendar
                g.ellipse((cx - 50, cy - 50, cx + 50, cy + 50), fill=BIRU)
            else:
                g.ellipse((cx - 50, cy - 50, cx + 50, cy + 50), fill=LAMPU_PADAM, outline=MATI, width=4)
            g.text((cx, cy + 72), nama, font=font(22, True), fill=TEKS if d or aktif else MATI, anchor="mt")
            g.text((cx, cy + 102), nilai, font=font(20, aktif),
                   fill=gelapkan(BIRU) if aktif else REDUP, anchor="mt")

        # ---- Kejadian terakhir ----
        g.line((x0 + 24, y0 + h - 94, x0 + w - 24, y0 + h - 94), fill=GARIS, width=2)
        kejadian = n["kejadian"] or ["belum ada kejadian"]
        for i, teks in enumerate(kejadian[:2]):
            g.text((x0 + 24, y0 + h - 78 + i * 34), teks, font=font(20), fill=REDUP if i else TEKS, anchor="lt")

    # ---------------- Halaman ADMIN ----------------
    def _tombol_admin(self):
        """Daftar ((x1, y1, x2, y2), aksi) tombol halaman ADMIN, dipakai untuk menggambar & klik mouse."""
        daftar = []
        for i, spes in enumerate(PENGATURAN_ADMIN):
            ry = ADMIN_Y_BARIS + i * ADMIN_TINGGI_BARIS
            daftar.append(((ADMIN_X_KURANG, ry + 20, ADMIN_X_KURANG + 84, ry + 104), ("ubah", spes, -1)))
            daftar.append(((ADMIN_X_TAMBAH, ry + 20, ADMIN_X_TAMBAH + 84, ry + 104), ("ubah", spes, +1)))
        daftar.append((TOMBOL_RESET, ("reset",)))
        daftar.append((TOMBOL_KEMBALI, ("kembali",)))
        return daftar

    def _klik(self, event, x, y, flags, param):
        """Mouse di jendela (koordinat sudah dalam piksel kanvas 1920x1080)."""
        if event != cv2.EVENT_LBUTTONDOWN or self.halaman != "admin":
            return
        for (x1, y1, x2, y2), aksi in self._tombol_admin():
            if x1 <= x <= x2 and y1 <= y <= y2:
                self._jalankan(aksi)
                break

    def _jalankan(self, aksi):
        if aksi[0] == "ubah":
            (kunci, judul, _, satuan, langkah, minimum, maksimum), arah = aksi[1], aksi[2]
            nilai = min(maksimum, max(minimum, self.pengaturan[kunci] + arah * langkah))
            # Durasi maksimum harus selalu di atas durasi minimum
            if kunci == "timer_min":
                nilai = min(nilai, self.pengaturan["timer_max"] - 1)
            elif kunci == "timer_max":
                nilai = max(nilai, self.pengaturan["timer_min"] + 1)
            if nilai != self.pengaturan[kunci]:
                self.pengaturan[kunci] = nilai
                print(f"[ADMIN] {judul} = {nilai} {satuan}")
        elif aksi[0] == "reset":
            self.pengaturan.update(self.pengaturan_awal)
            print("[ADMIN] Pengaturan dikembalikan ke nilai awal")
        elif aksi[0] == "kembali":
            self.halaman = "utama"

    def _gambar_tombol(self, g, kotak, teks, utama, ukuran=26):
        """Tombol utama = biru berteks putih, selain itu putih bergaris."""
        g.rounded_rectangle(kotak, radius=16, fill=BIRU if utama else KARTU,
                            outline=BIRU if utama else MATI, width=2)
        g.text(((kotak[0] + kotak[2]) // 2, (kotak[1] + kotak[3]) // 2), teks, font=font(ukuran, True),
               fill=KARTU if utama else TEKS, anchor="mm")

    def _gambar_admin(self, g, info):
        # ---- Kiri: pengaturan ----
        x, y, w, h = ADMIN_KIRI
        g.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=KARTU, outline=GARIS, width=2)
        g.text((x + 32, y + 30), "Pengaturan Computer Vision", font=font(30, True), fill=TEKS, anchor="lt")
        g.text((x + 32, y + 72), "Berlaku langsung, model tetap berjalan (tidak perlu restart).",
               font=font(22), fill=REDUP, anchor="lt")
        for i, (kunci, judul, ket, satuan, *_) in enumerate(PENGATURAN_ADMIN):
            ry = ADMIN_Y_BARIS + i * ADMIN_TINGGI_BARIS
            g.line((x + 32, ry, x + w - 32, ry), fill=GARIS, width=2)
            nilai, awal = self.pengaturan[kunci], self.pengaturan_awal[kunci]
            g.text((x + 32, ry + 26), judul, font=font(30, True), fill=TEKS, anchor="lt")
            g.text((x + 32, ry + 70), ket, font=font(22), fill=REDUP, anchor="lt")
            g.text((x + 32, ry + 106), f"nilai awal {awal} {satuan}", font=font(20), fill=MATI, anchor="lt")
            cx = ADMIN_X_KURANG + 84 + 80
            g.text((cx, ry + 54), str(nilai), font=font(56, True),
                   fill=gelapkan(BIRU) if nilai != awal else TEKS, anchor="mm")
            g.text((cx, ry + 104), satuan, font=font(20), fill=REDUP, anchor="mm")
        for kotak, aksi in self._tombol_admin():
            if aksi[0] == "ubah":
                self._gambar_tombol(g, kotak, "−" if aksi[2] < 0 else "+", True, 48)
        self._gambar_tombol(g, TOMBOL_RESET, "Reset ke nilai awal", False)
        self._gambar_tombol(g, TOMBOL_KEMBALI, "Kembali ke tampilan utama (A)", True)

        # ---- Kanan: pratinjau video + hasil CV saat ini ----
        x, y, w, h = ADMIN_KANAN
        g.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=KARTU, outline=GARIS, width=2)
        g.text((x + 16, y + 32), "Pratinjau Live Kamera", font=font(26, True), fill=TEKS, anchor="lm")
        self._gambar_kosong_video(g, KOTAK_VIDEO_ADMIN)
        if info:
            v = info.get("kecepatan_maks")
            baris = [("Kendaraan di jalur (rata-rata terkini)",
                      f"{info['kepadatan_live']:.1f}  →  {info['kategori']}"),
                     ("Kecepatan tertinggi", f"{v if v is not None else '-'} km/h  →  {status_kecepatan(info)}"),
                     ("Jatah menyeberang", f"{info['timer']} detik  ({info['keputusan']['dasar']})")]
        else:
            baris = [(judul, "-") for judul in
                     ("Kendaraan di jalur (rata-rata terkini)", "Kecepatan tertinggi", "Jatah menyeberang")]
        yb = KOTAK_VIDEO_ADMIN[1] + KOTAK_VIDEO_ADMIN[3] + 28
        for i, (label, nilai) in enumerate(baris):
            yy = yb + i * 62
            g.text((x + 24, yy + 22), label, font=font(24), fill=REDUP, anchor="lm")
            g.text((x + w - 24, yy + 22), nilai, font=font(30, True), fill=TEKS, anchor="rm")
            g.line((x + 24, yy + 50, x + w - 24, yy + 50), fill=GARIS, width=1)
        mqtt_cv = info and info["mqtt_cv"]
        g.text((x + 24, y + h - 64), "NGEBUT dikirim ke ESP:"
               " BERSIAP ditahan.", font=font(18), fill=REDUP, anchor="lm")
        g.text((x + 24, y + h - 32), "MQTT CV → ESP: " + ("tersambung" if mqtt_cv else "belum tersambung"),
               font=font(20, True), fill=HIJAU if mqtt_cv else MERAH, anchor="lm")

    # ---------------- Komposisi & jendela (thread utama) ----------------
    def susun(self, frame=None, info=None):
        """Kanvas BGR 1920x1080: panel terbaru + video. frame = frame kamera ASLI yang sudah dianotasi."""
        if info is not None:
            self.info = info
        halaman, panel = self.panel
        kanvas = panel.copy()
        if frame is not None:
            self.t_frame = time.time()
            self._tempel_video(kanvas, frame, KOTAK_VIDEO_ADMIN if halaman == "admin" else KOTAK_VIDEO)
        return kanvas

    def _tempel_video(self, kanvas, frame, kotak):
        x, y, w, h = kotak
        fh, fw = frame.shape[:2]
        s = min(w / fw, h / fh)
        nw, nh = int(fw * s), int(fh * s)
        kecil = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        ox, oy = x + (w - nw) // 2, y + (h - nh) // 2
        kanvas[oy:oy + nh, ox:ox + nw] = kecil

    def tampilkan(self, frame=None, info=None):
        """Gambar ke jendela dan kembalikan tombol keyboard (seperti cv2.waitKey). F = layar penuh,
        A = halaman ADMIN / kembali. Jendela ditutup dengan X → dikembalikan 'q'."""
        kanvas = self.susun(frame, info)
        if not self.jendela_dibuat:
            cv2.namedWindow(NAMA_JENDELA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
            # Ukuran awal kecil agar muat di layar laptop dengan skala Windows 125-150%
            cv2.resizeWindow(NAMA_JENDELA, 1152, 648)
            cv2.moveWindow(NAMA_JENDELA, 40, 40)
            cv2.setMouseCallback(NAMA_JENDELA, self._klik)
            self.jendela_dibuat = True
            self.atur_layar_penuh(self.layar_penuh)
        cv2.imshow(NAMA_JENDELA, kanvas)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord('f'), ord('F')):
            self.atur_layar_penuh(not self.layar_penuh)
        elif key in (ord('a'), ord('A')) and self.pengaturan is not None:
            self.halaman = "admin" if self.halaman == "utama" else "utama"
        if cv2.getWindowProperty(NAMA_JENDELA, cv2.WND_PROP_VISIBLE) < 1:
            return ord('q')
        return key

    def atur_layar_penuh(self, penuh):
        self.layar_penuh = penuh
        cv2.setWindowProperty(NAMA_JENDELA, cv2.WND_PROP_FULLSCREEN,
                              cv2.WINDOW_FULLSCREEN if penuh else cv2.WINDOW_NORMAL)

    def tutup(self):
        self.jalan = False
        self.thread.join(timeout=1)
        self.client.loop_stop()
        self.client.disconnect()
        if self.jendela_dibuat:
            cv2.destroyWindow(NAMA_JENDELA)


if __name__ == "__main__":
    # Mode sensor saja: tanpa kamera & YOLO, untuk mengecek ESP / tampilan di layar besar
    layar = LayarBesar(pakai_kamera=False)
    print(f"[LAYAR] Membaca sensor dari broker {MQTT_BROKER}:{MQTT_PORT}. F = layar penuh, Q = keluar.")
    try:
        while layar.tampilkan() != ord('q'):
            time.sleep(0.03)
    except KeyboardInterrupt:
        pass
    finally:
        layar.tutup()
