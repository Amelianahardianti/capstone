import os
import csv
import time
import threading
import uuid
from collections import Counter

import paho.mqtt.client as mqtt

# ===============================================================
# PEREKAM DATA — bahan analisis pola lalu lintas (untuk keputusan adaptif nanti)
# Dipakai testvid_fixed.py (REKAM_DATA = True). Hanya mencatat, tidak mengubah keputusan sistem.
# File CSV per hari di data_rekaman/ (utf-8-sig agar rapi di Excel, di-flush tiap baris, jadi tetap
# utuh walau program / laptop mati mendadak):
#   <tanggal>_kendaraan.csv : satu baris per kendaraan saat track-nya selesai (kelas, kecepatan, posisi)
#   <tanggal>_menit.csv     : ringkasan CV per menit (kepadatan, kendaraan baru, ngebut, status, timer, FPS)
#   <tanggal>_kejadian.csv  : kejadian ESP dari MQTT (TRIGGER, SYNC, FASE, TAHAN, BAHAYA, BOOT)
# Rekaman dari file video (bukan kamera live) diberi awalan "video_" agar tidak tercampur data asli.
# Menit tanpa frame (kamera putus / program mati) tidak punya baris: celah waktu = tidak ada data.
# ===============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIR_DATA = os.path.join(BASE_DIR, "data_rekaman")
TAG_KEJADIAN = ("TRIGGER", "SYNC", "FASE", "TAHAN", "BAHAYA", "BOOT")
HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")

KOLOM = {
    "kendaraan": ["mulai", "selesai", "durasi_s", "id", "kelas", "kecepatan_maks_kmh", "kecepatan_rata_kmh",
                  "jumlah_sampel", "posisi_y_awal_m", "posisi_y_akhir_m", "ngebut", "batas_kmh"],
    "menit": ["menit", "hari", "frame", "fps_rata", "kendaraan_baru", "kepadatan_rata", "kepadatan_maks",
              "kendaraan_ngebut", "persen_frame_ngebut", "batas_kmh", "kategori_terbanyak", "timer_terbanyak"],
    "kejadian": ["waktu", "node", "tag", "isi"],
}


def jam(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


class PerekamData:
    def __init__(self, live, broker="127.0.0.1", port=1883, folder_data=None, area_id=None):
        self.awalan = "" if live else "video_"
        self.folder_data = folder_data or DIR_DATA
        self.area_id = area_id
        self.id_sesi = uuid.uuid4().hex
        self.kolom = {key: list(value) for key, value in KOLOM.items()}
        if self.area_id:
            self.kolom["menit"] += ["area_id", "id_sesi", "cakupan_s", "sumber"]
        self.lock = threading.Lock()  # file ditulis dari loop CV dan dari thread MQTT
        self.file = {}                # jenis → (tanggal, file, csv.writer)
        self._reset_menit(None)

        os.makedirs(self.folder_data, exist_ok=True)
        if not os.path.exists(os.path.join(self.folder_data, ".gitignore")):
            with open(os.path.join(self.folder_data, ".gitignore"), "w") as f:
                f.write("*\n")  # data rekaman tidak ikut ter-commit

        if hasattr(mqtt, "CallbackAPIVersion"):  # paho-mqtt >= 2.0
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        else:
            self.client = mqtt.Client()
        self.client.on_connect = lambda client, *args: client.subscribe("penyeberangan/node/+/log")
        self.client.on_message = self._on_message
        self.client.connect_async(broker, port, 60)
        self.client.loop_start()
        print(f"[REKAM] Data disimpan ke {self.folder_data}" + (" (awalan video_)" if self.awalan else ""))

    # ---------------- Penulisan CSV ----------------
    def _tulis(self, jenis, t, baris):
        """Tambah satu baris ke file <tanggal>_<jenis>.csv; ganti file otomatis saat tanggal berganti."""
        tanggal = time.strftime("%Y-%m-%d", time.localtime(t))
        with self.lock:
            lama = self.file.get(jenis)
            if lama is None or lama[0] != tanggal:
                if lama:
                    lama[1].close()
                path = os.path.join(self.folder_data, f"{self.awalan}{tanggal}_{jenis}.csv")
                baru = not os.path.exists(path)
                f = open(path, "a", newline="", encoding="utf-8-sig")
                w = csv.writer(f)
                if baru:
                    w.writerow(self.kolom[jenis])
                self.file[jenis] = lama = (tanggal, f, w)
            lama[2].writerow(baris)
            lama[1].flush()

    # ---------------- Per kendaraan ----------------
    def kendaraan_selesai(self, tid, td, batas):
        """td = data track dari testvid_fixed.py (mulai, terlihat, kelas, maks, total_kec, jumlah_kec, y_awal, y_akhir)."""
        n = td["jumlah_kec"]
        self._tulis("kendaraan", td["mulai"], [
            jam(td["mulai"]), jam(td["terlihat"]), round(td["terlihat"] - td["mulai"], 1), tid, td["kelas"],
            td["maks"] if td["maks"] is not None else "", round(td["total_kec"] / n, 1) if n else "", n,
            round(td["y_awal"], 1), round(td["y_akhir"], 1), int(td["maks"] is not None and td["maks"] > batas),
            batas])

    # ---------------- Ringkasan per menit ----------------
    def _reset_menit(self, menit):
        self.menit = menit
        self.akum = {"frame": 0, "fps": 0, "baru": 0, "padat_total": 0, "padat_maks": 0, "id_ngebut": set(),
                     "frame_ngebut": 0, "batas": None, "kategori": Counter(), "timer": Counter(),
                     "t_awal": None, "t_akhir": None}

    def _cek_menit(self, now):
        menit = time.strftime("%Y-%m-%d %H:%M", time.localtime(now))
        if menit != self.menit:
            self._tulis_menit()
            self._reset_menit(menit)

    def _tulis_menit(self):
        a = self.akum
        if self.menit is None or a["frame"] == 0:
            return
        t = time.mktime(time.strptime(self.menit, "%Y-%m-%d %H:%M"))
        row = [
            self.menit, HARI[time.localtime(t).tm_wday], a["frame"], round(a["fps"] / a["frame"], 1), a["baru"],
            round(a["padat_total"] / a["frame"], 6 if self.area_id else 2), a["padat_maks"], len(a["id_ngebut"]),
            round(100 * a["frame_ngebut"] / a["frame"], 1), a["batas"],
            a["kategori"].most_common(1)[0][0], a["timer"].most_common(1)[0][0]]
        if self.area_id:
            row += [self.area_id, self.id_sesi, round(a["t_akhir"] - a["t_awal"], 3),
                    "rekaman live" if not self.awalan else "pemutaran video"]
        self._tulis("menit", t, row)

    def kendaraan_baru(self, now):
        """Dipanggil sekali per track baru (jumlah kendaraan yang masuk jalur per menit)."""
        self._cek_menit(now)
        self.akum["baru"] += 1

    def frame(self, now, kepadatan, id_ngebut, status, kategori, timer, batas, fps):
        self._cek_menit(now)
        a = self.akum
        if a["t_awal"] is None:
            a["t_awal"] = now
        a["t_akhir"] = now
        a["frame"] += 1
        a["fps"] += fps
        a["padat_total"] += kepadatan
        a["padat_maks"] = max(a["padat_maks"], kepadatan)
        a["id_ngebut"] |= id_ngebut
        a["frame_ngebut"] += status == "NGEBUT"
        a["batas"] = batas
        a["kategori"][kategori] += 1
        a["timer"][timer] += 1

    # ---------------- Kejadian ESP (thread MQTT) ----------------
    def _on_message(self, client, userdata, msg):
        """Baris log ESP "[A 00:01:41] TRIGGER   | Push button ditekan" → kejadian.csv (tag penting saja)."""
        teks = msg.payload.decode("utf-8", "replace")
        if msg.retain or "|" not in teks:
            return
        kepala, isi = teks.split("|", 1)
        tag = kepala.split("]")[-1].strip()
        if tag in TAG_KEJADIAN:
            now = time.time()
            self._tulis("kejadian", now, [jam(now), msg.topic.split("/")[2], tag, " ".join(isi.split())])

    def tutup(self):
        self._tulis_menit()  # menit terakhir yang belum lengkap tetap disimpan
        self.client.loop_stop()
        self.client.disconnect()
        with self.lock:
            for _, f, _ in self.file.values():
                f.close()
            self.file.clear()
