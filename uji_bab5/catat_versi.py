"""
Mencatat identitas versi yang dipakai pada pengujian Bab 5 TANPA melakukan commit.

  python uji_bab5\\catat_versi.py        -> uji_bab5\\hasil\\versi_uji_<waktu>.txt

Isi: hash commit terakhir (HEAD) + branch, daftar perubahan lokal (git status), diff stat,
SHA256 file kode/konfigurasi/model yang dipakai, dan SHA256 firmware hasil build terakhir.
Hanya membaca repository (git rev-parse / status / diff), tidak mengubah apa pun.
logger_uji.py memanggil ringkas() untuk info.txt setiap sesi.
"""
import hashlib
import os
import subprocess
import sys
from datetime import datetime

DIR_SINI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DIR_SINI)

FILE_UTAMA = [
    "mikon/ESP32-wroom32/src/main.cpp",
    "mikon/ESP32-wroom32/platformio.ini",
    "comvis/test_finetune/testvid_fixed.py",
    "comvis/test_finetune/layar_besar.py",
    "comvis/test_finetune/bytetrack_fixed.yaml",
    "comvis/best_teknik.pt",
]
FIRMWARE = [
    "mikon/ESP32-wroom32/.pio/build/node_a/firmware.bin",
    "mikon/ESP32-wroom32/.pio/build/node_b/firmware.bin",
]


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True,
                              timeout=20).stdout.rstrip()
    except Exception:  # noqa: BLE001
        return "?"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def baris_hash(rel):
    p = os.path.join(REPO, rel)
    if not os.path.exists(p):
        return f"  (tidak ada)  {rel}"
    waktu = datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")
    return f"  {sha256(p)[:16]}  {os.path.getsize(p):>10} B  {waktu}  {rel}"


def file_uji():
    return sorted(f"uji_bab5/{n}" for n in os.listdir(DIR_SINI)
                  if os.path.isfile(os.path.join(DIR_SINI, n)) and n.endswith((".py", ".ps1", ".conf", ".md")))


def ringkas():
    """Versi singkat untuk info.txt tiap sesi logger."""
    out = [f"Commit HEAD  : {git('rev-parse', 'HEAD')} (branch {git('rev-parse', '--abbrev-ref', 'HEAD')})",
           "Perubahan lokal (git status):"]
    st = git("status", "--porcelain")
    out += ["  " + b for b in st.splitlines()] if st else ["  (tidak ada)"]
    out.append("SHA256 (16 digit awal):")
    out += [baris_hash(f) for f in ("mikon/ESP32-wroom32/src/main.cpp", "comvis/test_finetune/testvid_fixed.py")]
    out += [baris_hash(f) for f in FIRMWARE]
    return "\n".join(out)


def lengkap():
    out = [f"Identitas versi pengujian Bab 5 - dicatat {datetime.now():%Y-%m-%d %H:%M:%S}",
           "(tanpa commit; versi = HEAD di bawah + perubahan lokal yang tercantum)", "",
           f"Commit HEAD : {git('rev-parse', 'HEAD')}",
           f"Branch      : {git('rev-parse', '--abbrev-ref', 'HEAD')}",
           f"Commit info : {git('log', '-1', '--format=%h %ad %s', '--date=iso')}", "",
           "Perubahan lokal (git status --porcelain):"]
    st = git("status", "--porcelain")
    out += ["  " + b for b in st.splitlines()] if st else ["  (tidak ada)"]
    out += ["", "Ringkasan diff terhadap HEAD (git diff --stat):"]
    out += ["  " + b for b in git("diff", "--stat").splitlines()] or ["  (tidak ada)"]
    out += ["", "SHA256 file utama (16 digit awal, ukuran, waktu ubah):"]
    out += [baris_hash(f) for f in FILE_UTAMA]
    out += ["", "SHA256 firmware hasil build terakhir (yang akan di-upload jika sumber tidak berubah):"]
    out += [baris_hash(f) for f in FIRMWARE]
    out += ["", "SHA256 paket uji_bab5:"]
    out += [baris_hash(f) for f in file_uji()]
    return "\n".join(out)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    teks = lengkap()
    folder = os.path.join(DIR_SINI, "hasil")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"versi_uji_{datetime.now():%Y%m%d_%H%M%S}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(teks + "\n")
    print(teks)
    print(f"\nDisimpan: {path}")


if __name__ == "__main__":
    main()
