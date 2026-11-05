# Ringkasan Audit Kode Sumber — Smart Safe Walking Path

Tanggal audit: 03-11-2026 · Mode: **read-only** (tidak ada berkas proyek yang diubah, tidak ada commit/push).
Kredensial, SSID, URL RTSP, dan alamat IP disamarkan `***`.

## 1. Informasi Repositori

- Branch aktif: `Amelia` (branch utama: `main`)
- Perubahan *working tree* yang belum di-commit:
  - `comvis/test_finetune/testvid_fixed.py` — `SPEED_THRESHOLD_KMH` 40 → **20**
  - `mikon/ESP32-wroom32/platformio.ini` — port node_b `COM8` → `COM17`
  - `comvis/__pycache__/` (untracked)

`git log -n 15 --date=short`:

| Commit | Tanggal | Penulis | Pesan |
|---|---|---|---|
| 859f761 | 2026-10-27 | amelianahardianti | tambah test_finetune + update ESP32 |
| fb6d01f | 2026-10-24 | nathaniaaa | ganti pin echo, terminal rapi, piezo 400 ambang v2 |
| 91f7462 | 2026-10-24 | nathaniaaa | ganti pin echo, terminal rapi, piezo 400 ambang |
| 866d680 | 2026-10-21 | nathaniaaa | ini nambahin delay 5 detik nge buzzer + 1 detik mati sblm countdown nya jalan |
| dee5856 | 2026-10-21 | nathaniaaa | ultrasonic + piezo |
| a866357 | 2026-10-20 | amelianahardianti | Sinkronisasi START/ACK/COMMIT, PREPARING 4 detik, perbaikan WiFi/ESP-NOW |
| 2331880 | 2026-10-19 | nathaniaaa | adding mqtt + esp now for 2 esp with scanning for new wifi klo wifi nya mati). belum ada code yg di pin 5 itu (BI) |
| 4592f30 | 2026-10-19 | amelianahardianti | Tambah video_source dan update firmware ESP32 |
| ecc9f03 | 2026-10-15 | amelianahardianti | Tambah firmware ESP32-C3 piezo dan update ESP32-wroom32 |
| b308094 | 2026-10-15 | amelianahardianti | Tambah firmware ESP32-C3 piezo dan update ESP32-wroom32 |
| 025cbfa | 2026-05-29 | nathaniaaa | fix???? |
| 91a92da | 2026-05-28 | nathaniaaa | nambah timer |
| 3004254 | 2026-05-28 | nathaniaaa | nambah timer |
| 0fd230b | 2026-05-27 | nathaniaaa | byte track |
| 7f3d3c2 | 2026-05-26 | nathaniaaa | mikon |

## 2. Struktur Folder (tanpa `.git`, `.venv`, `.pio`, `__pycache__`)

```
Capstone-B04/
├── comvis/
│   ├── .gitignore
│   ├── main.py · test_kamera.py · test_simulasi.py · test_video.py · test_video2.py · test_ytcctv.py · video_source.py
│   ├── best.pt (6.247.082 B) · yolov8n.pt (6.549.796 B) · yolov8s.pt (22.588.772 B)
│   ├── aman.mp4 · vid.mp4                          (video, tidak diaudit)
│   └── test_finetune/
│       ├── .gitignore (rtsp_url.txt, .venv/, __pycache__/, *.zip)
│       ├── testvid_fixed.py   ← modul CV utama
│       ├── kalibrasi.py
│       ├── bytetrack_fixed.yaml
│       ├── best_e50.pt (44.045.593 B)
│       ├── rtsp_url.example.txt
│       └── rtsp_url.txt (tidak di-commit; berisi kredensial — tidak dikutip)
└── mikon/
    ├── mikon.code-workspace
    ├── ESP32-wroom32/            ← firmware utama
    │   ├── platformio.ini · mosquitto.conf
    │   ├── src/main.cpp (1303 baris)
    │   ├── backup/main_tahap1_logging.cpp · main_tahap2_wifi.cpp · main_test_7seg.cpp · main_traffic_light.cpp
    │   └── include/README · lib/README · test/README · .vscode/
    ├── ESP32-C3-piezo/
    │   ├── platformio.ini · README.md · src/main.cpp
    │   └── docs/analisis-rangkaian.md · docs/dokumentasi-laporan.md
    └── esp32_node_master/
        ├── platformio.ini · src/main.cpp
        └── include/README · lib/README · test/README
```

Pustaka terpasang (`mikon/ESP32-wroom32/.pio/libdeps/{node_a,node_b,esp32doit-devkit-v1}`): ArduinoJson 6.21.6, PubSubClient 2.8, TM1637 (git). Venv `comvis/test_finetune/.venv`: Python 3.12.3, hanya berisi `pip` 24.0.

## 3. Daftar Berkas yang Diaudit

### 3.1 Firmware

| Berkas | Tujuan | Fungsi / kelas (baris) |
|---|---|---|
| `mikon/ESP32-wroom32/src/main.cpp` | Firmware node penyeberangan (FSM, sensor, aktuator, sinkronisasi MQTT+ESP-NOW) | `msTimer` 185, `msSiklus` 186, `setup` 329, `loop` 404, `mulaiSiklusLokal` 435, `cvSegar` 458, `durasiDariCV` 464, `aturSiklus` 471, `tahanJikaNgebut` 487, `terapkanPJU` 516, `gantiFase` 521, `updateSiklus` 563, `prosesPesanPeer` 586, `kirimState` 629, `mqttCallback` 679, `espNowTerima` 708/710, `mulaiEspNow` 736, `kunciChannel` 749, `publishMqtt` 756, `hubungkanMQTT` 776, `taskJaringan` 787, `updateLampu` 911, `updateBuzzer` 931, `setBuzzer` 947, `tombolDitekan` 964, `isrEcho` 986, `updateUltrasonik` 1003, `ambangPiezo` 1040, `updatePiezo` 1045, `kalibrasiSensor` 1075, `kirimTopik` 1145, `formatBaris` 1158, `tulisLog` 1164, `catat` 1179, `catatSerial` 1187, `kirimSensorLive` 1195, `pejalanKakiTerdeteksi` 1236, `tesRelay` 1257, `tampilkanAngka` 1272, `matikanSevenSegment` 1288, `resetSevenSegment` 1300; struct `PesanSync` 225, `PaketNow` 241, `PesanLog` 257; enum `JalurPesan` 222, `FaseSistem` 280, `StatusWifi` 674 |
| `mikon/ESP32-wroom32/platformio.ini` | Build 2 env (node_a, node_b), board esp32doit-devkit-v1, lib_deps | — |
| `mikon/ESP32-wroom32/mosquitto.conf` | Broker lokal: listener 1883 di localhost & IP hotspot (`***`), `allow_anonymous true` | — |
| `mikon/ESP32-wroom32/backup/*.cpp` | Arsip versi firmware & uji 7-segment | lihat Manual Book VIII.3 |
| `mikon/ESP32-C3-piezo/src/main.cpp` | Uji sensor piezo ESP32-C3 (ADC GPIO0, 200 Hz) | `setLed` 101, `modeName` 106, `textAllowed` 116, `printHelp` 118, `printInfo` 134, `calibrateBaseline` 155, `handleCommand` 184, `plotSample` 208, `setup` 229, `loop` 260 |
| `mikon/ESP32-C3-piezo/platformio.ini`, `README.md`, `docs/*.md` | Konfigurasi & dokumentasi uji piezo (tabel hasil uji masih kosong) | — |
| `mikon/esp32_node_master/src/main.cpp` | Demo LDR + LED + MQTT (ESP32-C3 DevKitM-1); kredensial & IP broker tertulis di kode | `callback` 35, `reconnect` 58, `bacaLDR` 75, `setup` 84, `loop` 122 |
| `mikon/esp32_node_master/platformio.ini` | Build env `esp32-c3-devkitm-1` | — |
| `mikon/mikon.code-workspace` | Workspace VS Code (path lokal) | — |

### 3.2 Computer Vision

| Berkas | Tujuan | Fungsi / kelas (baris) |
|---|---|---|
| `comvis/test_finetune/testvid_fixed.py` | Modul CV utama v8 (deteksi, tracking, kecepatan, kepadatan, MQTT, UI) | `on_connect` 54, `on_disconnect` 58, kelas `FrameReader` 107 (`__init__` 117, `start` 129, `_loop` 133, `stop` 181), `buat_homografi` 225, `ke_frame` 244, `kecepatan_regresi` 298; loop utama 308–539; cleanup 541–549 |
| `comvis/test_finetune/kalibrasi.py` | Kalibrasi 4 titik interaktif → `kalibrasi.json` | `klik` 43 |
| `comvis/test_finetune/bytetrack_fixed.yaml` | Parameter ByteTrack | — |
| `comvis/test_finetune/rtsp_url.example.txt` | Contoh format URL RTSP | — |
| `comvis/video_source.py` | Abstraksi sumber video file/RTSP | `is_live_source` 24, `open_source` 28, `mask_url` 34, `normalize_url` 43, `candidate_urls` 52, `FileSource` 64, `RTSPSource` 93 |
| `comvis/test_video2.py` | CV v6 (garis virtual 7,5 m, 40 km/jam, subscribe `jalan/trigger`) | `on_message` 40 |
| `comvis/test_video.py` | CV awal dengan video lokal, 60 km/jam | — (skrip linear) |
| `comvis/main.py`, `comvis/test_simulasi.py` | CV awal dengan webcam & garis START/END | — |
| `comvis/test_ytcctv.py` | Uji stream YouTube CCTV | kelas `VideoStreamWidget` 10 |
| `comvis/test_kamera.py` | Uji kamera | — |

Tidak ditemukan: `requirements.txt`, `README` di root, `kalibrasi.json`, log hasil uji.

### 3.3 Ringkasan Parameter Computer Vision (`testvid_fixed.py`)

| Aspek | Nilai | Baris |
|---|---|---|
| Sumber video | `rtsp_url.txt` (RTSP/RTSPS) atau argumen CLI pertama (file video) | 95–104 |
| Model | `best_e50.pt`, kelas 0–3 (mobil, bus, motor, truk), conf 0,12, iou 0,5, imgsz 960/640 | 81, 340–351 |
| Tracker | ByteTrack `bytetrack_fixed.yaml` | 90 |
| Homografi | (673,252),(805,252),(974,468),(681,468) @1280×720; A–B 13,5 m | 209–211 |
| Kecepatan | Regresi posisi-waktu, jendela 1,0 s, min 6 titik & 0,5 s | 260–262, 298–304 |
| NGEBUT | > 20 km/jam (*working tree*; HEAD 40) + debounce penghitung ≥ 8 | 258, 281, 420–422 |
| Kepadatan | Jalur ±0,15; maks dalam 3 s; SEPI 0–1 = 15, SEDANG 2–3 = 20, PADAT ≥ 4 = 25 | 263, 270–275, 427–437 |
| MQTT | Broker `***`:1883, topik `jalan/status`, interval 0,5 s, payload {kepadatan, kategori, status, timer} | 48–51, 460–467 |
| CLI | `python testvid_fixed.py [video]`; `python kalibrasi.py [video]`; tombol `q` keluar, `SPASI` simulasi | 36–38, 531–539 |
| Dependensi | os, sys, cv2, json, queue, threading, time, collections, numpy, torch, paho.mqtt, ultralytics | 1–13 |

## 4. Tabel Kesesuaian dengan Konsep 27 Oktober 2026

| No | Butir konsep | Hasil | Bukti & catatan |
|---|---|---|---|
| 1 | TRIGGER = PUSH_BUTTON OR (PIEZO_VALID AND ULTRASONIC_VALID) | **SESUAI** | `main.cpp:loop()` 416–420; `pejalanKakiTerdeteksi()` 1243. Tambahan: pesan siklus dari node lain juga memulai siklus. |
| 2 | IDLE: kuning berkedip | **SESUAI** | `updateLampu()` 912–916; 500 ms/500 ms. |
| 3 | PREPARING: buzzer panjang ±5 s lalu diam ±1 s | **SESUAI** | `DURASI_PREPARING_MS` 6000, `BUZZER_JEDA_PREP_MS` 1000; `updateBuzzer()` 933–934. Komentar kepala berkas masih "3 detik" (baris 17). |
| 4 | PREPARING ditahan bila NGEBUT sampai `TAHAN_MAKS_MS` | **SESUAI** (dengan batasan) | `tahanJikaNgebut()` 487–512; `TAHAN_MAKS_MS` = 15000. Batasan: hanya dievaluasi pada posisi 3,5–5,0 s; hanya node pemilik; sekali per siklus; dilepas bila data CV > 5 s. |
| 5 | COUNTDOWN: merah kendaraan menyala + seven-segment | **SESUAI** | `updateLampu()` 921; `updateSiklus()` 575–582; tampil N→0 (N+1 s). Peruntukan lampu "kendaraan" tidak tertulis di kode [PERLU KONFIRMASI]. |
| 6 | HIJAU 7 s lalu kembali IDLE | **SESUAI** | `DURASI_HIJAU_MS` 7000; `updateSiklus()` 569–573. |
| 7 | SEPI 0–1 = 15 s, SEDANG 2–3 = 20 s, PADAT ≥ 4 = 25 s | **SESUAI** | `testvid_fixed.py` 270–274, 432–437. |
| 8 | Nilai maksimum kepadatan dalam jendela 3 s | **SESUAI** | `testvid_fixed.py` 275, 427–430. |
| 9 | 20 km/jam = NGEBUT | **SESUAI pada working tree / BERBEDA pada commit HEAD** | HEAD `859f761` = 40; *working tree* = 20 (belum di-commit). Perbandingan `>` (tepat 20 km/jam tidak NGEBUT). Ada debounce penghitung ≥ 8. |
| 10 | Homografi 4 titik, jarak A–B 13,5 m | **SESUAI** | `testvid_fixed.py` 209–236. |
| 11 | Regresi posisi-waktu jendela ±1 s | **SESUAI** | `JENDELA_S` 1,0; `kecepatan_regresi()` 298–304. |
| 12 | MQTT topik `jalan/status` tiap ±500 ms | **SESUAI** | `PUBLISH_INTERVAL_S` 0,5; hanya saat tersambung. |
| 13 | Payload {kepadatan, kategori, status, timer} | **SESUAI** | `testvid_fixed.py` 462–467. Firmware hanya memakai `timer` & `status`. |
| 14 | Dua node ESP32 firmware sama dibedakan `NODE_ID` | **SESUAI** | `platformio.ini` env node_a/node_b. `ADA_BUZZER` tidak dipakai di kode. |
| 15 | ESP-NOW sebagai *fallback* | **BERBEDA** | ESP-NOW dikirim **paralel** dengan MQTT setiap saat (`kirimState()` 640–653) dan diutamakan untuk koreksi drift (608); bukan hanya cadangan. |
| 16 | Countdown default saat Wi-Fi/CV tidak ada | **SESUAI** | 15 s bila data CV > 5 s/tidak valid (`durasiDariCV()` 464–468). |
| 17 | PJU dikendalikan LDR, terpisah dari kepadatan | **SESUAI** (catatan) | LDR dibaca sekali saat pemicu; PJU hanya ON pada TIMER & HIJAU (`terapkanPJU()` 516–519). Tidak ada keterkaitan dengan kepadatan. |
| 18 | Sinkronisasi/ACK antarnode | **TIDAK DITEMUKAN** (ACK) | Versi kini tanpa ACK; sinkronisasi via heartbeat + posisi. Handshake START/ACK/COMMIT hanya ada di riwayat commit `a866357`. |
| 19 | Seven-segment via 74LS47 | **SESUAI** | `tampilkanAngka()` 1272–1285. |

Rekap: 16 SESUAI (termasuk 2 dengan catatan/batasan), 1 SESUAI/BERBEDA tergantung versi, 1 BERBEDA, 1 TIDAK DITEMUKAN.

## 5. Temuan Risiko Keselamatan dan Keamanan

### 5.1 Keselamatan

| No | Temuan | Tingkat | Bukti | Rekomendasi |
|---|---|---|---|---|
| S1 | **Countdown berjalan walau status masih NGEBUT** setelah `TAHAN_MAKS_MS` (15 s) habis | Tinggi | `main.cpp:tahanJikaNgebut()` 501, 507–510 | Pertahankan penahanan selama NGEBUT, atau beri peringatan khusus; dokumentasikan sebagai keputusan desain |
| S2 | NGEBUT hanya dievaluasi pada posisi 3,5–5,0 s PREPARING; kendaraan NGEBUT selama TIMER tidak ditangani | Tinggi | 491, 495–498 | Pertimbangkan pemeriksaan sepanjang PREPARING dan peringatan saat TIMER |
| S3 | Data CV hilang > 5 s melepas penahanan (fail-open) | Sedang | 193, 500, 510 | Pertimbangkan perilaku konservatif saat data CV hilang di tengah penahanan |
| S4 | Hanya node pemilik yang menahan; bila tautan putus, node lain dapat masuk TIMER lebih dulu → sinyal dua sisi berbeda | Sedang | 488, 604–615 | Tambahkan indikasi/penanganan saat peer tidak terdengar |
| S5 | Uji relay saat boot (`TES_RELAY_SAAT_BOOT = true`) menyalakan merah→kuning→hijau→PJU bergantian (~5,2 s) diikuti kalibrasi 3 s; selama itu sistem tidak menanggapi pemicu | Sedang | 219, 396–397, 1257–1270 | Set `false` untuk pemasangan lapangan |
| S6 | Durasi bawaan 15 s (nilai terkecil) dipakai saat CV tidak ada, juga saat kondisi sebenarnya PADAT | Rendah–Sedang | 131, 464–468 | Pertimbangkan nilai bawaan lebih panjang |
| S7 | Kalibrasi sensor saat boot mengasumsikan area kosong; bila ada orang/benda, ambang menjadi keliru | Sedang | 1075–1135 | Prosedur boot tertulis; pantau log `PERINGATAN` |
| S8 | Strapping pin ESP32 dipakai untuk relay/ECHO (GPIO2 PJU, GPIO15 Hijau, GPIO5 ECHO) — dapat memengaruhi boot bila level eksternal tidak sesuai | Rendah | 100, 103, 106 | Verifikasi perilaku boot pada perangkat keras [PERLU KONFIRMASI] |
| S9 | Komentar kode tidak konsisten dengan nilai aktual (PREPARING "3 detik", heartbeat "1 detik", buzzer "sisa 15-4") — risiko salah pemahaman pemeliharaan | Rendah | 17, 30, 928 vs 175, 198 | Perbarui komentar |

### 5.2 Keamanan Informasi

| No | Temuan | Bukti | Rekomendasi |
|---|---|---|---|
| K1 | SSID & kata sandi Wi-Fi tertulis langsung dan ter-commit di kode | `main.cpp` 49–50; `mikon/esp32_node_master/src/main.cpp` 15–17 | Pindahkan ke berkas konfigurasi yang di-*ignore*; ganti kata sandi; jangan sertakan dalam lampiran HKI |
| K2 | Broker MQTT tanpa autentikasi (`allow_anonymous true`) — perangkat lain di hotspot dapat memalsukan `jalan/status` (mis. "AMAN") atau `penyeberangan/sync` | `mosquitto.conf` | Aktifkan autentikasi/ACL |
| K3 | ESP-NOW broadcast tanpa enkripsi; hanya disaring dengan *magic* `PYB2` | `main.cpp` 238, 744 | Pertimbangkan peer terdaftar + enkripsi |
| K4 | `rtsp_url.txt` berisi kredensial kamera (lokal, di-*ignore* git — sudah benar) | `comvis/test_finetune/.gitignore` | Pastikan tidak ikut terlampir |

## 6. Daftar Butir [PERLU KONFIRMASI]

| No | Butir | Alasan |
|---|---|---|
| PK-01 | Versi Python dan pustaka CV (ultralytics, torch/CUDA, paho-mqtt, opencv-python, numpy) | Tidak ada `requirements.txt`; venv lokal kosong; versi ultralytics hanya dari komentar |
| PK-02 | Versi platform `espressif32` / Arduino core | Tidak dipatok di `platformio.ini` |
| PK-03 | Versi Mosquitto | Tidak tercatat |
| PK-04 | Peruntukan lampu merah/kuning/hijau (kendaraan atau pejalan kaki) | Kode hanya menamai `LAMPU_MERAH/KUNING/HIJAU` |
| PK-05 | Fungsi fisik lampu pilot (GPIO4) | Tidak dijelaskan di kode |
| PK-06 | Kondisi perangkat keras node B (traffic light & buzzer) dan maksud flag `ADA_BUZZER` | Komentar `platformio.ini` baris 35; flag tidak dipakai di kode |
| PK-07 | Dataset, jumlah epoch, dan metrik model `best_e50.pt` | Hanya komentar "yolo26m fine-tuning dataset Roboflow" |
| PK-08 | Versi ambang kecepatan yang diajukan (20 *working tree* vs 40 HEAD) serta semantik `>` vs `≥` | Perubahan belum di-commit |
| PK-09 | Validitas titik kalibrasi bawaan dan pengukuran jarak 13,5 m | Hanya komentar; `kalibrasi.json` tidak ada |
| PK-10 | Akurasi estimasi kecepatan dan kepadatan | Tidak ada data validasi |
| PK-11 | Dasar penetapan ambang piezo 400 dan parameter ultrasonik (150 cm, margin 20 cm, 3 bacaan) | Tidak ada data uji di repo |
| PK-12 | Rangkaian pengkondisi piezo dan pembagi tegangan ECHO pada node ESP32-WROOM32 | Dokumentasi rangkaian hanya untuk ESP32-C3 |
| PK-13 | Spesifikasi relay, lampu, buzzer, seven-segment (common anode), catu daya | Tidak ada di repo |
| PK-14 | Hasil 17 skenario pengujian (Manual Book V.6) | Tidak ada log/hasil uji |
| PK-15 | Peran anggota tim dan pemetaan akun git (`amelianahardianti`, `nathaniaaa`) | Tidak dapat dibuktikan dari kode |
| PK-16 | Perilaku PJU yang dimaksud konsep (menyala terus saat malam vs hanya saat penyeberangan) | Kode: hanya TIMER & HIJAU |
| PK-17 | Apakah pelepasan penahanan saat `TAHAN_MAKS_MS` habis (status masih NGEBUT) disengaja | Risiko keselamatan S1 |
| PK-18 | Status arsip pendukung (backup, ESP32-C3-piezo, esp32_node_master, CV versi lama) dalam pendaftaran HKI | Bukan bagian jalur eksekusi utama |
| PK-19 | Spesifikasi kamera IP serta laptop/GPU yang dipakai | Tidak tercatat |
| PK-20 | Jaringan pada pemasangan akhir (hotspot laptop atau infrastruktur lain) | Kode & konfigurasi mengasumsikan hotspot Windows |
| PK-21 | Kecukupan pemantauan satu lajur (ROI 50–95% lebar frame) untuk lalu lintas dua arah | Hanya lajur kanan yang dipantau |
| PK-22 | Keberadaan argumen `quantize=16` pada ultralytics 8.4.188 | Hanya klaim komentar baris 349 |
| PK-23 | Perilaku strapping pin (GPIO2/5/15) pada perangkat keras nyata | Lihat S8 |

**Jumlah butir [PERLU KONFIRMASI] terenumerasi: 23** (ditambah kolom "Hasil aktual" pada 17 skenario uji yang tercakup oleh PK-14).

## 7. Catatan Proses Audit

- Seluruh berkas proyek hanya dibaca; satu-satunya berkas baru adalah folder `_manual_book_hki/` (tidak di-*git add*).
- Saat memeriksa bentuk `rtsp_url.txt`, perintah penyamaran pada sesi audit tidak cocok dengan skema `rtsps://`, sehingga kredensial kamera sempat tampil di keluaran terminal sesi audit. Kredensial tersebut **tidak** dituliskan ke berkas mana pun. Disarankan mengganti kata sandi kamera bila keluaran sesi tersebut dibagikan.
