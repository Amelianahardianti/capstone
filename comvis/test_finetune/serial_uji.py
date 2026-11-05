import os
import sys
import time
import threading

import serial

# ===============================================================
# Perekam Serial ESP32 selama uji ketahanan (pasangan testvid_uji.py).
# Kalau ESP crash (ringkasan uji: reset PANIC / *_WDT), pesan "Guru Meditation" + Backtrace hanya
# keluar di Serial USB, tidak lewat MQTT. Script ini merekam semua baris Serial ke log_uji/, jadi
# penyebab crash bisa dilacak setelah uji (backtrace di-decode dengan firmware.elf env *_uji).
#
# Pemakaian: python serial_uji.py COM15 COM16
# Port dibuka dengan DTR/RTS mati → ESP TIDAK ter-reset saat perekam dijalankan.
# Kabel dicabut / port hilang → dicoba buka lagi tiap 3 s.
# ===============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR  = os.path.join(BASE_DIR, "log_uji")
PENANDA_CRASH = ("Guru Meditation", "Backtrace", "abort()", "panic", "rst:0x", "Stack canary", "Brownout")


def rekam(port, stempel):
    nama = os.path.join(LOG_DIR, f"serial_{stempel}_{port}.txt")
    with open(nama, "a", encoding="utf-8") as f:
        while True:
            try:
                ser = serial.Serial()
                ser.port, ser.baudrate, ser.timeout = port, 115200, 1
                ser.dtr = ser.rts = False  # diset sebelum open() agar EN/IO0 tidak tersentuh
                ser.open()
                print(f"[SERIAL] {port} direkam ke {nama}")
                while True:
                    baris = ser.readline()
                    if not baris:
                        continue
                    teks = baris.decode("utf-8", "replace").rstrip()
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {teks}\n")
                    f.flush()
                    if any(p in teks for p in PENANDA_CRASH):
                        print(f"[SERIAL {port}] !!! {teks}")
            except (serial.SerialException, OSError) as e:
                print(f"[SERIAL] {port} tidak bisa dibaca ({e}), coba lagi 3 s...")
                time.sleep(3)


if len(sys.argv) < 2:
    print("Pemakaian: python serial_uji.py COM15 COM16")
    sys.exit(1)

os.makedirs(LOG_DIR, exist_ok=True)
stempel = time.strftime("%Y%m%d_%H%M%S")
for port in sys.argv[1:]:
    threading.Thread(target=rekam, args=(port, stempel), daemon=True).start()
print("[SERIAL] Merekam... Ctrl+C untuk berhenti.")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("[SERIAL] Berhenti.")
