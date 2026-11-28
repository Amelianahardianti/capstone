"""
TERMINAL 1 - Cek keadaan SEMUA SENSOR (Node A & Node B + kamera CV), real-time.

Sumber data (MQTT, dikirim firmware ESP32-wroom32 tiap 0,5 s):
  penyeberangan/node/<id>/sensor_live : piezo, ultrasonik SRF05, LDR
  penyeberangan/node/<id>/log         : push button / trigger, kalibrasi, peringatan
  jalan/status                        : hasil kamera CV (kepadatan, status, timer)

Jalankan dari folder repo (broker Mosquitto di laptop harus menyala):
  python cek_sistem\\cek_sensor.py
  python cek_sistem\\cek_sensor.py --host 192.168.137.1
Monitor ini hanya MEMBACA, tidak mengubah apa pun di ESP.
"""
import json
import re
import time
from collections import deque

from monitor_umum import (Monitor, ok, gagal, awas, info, redup, tebal,
                          umur, jam, urut_node, tabel)

DATA_BASI_S = 3.0        # sensor_live dikirim tiap 0,5 s; > 3 s = node/MQTT bermasalah
JENDELA_S = 10.0         # rentang ringkasan "10 s terakhir"
CV_BASI_S = 5.0          # sama dengan CV_KEDALUWARSA_MS di firmware
TAG_SENSOR = ("TRIGGER", "KALIBRASI", "PERINGATAN", "LDR", "CV", "RELAY", "BOOT")
RE_LOG = re.compile(r"^\[(\S+) [\d:.]+\]\s+(\S+)\s*\|\s?(.*)$")


class NodeSensor:
    def __init__(self):
        self.live = None
        self.t_live = 0
        self.riwayat = deque()       # (t, piezo, jarak, echo_isr)
        self.t_tombol = 0
        self.t_pejalan = 0
        self.jml_tombol = 0
        self.jml_pejalan = 0
        self.kalibrasi = {}          # "Piezo"/"Ultra"/"LDR" -> teks
        self.peringatan = []


class CekSensor(Monitor):
    JUDUL = "CEK SENSOR  -  Smart Safe Walking Path"

    def __init__(self):
        super().__init__()
        self.node = {}
        self.cv = None
        self.t_cv = 0
        self.cv_waktu = deque()

    def topik(self):
        return ["penyeberangan/node/+/sensor_live", "penyeberangan/node/+/log", "jalan/status"]

    def n(self, nid):
        return self.node.setdefault(nid, NodeSensor())

    # ------------------------------------------------------------------ pesan masuk
    def pesan(self, topik, isi, retain):
        if topik == "jalan/status":
            self.cv = json.loads(isi)
            self.t_cv = time.time()
            self.cv_waktu.append(self.t_cv)
            return

        bagian = topik.split("/")
        nid, sub = bagian[2], bagian[3]
        nd = self.n(nid)
        sekarang = time.time()

        if sub == "sensor_live":
            d = json.loads(isi)
            nd.live, nd.t_live = d, sekarang
            nd.riwayat.append((sekarang, d.get("piezo", 0), d.get("jarak", 400.0), d.get("echo_isr", 0)))
            while nd.riwayat and sekarang - nd.riwayat[0][0] > JENDELA_S:
                nd.riwayat.popleft()
            return

        if sub == "log":
            m = RE_LOG.match(isi.strip())
            if not m:
                return
            _, tag, teks = m.groups()
            if tag == "SENSOR":
                return  # sudah ditampilkan dari sensor_live
            if tag == "TRIGGER":
                if "button" in teks.lower():
                    nd.t_tombol = sekarang
                    nd.jml_tombol += 1
                    self.catat_kejadian(f"Node {nid}", ok("PUSH BUTTON ditekan"))
                else:
                    nd.t_pejalan = sekarang
                    nd.jml_pejalan += 1
                    self.catat_kejadian(f"Node {nid}", ok("PEJALAN KAKI terdeteksi (piezo + ultrasonik)"))
                return
            if tag == "KALIBRASI":
                for kunci in ("Piezo", "Ultra", "LDR"):
                    if teks.startswith(kunci):
                        nd.kalibrasi[kunci] = teks.split(":", 1)[-1].strip()
                if teks.startswith("Mulai"):
                    nd.kalibrasi.clear()
                    nd.peringatan.clear()
            if tag == "PERINGATAN":
                nd.peringatan.append(teks)
                self.catat_kejadian(f"Node {nid}", gagal(f"PERINGATAN: {teks}"))
                return
            if tag in TAG_SENSOR:
                self.catat_kejadian(f"Node {nid}", f"{tag}: {teks}")

    # ------------------------------------------------------------------ penilaian per sensor
    def kolom_node(self, nid):
        nd = self.node.get(nid)
        if nd is None or nd.live is None:
            k = gagal("BELUM ADA DATA")
            return dict(data=k, piezo=redup("-"), piezo2=redup("-"), ultra=redup("-"),
                        ultra2=redup("-"), echo=redup("-"), ldr=redup("-"), tombol=self.teks_tombol(nd),
                        pejalan=self.teks_pejalan(nd), kalib=redup("-"))

        d = nd.live
        basi = time.time() - nd.t_live > DATA_BASI_S
        data = (gagal(f"TERHENTI ({umur(nd.t_live)})") if basi else ok(f"OK  ({umur(nd.t_live)})"))

        # --- Piezo
        piezo, ambang = d.get("piezo", 0), d.get("piezo_ambang", 0)
        if ambang > 4095:
            piezo_s = gagal(f"{piezo:4d} / ambang {ambang:.0f}  >4095! cek wiring")
        elif d.get("piezo_aktif"):
            piezo_s = ok(f"{piezo:4d} / ambang {ambang:.0f}  [INJAKAN]")
        else:
            piezo_s = f"{piezo:4d} / ambang {ambang:.0f}  " + redup("[siaga]")
        puncak = max((r[1] for r in nd.riwayat), default=0)
        piezo2 = f"puncak 10 s: {puncak}" + (ok("  (lewat ambang)") if puncak >= ambang else "")

        # --- Ultrasonik SRF05
        jarak, batas = d.get("jarak", 400.0), d.get("jarak_batas", 0.0)
        echo_us, echo_isr = d.get("echo_us", 0), d.get("echo_isr", 0)
        jarak_t = ">400" if jarak >= 400 else f"{jarak:.1f}"
        if d.get("ultra_aktif"):
            ultra = ok(f"{jarak_t} cm / batas {batas:.0f} cm  [ORANG]")
        else:
            ultra = f"{jarak_t} cm / batas {batas:.0f} cm  " + redup("[kosong]")
        jarak_min = min((r[2] for r in nd.riwayat), default=400.0)
        ultra2 = "terdekat 10 s: " + (">400 cm" if jarak_min >= 400 else f"{jarak_min:.1f} cm")
        if echo_isr == 0:
            echo = gagal("TIDAK ADA ECHO -> cek TRIG/ECHO/5V")
        elif echo_us >= 30000:
            echo = awas(f"ada pulsa ({echo_isr}), tak ada benda")
        else:
            echo = ok(f"normal ({echo_isr} pulsa/0,5 s)")
        tanpa_echo = sum(1 for r in nd.riwayat if r[3] == 0)
        if tanpa_echo and echo_isr:
            echo += awas(f" ({tanpa_echo}x hilang/10 s)")

        # --- LDR
        gelap = d.get("ldr_gelap", -1)
        kondisi = gagal("?") if gelap == -1 else (info("GELAP -> PJU ON") if gelap else ok("TERANG -> PJU OFF"))
        if d.get("ldr_ada"):
            ldr = f"{kondisi}  " + redup(f"(DO={d.get('ldr_do')})")
            if d.get("ldr_ao", -1) >= 0:
                ldr += redup(f" AO={d['ldr_ao']}")
        else:
            ldr = redup("tdk ada modul, ikut node lain: ") + kondisi

        kal = " | ".join(f"{k}: {v}" for k, v in nd.kalibrasi.items())
        if nd.peringatan:
            kalib = gagal(f"{len(nd.peringatan)} PERINGATAN (lihat kejadian)")
        else:
            kalib = redup(kal) if kal else redup("- (hanya terlihat saat ESP boot)")

        if basi:  # nilai terakhir masih ditampilkan, tapi diredupkan
            piezo_s, ultra, ldr = redup(piezo_s), redup(ultra), redup(ldr)

        return dict(data=data, piezo=piezo_s, piezo2=piezo2, ultra=ultra, ultra2=ultra2,
                    echo=echo, ldr=ldr, tombol=self.teks_tombol(nd), pejalan=self.teks_pejalan(nd),
                    kalib=kalib)

    @staticmethod
    def teks_tombol(nd):
        if nd is None or not nd.t_tombol:
            return redup("belum ditekan (tekan utk tes)")
        teks = f"{nd.jml_tombol}x, terakhir {jam(nd.t_tombol)}"
        return ok(teks) if time.time() - nd.t_tombol < 5 else teks

    @staticmethod
    def teks_pejalan(nd):
        if nd is None or not nd.t_pejalan:
            return redup("belum ada")
        teks = f"{nd.jml_pejalan}x, terakhir {jam(nd.t_pejalan)}"
        return ok(teks) if time.time() - nd.t_pejalan < 5 else teks

    # ------------------------------------------------------------------ gambar layar
    def layar(self):
        daftar = urut_node(self.node)
        kolom = [self.kolom_node(n) for n in daftar]
        ambil = lambda k: [c[k] for c in kolom]

        baris = [
            ("Data sensor_live", ambil("data")),
            (None, None),
            ("PIEZO (injakan)", ambil("piezo")),
            ("", ambil("piezo2")),
            ("ULTRASONIK SRF05", ambil("ultra")),
            ("", ambil("ultra2")),
            ("  sinyal echo", ambil("echo")),
            ("LDR (cahaya)", ambil("ldr")),
            ("PUSH BUTTON", ambil("tombol")),
            ("Trigger pejalan", ambil("pejalan")),
            (None, None),
            ("Kalibrasi boot", ambil("kalib")),
        ]
        out = tabel(["SENSOR"] + [f"NODE {n}" for n in daftar], baris, lebar_label=19, lebar_kolom=44)

        # --- Kamera CV
        out += ["", tebal("KAMERA / COMPUTER VISION  (topik jalan/status)")]
        sekarang = time.time()
        while self.cv_waktu and sekarang - self.cv_waktu[0] > JENDELA_S:
            self.cv_waktu.popleft()
        if self.cv is None:
            out.append("  " + gagal("BELUM ADA DATA") + redup("  -> jalankan program CV (layar_besar.py / testvid_fixed.py)"))
        else:
            c = self.cv
            status = c.get("status", "?")
            status_s = gagal(status) if status == "NGEBUT" else ok(status)
            kondisi = (gagal(f"TERHENTI ({umur(self.t_cv)}) -> ESP pakai timer default")
                       if sekarang - self.t_cv > CV_BASI_S else ok(f"OK ({umur(self.t_cv)})"))
            out.append(f"  Data {kondisi}   {len(self.cv_waktu) / JENDELA_S:.1f} pesan/s")
            out.append(f"  Status jalan: {status_s}   Kepadatan: {c.get('kepadatan', '?')} "
                       f"({c.get('kategori', '?')})   Timer penyeberangan: {tebal(str(c.get('timer', '?')))} s")

        # --- Kejadian
        out += ["", tebal("KEJADIAN SENSOR TERAKHIR")]
        out += ["  " + k for k in self.kejadian] or ["  " + redup("(belum ada)")]
        out += ["", redup("Catatan: data lewat MQTT, jadi node yang WiFi-nya putus tampil 'TERHENTI'. "
                          "Cek jalurnya di terminal KOMUNIKASI.")]
        return out


if __name__ == "__main__":
    CekSensor().jalankan()
