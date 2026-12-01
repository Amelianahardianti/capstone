# ===============================================================
# POLA LALU LINTAS — durasi menyeberang dari KONDISI LIVE, diskalakan terhadap data rekaman lokasi.
# Menggantikan aturan tetap "0-1 kendaraan → 15 s, 2-3 → 20 s, >= 4 → 25 s".
#
# Model dibangun dari ringkasan menit dengan identitas area hitung yang sama.
# Seed offline yang dihitung ulang dan rekaman live baru berada di data_rekaman/area_<id>/.
# CSV lama tanpa identitas area dipertahankan, tetapi tidak dimasukkan ke profil aktif.
# Model dibangun ulang setiap testvid_fixed.py dijalankan. Yang dipelajari:
#   1. DISTRIBUSI kepadatan di lokasi ini: semua nilai kepadatan_rata per menit → fungsi persentil F(k).
#      "Ramai" tidak lagi ditulis tangan (2 atau 4 kendaraan), tetapi relatif terhadap data lokasi.
#   2. PROFIL JAM: kepadatan yang biasa terjadi pada (jenis hari, slot 15 menit), mis. hari kerja 15.00.
#      Per tanggal dirata-rata (berbobot jumlah frame), antar-tanggal digabung EMA (hari terbaru lebih berbobot).
#      Hanya CADANGAN saat data live belum cukup.
#
# Keputusan setiap frame:
#   k_live = max(rata-rata jendela pendek, rata-rata jendela panjang) jumlah kendaraan di jalur
#            (KepadatanLive, default 15 s dan 60 s): NAIK CEPAT saat jalan mendadak ramai,
#            TURUN PELAN saat kembali sepi (galat hitungan sesaat teredam)
#   p      = F(k_live)                  → kondisi sekarang yang menentukan: sepi = cepat, ramai = lama
#            F(k_pola) hanya dipakai kalau data live belum mencakup satu jendela pendek (program baru
#            nyala / kamera baru tersambung ulang) DAN slot jam ini pernah terekam (hanya kamera live)
#   timer  = T_MIN + p·(T_MAX − T_MIN), dibulatkan ke detik terdekat (,5 ke atas) untuk 7-segment
#            T_MIN/T_MAX = pagar keselamatan (default 15–25 s)
# Kategori SEPI/SEDANG/PADAT hanya label tampilan: p < 1/3, < 2/3, sisanya.
# Belum ada data sama sekali → timer = T_MIN (sama dengan durasi bawaan ESP saat data CV hilang).
#
# Lihat isi model:  python pola_lalu_lintas.py
# ===============================================================

import csv
import glob
import hashlib
import json
import math
import os
import time
from collections import defaultdict, deque
from datetime import datetime

import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIR_DATA = os.path.join(BASE_DIR, "data_rekaman")
FILE_MODEL = os.path.join(DIR_DATA, "pola_lalu_lintas.json")  # salinan model untuk dilihat/laporan (gitignore)
FILE_AREA_AKTIF = "profil_area_aktif.json"

SLOT_MENIT     = 15    # lebar slot profil jam
MIN_FRAME      = 100   # baris menit dengan frame lebih sedikit (kamera baru nyala/putus) diabaikan
MIN_MENIT_SLOT = 5     # slot pada suatu tanggal baru dipakai kalau terekam minimal 5 menit
ALPHA_EMA      = 0.3   # bobot tanggal terbaru saat menggabungkan profil antar-tanggal
MIN_CAKUPAN_S  = 55.0  # rentang observasi minimum untuk sampel menit pada profil area baru


def spesifikasi_area_kepadatan(batas_jauh_fraksi, toleransi_jalur, titik_kalibrasi, ukuran_frame):
    """Definisi area yang sama untuk CV, evaluasi, dan profil historis."""
    w, h = ukuran_frame
    return {"versi": 1, "titik_kontak": "bawah_tengah_bbox",
            "batas_jauh_y_fraksi": float(batas_jauh_fraksi),
            "batas_jalur_x": [-float(toleransi_jalur), 1 + float(toleransi_jalur)],
            "kalibrasi_titik_normalisasi": [[round(x / w, 9), round(y / h, 9)]
                                             for x, y in titik_kalibrasi]}


def id_area_kepadatan(area):
    serial = json.dumps(area, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serial.encode("utf-8")).hexdigest()[:16]


def baca_area_aktif(folder):
    try:
        with open(os.path.join(folder, FILE_AREA_AKTIF), encoding="utf-8") as handle:
            data = json.load(handle)
        area = data["area"]
        return area if data["area_id"] == id_area_kepadatan(area) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def tulis_json_atomik(path, value):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    temporary = os.fspath(path) + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)
    os.replace(temporary, path)


def jenis_hari(tanggal):
    return "kerja" if tanggal.weekday() < 5 else "akhir_pekan"


def kunci_slot(jam, menit):
    m = (menit // SLOT_MENIT) * SLOT_MENIT
    return f"{jam:02d}:{m:02d}"


def label_kategori(p):
    if p is None:
        return "TANPA DATA"
    return "SEPI" if p < 1 / 3 else "SEDANG" if p < 2 / 3 else "PADAT"


def hitung_durasi(p, t_min, t_max):
    """Persentil → detik bulat untuk 7-segment. Pembulatan biasa (,5 ke atas), bukan round() Python yang
    membulatkan ,5 ke bilangan genap (20,5 → 20 tetapi 21,5 → 22). 1e-9 menahan galat float (20,4999...)."""
    if p is None:
        return t_min
    return int(math.floor(t_min + p * (t_max - t_min) + 0.5 + 1e-9))


class KepadatanLive:
    """Kepadatan live untuk durasi: NAIK CEPAT, TURUN PELAN.
    k = max(rata-rata jendela pendek, rata-rata jendela panjang) jumlah kendaraan di jalur.
      - jalan mendadak ramai → rata-rata pendek ikut naik dalam hitungan detik → durasi langsung panjang;
      - jalan kembali sepi   → rata-rata panjang turun bertahap → durasi memendek perlahan.
    cukup = data sudah mencakup satu jendela pendek. Setelah program baru nyala atau kamera putus lebih
    lama dari jendela panjang, data lama terbuang → belum cukup → putuskan() memakai pola jam (kalau ada)."""

    def __init__(self, jendela_pendek_s, jendela_panjang_s):
        self.pendek, self.panjang = jendela_pendek_s, jendela_panjang_s
        self.riwayat = deque()  # (waktu, jumlah kendaraan)

    def tambah(self, now, k):
        """Catat jumlah kendaraan frame ini → (k_live, cukup)."""
        self.riwayat.append((now, k))
        while now - self.riwayat[0][0] > self.panjang:
            self.riwayat.popleft()
        k_panjang = sum(x for _, x in self.riwayat) / len(self.riwayat)
        baru = [x for t, x in self.riwayat if now - t <= self.pendek]
        return max(sum(baru) / len(baru), k_panjang), now - self.riwayat[0][0] >= self.pendek


class PolaLaluLintas:
    def __init__(self, folder=DIR_DATA, cetak=True, area=None, pakai_data_lama=False):
        self.folder_asal = os.fspath(folder)
        self.area = None if pakai_data_lama else (area if area is not None else baca_area_aktif(folder))
        self.area_id = id_area_kepadatan(self.area) if self.area is not None else None
        self.pakai_data_lama = pakai_data_lama
        # Data tanpa identitas area hanya boleh dibaca melalui opsi legacy eksplisit.
        self.folder = (self.folder_asal if pakai_data_lama else
                       os.path.join(self.folder_asal, "area_" + (self.area_id or "belum_ditetapkan")))
        self.distribusi = np.array([])  # kepadatan_rata per menit, terurut
        self.profil = {}                # (jenis_hari, "HH:MM") → {"k", "n_hari", "n_menit"}
        self.tanggal = []
        self.bangun()
        if cetak:
            print(f"[POLA] {self.ringkasan()}")

    # ---------------- belajar dari rekaman ----------------
    def bangun(self):
        berkas = [f for f in sorted(glob.glob(os.path.join(self.folder, "*_menit.csv")))
                  if not os.path.basename(f).startswith("video_")]
        nilai = []
        self.sumber_menit = defaultdict(int)
        self.diabaikan = defaultdict(int)
        terpakai = set()
        per_tanggal = defaultdict(lambda: [0.0, 0, 0])  # (tanggal, jenis, slot) → [Σk·frame, Σframe, n_menit]
        for f in berkas:
            with open(f, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    try:
                        waktu = datetime.strptime(r["menit"], "%Y-%m-%d %H:%M")
                        frame, k = int(r["frame"]), float(r["kepadatan_rata"])
                    except (KeyError, ValueError):
                        self.diabaikan["format"] += 1
                        continue
                    if not self.pakai_data_lama:
                        if self.area_id is None or r.get("area_id") != self.area_id:
                            self.diabaikan["area_berbeda"] += 1
                            continue
                        try:
                            cakupan = float(r["cakupan_s"])
                        except (KeyError, ValueError):
                            cakupan = 0
                        if not math.isfinite(cakupan) or cakupan < MIN_CAKUPAN_S:
                            self.diabaikan["menit_pendek"] += 1
                            continue
                    if frame < MIN_FRAME or not math.isfinite(k) or k < 0:
                        self.diabaikan["nilai_atau_frame"] += 1
                        continue
                    kunci = (r.get("id_sesi", os.path.basename(f)), r["menit"])
                    if kunci in terpakai:
                        self.diabaikan["duplikat"] += 1
                        continue
                    terpakai.add(kunci)
                    nilai.append(k)
                    self.sumber_menit[r.get("sumber", "rekaman live")] += 1
                    a = per_tanggal[(waktu.date(), jenis_hari(waktu), kunci_slot(waktu.hour, waktu.minute))]
                    a[0] += k * frame
                    a[1] += frame
                    a[2] += 1
        self.distribusi = np.sort(np.array(nilai, dtype=float))

        # profil per slot: rata-rata per tanggal → EMA dari tanggal terlama ke terbaru
        per_slot = defaultdict(list)
        for (tgl, jenis, slot), (jumlah, frame, n) in per_tanggal.items():
            if n >= MIN_MENIT_SLOT:
                per_slot[(jenis, slot)].append((tgl, jumlah / frame, n))
        self.profil = {}
        for kunci, daftar in per_slot.items():
            ema, menit = None, 0
            for _, k, n in sorted(daftar):
                ema = k if ema is None else (1 - ALPHA_EMA) * ema + ALPHA_EMA * k
                menit += n
            self.profil[kunci] = {"k": ema, "n_hari": len(daftar), "n_menit": menit}
        self.tanggal = sorted({k[0] for k in per_tanggal})

    def ringkasan(self):
        if not len(self.distribusi):
            return "belum ada rekaman → durasi = batas minimum (seperti durasi bawaan ESP)"
        return (f"{len(self.distribusi)} menit rekaman dari {len(self.tanggal)} hari, "
                f"{len(self.profil)} slot jam terpelajari, kepadatan median {np.median(self.distribusi):.2f}")

    # ---------------- dipakai saat runtime ----------------
    def persentil(self, k):
        """F(k): posisi k di antara semua menit rekaman (0 = paling sepi, 1 = paling ramai). None = belum ada data."""
        n = len(self.distribusi)
        if n == 0 or k is None:
            return None
        kurang = np.searchsorted(self.distribusi, k, side="left")
        sama = np.searchsorted(self.distribusi, k, side="right") - kurang
        return float((kurang + 0.5 * sama) / n)

    def k_pola(self, waktu_epoch):
        """Kepadatan yang biasa terjadi pada slot jam ini (None kalau belum pernah terekam)."""
        if waktu_epoch is None:
            return None
        t = datetime.fromtimestamp(waktu_epoch)
        p = self.profil.get((jenis_hari(t), kunci_slot(t.hour, t.minute)))
        return p["k"] if p else None

    def putuskan(self, k_live, waktu_epoch, t_min, t_max, live_cukup=True):
        """→ dict: timer (detik), kategori, p, p_live, p_pola, k_pola, dasar.
        Kondisi live yang menentukan. Pola jam hanya cadangan saat live_cukup=False (lihat KepadatanLive)."""
        kp = self.k_pola(waktu_epoch)
        p_live, p_pola = self.persentil(k_live), self.persentil(kp)
        if p_live is not None and (live_cukup or p_pola is None):
            p, dasar = p_live, "kondisi live"
        elif p_pola is not None:
            p, dasar = p_pola, "pola jam"
        else:
            p, dasar = None, "belum ada data"
        timer = hitung_durasi(p, t_min, t_max)
        return {"timer": timer, "kategori": label_kategori(p), "p": p, "p_live": p_live, "p_pola": p_pola,
                "k_pola": kp, "dasar": dasar}

    # ---------------- laporan ----------------
    def ke_dict(self):
        return {
            "dibuat": time.strftime("%Y-%m-%d %H:%M:%S"), "tanggal": [str(t) for t in self.tanggal],
            "area_id": self.area_id, "area": self.area, "folder_data": self.folder,
            "sumber_menit": dict(self.sumber_menit), "baris_diabaikan": dict(self.diabaikan),
            "n_menit": len(self.distribusi),
            "distribusi_kepadatan": self.distribusi.tolist(),
            "persentil_kepadatan": {f"P{q}": round(float(np.percentile(self.distribusi, q)), 3)
                                    for q in (10, 25, 50, 75, 90)} if len(self.distribusi) else {},
            "profil": {f"{j} {s}": {"k": round(v["k"], 3), "persentil": round(self.persentil(v["k"]), 3),
                                    "n_hari": v["n_hari"], "n_menit": v["n_menit"]}
                       for (j, s), v in sorted(self.profil.items())},
            "parameter": {"slot_menit": SLOT_MENIT, "min_frame": MIN_FRAME, "min_menit_slot": MIN_MENIT_SLOT,
                          "alpha_ema": ALPHA_EMA, "min_cakupan_s": MIN_CAKUPAN_S},
        }

    def simpan(self, path=None, aktifkan=False):
        path = path or os.path.join(self.folder_asal, "pola_lalu_lintas.json")
        try:
            tulis_json_atomik(path, self.ke_dict())
            if aktifkan:
                if self.area is None:
                    raise ValueError("Aktivasi profil memerlukan definisi area hitung.")
                tulis_json_atomik(os.path.join(self.folder_asal, FILE_AREA_AKTIF),
                                  {"area_id": self.area_id, "area": self.area})
            return True
        except OSError:
            return False


if __name__ == "__main__":
    pola = PolaLaluLintas()
    d = pola.ke_dict()
    print("Persentil kepadatan per menit:", d["persentil_kepadatan"])
    print(f"{'slot':22} {'kepadatan':>9} {'persentil':>9} {'hari':>5} {'menit':>6}  durasi cadangan (15–25 s)")
    for nama, v in d["profil"].items():
        print(f"{nama:22} {v['k']:>9.2f} {v['persentil']:>9.2f} {v['n_hari']:>5} {v['n_menit']:>6}  "
              f"{hitung_durasi(v['persentil'], 15, 25)} s")
    pola.simpan(aktifkan=pola.area is not None)
    print(f"Disimpan: {FILE_MODEL}")
