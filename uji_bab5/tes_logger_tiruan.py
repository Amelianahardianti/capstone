"""
Uji fungsi logger_uji.py + analisis_uji.py TANPA ESP32 (port Serial tiruan).

Dua "ESP tiruan" mengirim baris berformat firmware final: satu siklus milik Node A,
Node B mengikuti dengan awal MERAH 50 ms lebih lambat. Logger dijalankan 8 detik
(hasil ke folder sementara, bukan uji_bab5\\hasil), lalu diperiksa:
  - serial_A.log / serial_B.log berisi semua baris dengan timestamp laptop
  - tabel_sinkron.csv: 1 siklus, pemilik A, jalur ESP-NOW, N=3, delta MERAH ~ +50 ms
  - ketidakpastian timestamp dihitung dari baris COUNTDOWN

Jalankan:  python uji_bab5\\tes_logger_tiruan.py      -> akhir: "UJI LOGGER LULUS"
"""
import csv
import os
import sys
import tempfile
import time
import types

DIR_SINI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, DIR_SINI)


def jadwal(node, geser):
    """(detik, baris) seperti keluaran Serial firmware final."""
    b = []
    if node == "A":
        b += [(0.5, "[A 00:00:10] TRIGGER   | Push button ditekan"),
              (0.5, "[A 00:00:10] CV        | tidak ada data CV -> pakai default 3 s"),
              (0.5, "[A 00:00:10] FASE      | PREPARING : buzzer panjang 5 s + diam 1 s, countdown dalam 6000 ms"),
              (0.5, "[A 00:00:10] FASE      |             siklus 1A2B3C4D, pemilik node A")]
    else:
        b += [(0.5 + geser, "[B 00:00:12] SYNC      | Ikut siklus 1A2B3C4D dari node A via ESP-NOW "
                            "(START, posisi 0 ms, countdown 3 s)"),
              (0.5 + geser, "[B 00:00:12] FASE      |             siklus 1A2B3C4D, pemilik node A")]
    b.append((1.0 + geser, f"[{node} 00:00:11] SENSOR    | Piezo    0 / ambang  400 [  -  ]"))
    b.append((1.5 + geser, f"[{node} 00:00:11] FASE      | MERAH     : countdown 3 s, PJU OFF"))
    for i, angka in enumerate((3, 2, 1, 0)):
        b.append((1.5 + geser + i, f"[{node} 00:00:1{i}] COUNTDOWN | {angka:2d}"))
    b.append((5.5 + geser, f"[{node} 00:00:15] FASE      | HIJAU     : 7 s"))
    b.append((6.0 + geser, f"[{node} 00:00:16] FASE      | IDLE      : siklus selesai, PJU OFF, kuning kedip"))
    return b


class SerialTiruan:
    JADWAL = {"TIRUAN_A": jadwal("A", 0.0), "TIRUAN_B": jadwal("B", 0.050)}

    def __init__(self):
        self.port = self.baudrate = None
        self.timeout = 0.2
        self.dtr = self.rts = False
        self._sisa = []
        self._t0 = None

    def open(self):
        self._sisa = list(self.JADWAL[self.port])
        self._t0 = time.perf_counter()

    @property
    def in_waiting(self):
        return 0

    def read(self, n=1):
        batas = time.perf_counter() + self.timeout
        while time.perf_counter() < batas:
            t = time.perf_counter() - self._t0
            siap = [x for x in self._sisa if x[0] <= t]
            if siap:
                self._sisa = [x for x in self._sisa if x[0] > t]
                return b"".join(s.encode() + b"\r\n" for _, s in siap)
            time.sleep(0.001)
        return b""

    def close(self):
        pass


def main():
    sys.modules["serial"] = types.SimpleNamespace(Serial=SerialTiruan, __version__="tiruan")
    import logger_uji
    tmp = tempfile.mkdtemp(prefix="tes_logger_")
    sys.argv = ["logger_uji.py", "--label", "tiruan", "--port-a", "TIRUAN_A", "--port-b", "TIRUAN_B",
                "--durasi", "8", "--ping", "0", "--hasil", tmp]
    logger_uji.main()

    folder = os.path.join(tmp, os.listdir(tmp)[0])
    hasil = True

    def periksa(nama, syarat):
        nonlocal hasil
        hasil &= bool(syarat)
        print(f"  [{'OK' if syarat else 'GAGAL'}] {nama}")

    print("\n=== Pemeriksaan uji logger ===")
    for node, n_baris in (("A", 12), ("B", 10)):
        with open(os.path.join(folder, f"serial_{node}.log"), encoding="utf-8") as f:
            baris = f.read().splitlines()
        periksa(f"serial_{node}.log berisi {n_baris} baris bertimestamp (dapat {len(baris)})",
                len(baris) == n_baris and all("\t[" in b for b in baris))
    with open(os.path.join(folder, "tabel_sinkron.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    periksa(f"tabel_sinkron.csv: 1 siklus (dapat {len(rows)})", len(rows) == 1)
    if rows:
        r = rows[0]
        d = float(r["delta_MERAH_ms(pengikut-pemilik)"] or "nan")
        periksa(f"pemilik A, pengikut B, jalur ESP-NOW, N=3 (dapat {r['pemilik']}, {r['pengikut']}, "
                f"{r['jalur_ikut_pengikut']}, {r['N_detik']})",
                (r["pemilik"], r["pengikut"], r["jalur_ikut_pengikut"], r["N_detik"]) == ("A", "B", "ESP-NOW", "3"))
        periksa(f"delta MERAH ~ +50 ms, toleransi penjadwalan PC 20-120 ms (dapat {d:.1f} ms)", 20 <= d <= 120)
    with open(os.path.join(folder, "ringkasan.txt"), encoding="utf-8") as f:
        ringkasan = f.read()
    periksa("ringkasan memuat ketidakpastian timestamp kedua node",
            "Node A: 3 interval" in ringkasan and "Node B: 3 interval" in ringkasan)
    periksa("info.txt memuat commit HEAD & SHA256", "Commit HEAD" in open(os.path.join(folder, "info.txt"),
                                                                          encoding="utf-8").read())
    print(f"\nFolder hasil uji tiruan: {folder}")
    print("UJI LOGGER LULUS" if hasil else "UJI LOGGER GAGAL")
    sys.exit(0 if hasil else 1)


if __name__ == "__main__":
    main()
