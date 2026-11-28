"""
Uji instrumentasi U5 TANPA kamera, TANPA model YOLO, TANPA MQTT.

Kelas FrameReader ASLI diambil langsung dari comvis/test_finetune/testvid_fixed.py (lewat ast,
tanpa menjalankan skrip CV), lalu dijalankan dengan "kamera tiruan" yang putus dan tersambung lagi.
Yang diperiksa:
  1. Live: tiap gangguan menghasilkan "[WARNING] Sinyal RTSP terputus!" per percobaan gagal,
     dan TEPAT SATU "[INFO] Stream tersambung kembali" saat frame pertama diterima lagi.
  2. Frame tetap mengalir ke antrean setelah tersambung, epoch naik tiap reconnect (perilaku lama).
  3. Mode file: tidak ada reconnect & tidak ada log U5 (perilaku lama: berhenti saat file habis).

Jalankan:  python uji_bab5\\tes_u5_reconnect.py      -> akhir: "SEMUA UJI U5 LULUS"
"""
import ast
import contextlib
import io
import os
import queue
import sys
import threading
import time

PATH_CV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "comvis", "test_finetune", "testvid_fixed.py")


class Cv2Tiruan:
    CAP_PROP_FPS = 5
    CAP_PROP_POS_MSEC = 0


class KameraTiruan:
    """frames = jumlah frame sebelum putus (None = tak terbatas); terbuka=False = gagal tersambung."""
    pts_ms = 0.0

    def __init__(self, frames, terbuka=True):
        self.sisa, self.terbuka = frames, terbuka

    def isOpened(self):
        return self.terbuka

    def get(self, prop):
        return 30.0 if prop == Cv2Tiruan.CAP_PROP_FPS else KameraTiruan.pts_ms

    def grab(self):
        time.sleep(0.005)
        if not self.terbuka or self.sisa == 0:
            return False
        if self.sisa is not None:
            self.sisa -= 1
        KameraTiruan.pts_ms += 33.3
        return True

    def retrieve(self):
        return True, "frame"

    def release(self):
        pass


def muat_framereader(buka_video):
    sumber = open(PATH_CV, encoding="utf-8").read()
    pohon = ast.parse(sumber)
    kelas = next(n for n in pohon.body if isinstance(n, ast.ClassDef) and n.name == "FrameReader")
    ns = {"cv2": Cv2Tiruan, "queue": queue, "threading": threading, "time": time, "buka_video": buka_video}
    exec(compile(ast.get_source_segment(sumber, kelas), PATH_CV, "exec"), ns)
    return ns["FrameReader"]


def jalankan(skenario, live, batas_s=15, frame_target=None):
    antrean_kamera = list(skenario)
    FrameReader = muat_framereader(lambda src, lv: antrean_kamera.pop(0))
    keluaran = io.StringIO()
    frame_diterima = 0
    with contextlib.redirect_stdout(keluaran):
        r = FrameReader("tiruan", live).start()
        mulai = time.time()
        while time.time() - mulai < batas_s:
            try:
                item = r.q.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is None:
                break
            frame_diterima += 1
            if frame_target and frame_diterima >= frame_target and not antrean_kamera:
                break
        r.stop()
    return keluaran.getvalue(), frame_diterima, r.epoch


def periksa(nama, syarat):
    print(f"  [{'OK' if syarat else 'GAGAL'}] {nama}")
    return syarat


def main():
    lulus = True
    print(f"Sumber FrameReader: {PATH_CV}\n")

    print("Uji 1 - live: 5 frame, putus (1x gagal sambung), 10 frame, putus (2x gagal), lalu normal")
    sken = [KameraTiruan(5), KameraTiruan(0, False), KameraTiruan(10),
            KameraTiruan(0, False), KameraTiruan(0, False), KameraTiruan(None)]
    log, n, epoch = jalankan(sken, live=True, frame_target=40)
    warn = log.count("[WARNING] Sinyal RTSP terputus!")
    info = [b for b in log.splitlines() if b.startswith("[INFO] Stream tersambung kembali")]
    for b in info:
        print(f"    log: {b}")
    lulus &= periksa(f"WARNING per percobaan gagal = 5 (dapat {warn})", warn == 5)
    lulus &= periksa(f"INFO tersambung kembali tepat 2 kali, satu per gangguan (dapat {len(info)})", len(info) == 2)
    lulus &= periksa(f"epoch naik tiap reconnect = 5 (dapat {epoch})", epoch == 5)
    lulus &= periksa(f"frame tetap mengalir setelah tersambung (diterima {n})", n >= 20)
    lulus &= periksa("urutan: INFO muncul setelah WARNING", bool(info) and log.index("[WARNING]") < log.index("[INFO]"))

    print("\nUji 2 - mode file: 3 frame lalu file habis")
    log, n, epoch = jalankan([KameraTiruan(3)], live=False)
    lulus &= periksa(f"tanpa WARNING/INFO reconnect (log: {log.strip() or 'kosong'})",
                     "WARNING" not in log and "Stream tersambung" not in log)
    lulus &= periksa(f"3 frame diterima lalu berhenti (dapat {n}), epoch 0 (dapat {epoch})", n == 3 and epoch == 0)

    print("\n" + ("SEMUA UJI U5 LULUS" if lulus else "ADA UJI U5 YANG GAGAL"))
    sys.exit(0 if lulus else 1)


if __name__ == "__main__":
    main()
