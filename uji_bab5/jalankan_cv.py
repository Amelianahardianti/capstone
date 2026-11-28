"""
Menjalankan modul CV final (comvis/test_finetune/testvid_fixed.py) TANPA mengubahnya,
sambil mencatat semua keluarannya dengan timestamp laptop (ms) ke file.

  Kamera CCTV (butuh jaringan UGM):  python uji_bab5\\jalankan_cv.py --label S6_ugm
  File video (bisa di mana saja)  :  python uji_bab5\\jalankan_cv.py --label S6_lokal --video comvis\\aman.mp4 --ulang 5

Keluaran: uji_bab5\\hasil\\<waktu>_<label>_cv\\cv.log dan ringkasan_cv.txt
Alamat kamera (dari rtsp_url.txt) diganti "<KAMERA>" di log agar tidak ikut tersebar.
Hentikan CV dengan tombol Q di jendela CV (atau Ctrl+C di terminal ini).
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import urlsplit

DIR_SINI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DIR_SINI)
DIR_CV = os.path.join(REPO, "comvis", "test_finetune")
SKRIP_CV = os.path.join(DIR_CV, "testvid_fixed.py")
PENANDA = ("[MQTT]", "[INFO]", "[ERROR]", "[WARNING]", "[CV]", "[TIME]", "[KALIBRASI]", "[RUNNER]")


def jam():
    return datetime.now().isoformat(timespec="milliseconds")


def host_kamera():
    try:
        with open(os.path.join(DIR_CV, "rtsp_url.txt")) as f:
            return urlsplit(f.read().strip()).hostname
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description="Jalankan testvid_fixed.py dengan log bertimestamp")
    ap.add_argument("--label", required=True)
    ap.add_argument("--video", help="file video (tanpa ini = kamera RTSPS dari rtsp_url.txt)")
    ap.add_argument("--ulang", type=int, default=1,
                    help="khusus --video: putar ulang N kali (ada jeda beberapa detik saat model dimuat ulang)")
    ap.add_argument("--hasil", default=os.path.join(DIR_SINI, "hasil"))
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    folder = os.path.join(args.hasil, f"{datetime.now():%Y%m%d_%H%M%S}_{args.label}_cv")
    os.makedirs(folder, exist_ok=True)
    path_log = os.path.join(folder, "cv.log")
    host = host_kamera()

    cmd = [sys.executable, "-u", SKRIP_CV]
    if args.video:
        cmd.append(os.path.abspath(args.video))
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")

    def samarkan(teks):
        return teks.replace(host, "<KAMERA>") if host else teks

    putaran = args.ulang if args.video else 1
    with open(path_log, "w", encoding="utf-8") as log:
        def tulis(teks):
            t = jam()
            teks = samarkan(teks)
            log.write(f"{t}\t{teks}\n")
            log.flush()
            print(f"{t[11:]} {teks}")

        tulis(f"[RUNNER] sumber: {'file ' + os.path.basename(args.video) if args.video else 'kamera (rtsp_url.txt)'}"
              f", putaran: {putaran}")
        p = None
        try:
            for i in range(putaran):
                tulis(f"[RUNNER] menjalankan testvid_fixed.py (putaran {i + 1}/{putaran})")
                t_mulai = time.time()
                p = subprocess.Popen(cmd, cwd=DIR_CV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     env=env, text=True, encoding="utf-8", errors="replace", bufsize=1)
                for baris in p.stdout:
                    tulis(baris.rstrip("\r\n"))
                kode = p.wait()
                tulis(f"[RUNNER] testvid_fixed.py selesai (kode keluar {kode})")
                if kode != 0 or time.time() - t_mulai < 20:
                    # testvid_fixed.py memakai exit() (kode 0) saat gagal membuka model/video:
                    # proses yang selesai < 20 s dianggap gagal, tidak diulang
                    if i + 1 < putaran:
                        tulis("[RUNNER] putaran berhenti terlalu cepat / gagal, tidak diulang. Periksa pesan di atas.")
                    break
        except KeyboardInterrupt:
            tulis("[RUNNER] dihentikan dengan Ctrl+C")
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    p.kill()

    # Ringkasan: baris penting saja
    with open(path_log, encoding="utf-8") as f:
        baris = [b.rstrip("\n") for b in f]
    penting = [b for b in baris if any(p in b for p in PENANDA)]
    putus = [b for b in baris if "Sinyal RTSP terputus" in b]
    tanpa_frame = [b for b in baris if "Belum ada frame baru" in b]
    pulih = [b for b in baris if "Stream tersambung kembali" in b]   # log U5 di testvid_fixed.py
    with open(os.path.join(folder, "ringkasan_cv.txt"), "w", encoding="utf-8") as f:
        f.write(f"Label: {args.label}\nLog: cv.log ({len(baris)} baris)\n")
        f.write(f"Peringatan 'Sinyal RTSP terputus': {len(putus)} kali\n")
        if putus:
            f.write(f"  pertama: {putus[0].split(chr(9))[0]}\n  terakhir: {putus[-1].split(chr(9))[0]}\n")
        f.write(f"Peringatan 'Belum ada frame baru': {len(tanpa_frame)} kali\n")
        if tanpa_frame:
            f.write(f"  pertama: {tanpa_frame[0].split(chr(9))[0]}\n  terakhir: {tanpa_frame[-1].split(chr(9))[0]}\n")
        f.write(f"Stream tersambung kembali (log U5): {len(pulih)} kali\n")
        for b in pulih:
            f.write(f"  {b}\n")
        f.write("\nBaris penting:\n")
        f.write("\n".join(penting) + "\n")
    print(f"\nLog CV: {path_log}")
    time.sleep(0.2)


if __name__ == "__main__":
    main()
