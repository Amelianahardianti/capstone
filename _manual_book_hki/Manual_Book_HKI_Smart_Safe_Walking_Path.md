<div align="center">

# UNIVERSITAS GADJAH MADA
## Departemen Teknik Elektro dan Teknologi Informasi

<br>

# MANUAL BOOK
# SMART SAFE WALKING PATH
### Panduan Penggunaan Sistem Penyeberangan Pejalan Kaki Cerdas Berbasis AIoT

<br>

**Disusun oleh:**
**Tim Capstone C-251-B 04**

| Nama | Program Studi |
|---|---|
| Muhammad Khaira Rahmadya Nauval (Ketua) | Teknologi Informasi |
| Ameliana Hardianti Utari | Teknologi Informasi |
| Deona Gracia Putri | Teknik Biomedis |
| Nathania Ratnadewi | Teknologi Informasi |

**Dosen Pembimbing:**
Dr. M. Aidiel Rachman Putra, S.Kom., M.Kom.

<br>

**FAKULTAS TEKNIK**
**UNIVERSITAS GADJAH MADA**
**YOGYAKARTA**
**2026**

</div>

---

> **Catatan penyusunan.** Seluruh uraian teknis dalam naskah ini disusun dari hasil audit kode sumber repositori proyek (branch `Amelia`, commit terakhir `859f761`, 27-10-2026, ditambah perubahan *working tree* yang belum di-commit). Setiap pernyataan teknis mencantumkan sumbernya dengan format `nama_file:fungsi()` atau `nama_file:baris`. Hal yang tidak dapat dibuktikan dari kode ditandai **[PERLU KONFIRMASI]**. Kredensial (SSID, kata sandi, URL RTSP, alamat IP) disamarkan dengan `***`.
>
> Singkatan sumber yang dipakai:
> - `main.cpp` = `mikon/ESP32-wroom32/src/main.cpp` (firmware utama node ESP32)
> - `platformio.ini` = `mikon/ESP32-wroom32/platformio.ini`
> - `mosquitto.conf` = `mikon/ESP32-wroom32/mosquitto.conf`
> - `testvid_fixed.py` = `comvis/test_finetune/testvid_fixed.py` (modul Computer Vision utama)
> - `kalibrasi.py` = `comvis/test_finetune/kalibrasi.py`
> - `bytetrack_fixed.yaml` = `comvis/test_finetune/bytetrack_fixed.yaml`

---

## DAFTAR ISI

- [I. Kata Pengantar](#i-kata-pengantar)
- [II. Latar Belakang](#ii-latar-belakang)
  - II.1 Permasalahan · II.2 Tujuan · II.3 Ruang Lingkup · II.4 Batasan Prototipe
- [III. Arsitektur Lengkap Sistem](#iii-arsitektur-lengkap-sistem)
  - III.1 Tiga Lapisan Sistem · III.2 Alur Data · III.3 Kondisi Fail-Safe · III.4 Tabel Lapisan–Teknologi–File Sumber
- [IV. Tentang Smart Safe Walking Path](#iv-tentang-smart-safe-walking-path)
  - IV.1 Fungsi Utama · IV.2 Persyaratan Perangkat Keras dan Perangkat Lunak
- [V. Penjelasan Sistem dan Cara Penggunaan](#v-penjelasan-sistem-dan-cara-penggunaan)
  - V.1 Instalasi · V.2 Konfigurasi · V.3 Pengoperasian · V.4 Mekanisme Kerja · V.5 Penanganan Gangguan · V.6 Dokumentasi Pengujian
- [VI. Kesimpulan](#vi-kesimpulan)
- [VII. Tim Pengembang](#vii-tim-pengembang)
- [VIII. Lampiran Source Code](#viii-lampiran-source-code)
  - VIII.1 Firmware ESP32 · VIII.2 Computer Vision · VIII.3 Arsip Pendukung

---

## I. KATA PENGANTAR

Puji syukur penulis panjatkan ke hadirat Tuhan Yang Maha Esa atas terselesaikannya *Manual Book* **Smart Safe Walking Path**, sebuah sistem penyeberangan pejalan kaki cerdas berbasis AIoT (*Artificial Intelligence of Things*). Dokumen ini disusun sebagai kelengkapan pengajuan Hak Kekayaan Intelektual (HKI) jenis **Program Komputer** dan sekaligus sebagai panduan bagi pengguna, teknisi, serta pengembang lanjutan dalam memasang, mengonfigurasi, mengoperasikan, dan merawat sistem.

Smart Safe Walking Path memadukan tiga komponen perangkat lunak utama: (1) modul *Computer Vision* yang mendeteksi, melacak, dan mengukur kecepatan serta kepadatan kendaraan dari kamera; (2) firmware *edge controller* pada dua mikrokontroler ESP32 yang menjalankan mesin keadaan (*finite state machine*) lampu penyeberangan, buzzer, *seven-segment*, dan penerangan jalan umum (PJU); serta (3) protokol komunikasi MQTT dan ESP-NOW yang menyinkronkan kedua sisi penyeberangan.

Penulis mengucapkan terima kasih kepada Dosen Pembimbing, Dr. M. Aidiel Rachman Putra, S.Kom., M.Kom., serta Departemen Teknik Elektro dan Teknologi Informasi, Fakultas Teknik, Universitas Gadjah Mada atas bimbingan dan fasilitas yang diberikan. Penulis menyadari dokumen ini masih memiliki kekurangan; butir yang masih memerlukan verifikasi telah ditandai secara eksplisit agar dapat dilengkapi.

Yogyakarta, 2026

Tim Capstone C-251-B 04

---

## II. LATAR BELAKANG

### II.1 Permasalahan

Penyeberangan pejalan kaki konvensional (zebra cross atau *pelican crossing* dengan durasi tetap) memiliki tiga permasalahan utama yang menjadi dasar pengembangan sistem ini:

1. **Pejalan kaki tidak terdeteksi.** Lampu penyeberangan konvensional tidak mengetahui keberadaan pejalan kaki kecuali melalui tombol, sehingga pejalan kaki yang tidak menekan tombol tidak terlayani. Sistem ini menambahkan deteksi otomatis melalui kombinasi sensor tekanan piezoelektrik dan sensor ultrasonik SRF05 (`main.cpp:pejalanKakiTerdeteksi()`, baris 1236–1254).
2. **Kendaraan yang melaju kencang tidak terdeteksi.** Penyeberangan konvensional tidak memperhitungkan kendaraan yang mendekat dengan kecepatan tinggi. Sistem ini mengukur kecepatan kendaraan dengan kamera dan menahan fase persiapan bila terdapat kendaraan berstatus NGEBUT (`testvid_fixed.py` baris 258, 298–304, 419–422; `main.cpp:tahanJikaNgebut()`, baris 487–512).
3. **Durasi penyeberangan selalu sama.** Durasi tetap tidak mempertimbangkan kondisi lalu lintas. Sistem ini menyesuaikan durasi *countdown* (15/20/25 detik) berdasarkan kategori kepadatan kendaraan (`testvid_fixed.py` baris 270–275 dan 427–437).

### II.2 Tujuan

1. Menyediakan pemicu penyeberangan ganda: tombol tekan **atau** deteksi pejalan kaki otomatis (piezo **dan** ultrasonik).
2. Mendeteksi kendaraan melaju kencang secara *real-time* dan menunda dimulainya penyeberangan selama kondisi tersebut berlangsung (dengan batas waktu).
3. Menentukan durasi penyeberangan secara adaptif berdasarkan kepadatan kendaraan.
4. Menyinkronkan dua tiang penyeberangan (dua sisi jalan) agar menampilkan fase dan hitungan mundur yang sama.
5. Tetap beroperasi (dengan durasi bawaan) apabila jaringan Wi-Fi, broker MQTT, atau modul Computer Vision tidak tersedia.
6. Menyalakan PJU selama penyeberangan hanya bila kondisi gelap, berdasarkan sensor cahaya LDR.

### II.3 Ruang Lingkup

Ruang lingkup program komputer yang didokumentasikan:

| Komponen | Cakupan | Sumber |
|---|---|---|
| Modul Computer Vision | Deteksi kendaraan (YOLO hasil *fine-tuning*), pelacakan (ByteTrack), estimasi kecepatan berbasis homografi + regresi, perhitungan kepadatan, publikasi MQTT, antarmuka visual | `testvid_fixed.py`, `kalibrasi.py`, `bytetrack_fixed.yaml` |
| Firmware node ESP32 | FSM lampu penyeberangan, pemicu tombol/sensor, kalibrasi sensor, buzzer, seven-segment via 74LS47, relay lampu & PJU, sinkronisasi dua node (MQTT + ESP-NOW), pencatatan log | `main.cpp`, `platformio.ini` |
| Infrastruktur komunikasi | Broker Mosquitto lokal | `mosquitto.conf` |
| Arsip pendukung | Firmware uji piezo (ESP32-C3), uji LDR+MQTT, uji seven-segment, versi firmware sebelumnya, skrip CV versi awal | lihat Bab VIII.3 |

### II.4 Batasan Prototipe

Batasan berikut diturunkan langsung dari kode:

1. **Satu arah lajur dipantau.** Frame kamera dipotong menjadi 50%–95% lebar (lajur kanan, arah mendekat) (`testvid_fixed.py` baris 324–335). Kepadatan dan kecepatan hanya dihitung untuk kendaraan di dalam jalur hasil kalibrasi (toleransi 0,15 lebar jalur) (`testvid_fixed.py` baris 263, 367–369).
2. **Kelas kendaraan terbatas** pada mobil, bus, motor, truk; model tidak memiliki kelas *person* (`testvid_fixed.py` baris 32–33, 344).
3. **Broker MQTT berjalan di laptop** yang sekaligus menjadi hotspot Wi-Fi; broker tanpa autentikasi (`mosquitto.conf`, `allow_anonymous true`).
4. **Durasi countdown dibatasi 5–99 detik** dari data CV (dua digit seven-segment) (`main.cpp` baris 131–133, 464–468).
5. **Penahanan NGEBUT dibatasi 15 detik** (`TAHAN_MAKS_MS`, `main.cpp` baris 195); setelah itu siklus tetap berlanjut (lihat catatan keselamatan V.4.3).
6. **Piezo tidak mendeteksi orang yang berdiri diam**, hanya perubahan tekanan (`mikon/ESP32-C3-piezo/docs/dokumentasi-laporan.md`, bagian 8 Batasan).
7. **Node B** pada konfigurasi build diberi komentar "belum terhubung ke traffic light, tanpa buzzer" (`platformio.ini` baris 35). **[PERLU KONFIRMASI]** kondisi perangkat keras node B pada prototipe akhir.
8. Versi pustaka Python tidak dipatok dalam berkas *requirements* (berkas tersebut tidak ada di repositori). **[PERLU KONFIRMASI]**

---

## III. ARSITEKTUR LENGKAP SISTEM

### III.1 Tiga Lapisan Sistem

```
┌──────────────────────────────────────────────────────────────────────────┐
│ LAPISAN 1 — COMPUTER VISION (laptop edge)                                │
│ Kamera IP (RTSP/RTSPS) atau file video                                   │
│   → FrameReader (thread, frame terbaru + PTS)                            │
│   → YOLO best_e50.pt + ByteTrack (bytetrack_fixed.yaml)                  │
│   → Homografi 4 titik (A–B = 13,5 m) → regresi posisi-waktu 1 s → km/jam │
│   → Status NGEBUT/AMAN (debounce) + Kepadatan (maks 3 s) → kategori/timer│
│   → publish MQTT "jalan/status" tiap 0,5 s                               │
└──────────────────────────────┬───────────────────────────────────────────┘
                               │ MQTT (Mosquitto, port 1883, di laptop)
┌──────────────────────────────▼───────────────────────────────────────────┐
│ LAPISAN 2 — EDGE CONTROL (2 × ESP32, firmware sama, NODE_ID A / B)       │
│ Core 0: taskJaringan  — Wi-Fi, MQTT (PubSubClient), ESP-NOW              │
│ Core 1: loop()        — FSM IDLE → PREPARING → TIMER → HIJAU → IDLE      │
│ Sinkronisasi A ⇄ B : MQTT "penyeberangan/sync" + ESP-NOW broadcast       │
└──────────────────────────────┬───────────────────────────────────────────┘
                               │ GPIO
┌──────────────────────────────▼───────────────────────────────────────────┐
│ LAPISAN 3 — PHYSICAL HARDWARE                                            │
│ Input : push button, piezo (ADC), SRF05 (TRIG/ECHO), LDR (DO)            │
│ Output: relay Merah/Kuning/Hijau/PJU, pilot, buzzer 5 V,                 │
│         2 × 74LS47 → seven-segment 2 digit                               │
└──────────────────────────────────────────────────────────────────────────┘
```

### III.2 Alur Data

1. **Kamera → CV.** `FrameReader._loop()` membaca frame terbaru (frame lama dibuang pada sumber *live*) dan menyertakan *timestamp* kamera (PTS); bila PTS tidak valid > 5 kali, beralih ke waktu frame diterima (`testvid_fixed.py` baris 107–185).
2. **CV → broker.** Setiap ≥ 0,5 detik, bila klien MQTT tersambung, CV mempublikasikan ke topik `jalan/status` payload JSON `{"kepadatan", "kategori", "status", "timer"}` (`testvid_fixed.py` baris 458–467).
3. **Broker → ESP32.** `mqttCallback()` menyimpan `timer` → `cvTimer`, `status == "NGEBUT"` → `cvNgebut`, dan waktu terima → `cvWaktuTerima` (`main.cpp` baris 679–689). Field `kepadatan` dan `kategori` tidak dipakai firmware.
4. **Sensor/tombol → FSM.** Pada fase IDLE, tombol (tepi turun ter-*debounce*) atau deteksi piezo+ultrasonik (tepi naik) memanggil `mulaiSiklusLokal()` (`main.cpp:loop()`, baris 416–420).
5. **Keputusan siklus.** `mulaiSiklusLokal()` membaca LDR sekali, memilih durasi dari CV (`durasiDariCV()`), membuat `idSiklus` acak, lalu mengirim pesan `START` (`main.cpp` baris 435–455).
6. **Node ⇄ node.** Setiap pesan status (`START`, `STATE`, `FASE`) dikirim lewat **dua jalur sekaligus**: ESP-NOW broadcast langsung dari `loop()` dan MQTT melalui antrean ke `taskJaringan` (`main.cpp:kirimState()`, baris 629–655).
7. **FSM → aktuator.** `updateSiklus()` menghitung fase dari posisi siklus; `updateLampu()`, `updateBuzzer()`, `tampilkanAngka()`, `terapkanPJU()` menggerakkan perangkat keras (`main.cpp` baris 563–583, 911–944, 1272–1285, 516–519).
8. **Pemantauan.** Firmware mempublikasikan log ke `penyeberangan/node/<id>/log`, status ke `.../status` (retained), LWT ke `.../online`, hasil kalibrasi ke `.../kalibrasi`, dan data sensor ke `.../sensor_live` (`main.cpp` baris 163–171, 756–785, 1137–1232).

### III.3 Kondisi Fail-Safe

| Kondisi gangguan | Perilaku sistem menurut kode | Sumber |
|---|---|---|
| CV mati / data `jalan/status` tidak diterima > 5 s | Data dianggap kedaluwarsa; durasi countdown memakai bawaan **15 s**; penahanan NGEBUT dilepas/tidak dilakukan | `main.cpp:cvSegar()`, `durasiDariCV()` baris 193, 457–468; `tahanJikaNgebut()` baris 500–510 |
| Data `timer` di luar 5–99 atau non-angka | Durasi bawaan 15 s | `main.cpp` baris 464–468, 685 |
| Broker MQTT tidak terjangkau | Coba ulang tiap 5 s; sinkronisasi tetap berjalan via ESP-NOW | `main.cpp:taskJaringan()` baris 869–879, konstanta 207 |
| Wi-Fi terputus | Status `OFFLINE`; radio dikunci pada kanal terakhir agar ESP-NOW tetap sampai; sambung ulang tiap 30 s (hanya saat IDLE) atau tiap 8 s bila node lain tidak terdengar > 5 s | `main.cpp:taskJaringan()` baris 846–866; konstanta 203–209 |
| Wi-Fi **dan** ESP-NOW tidak tersedia | Setiap node berjalan mandiri dengan siklus lokalnya | komentar `main.cpp` baris 32–34; logika `prosesPesanPeer()` |
| Tombol ditekan hampir bersamaan di kedua sisi | `idSiklus` terkecil yang dipakai kedua node | `main.cpp:prosesPesanPeer()` baris 617–622 |
| Laptop CV kehilangan RTSP | Sambung ulang otomatis tiap ±1 s; riwayat kecepatan direset (epoch baru) | `testvid_fixed.py:FrameReader._loop()` baris 135–144; 376–384 |
| Broker belum menyala saat CV dijalankan | `connect_async` terus mencoba; CV tetap berjalan, publikasi menunggu tersambung | `testvid_fixed.py` baris 69–73, 460 |

### III.4 Tabel Lapisan → Teknologi → File Sumber

| Lapisan | Teknologi | File sumber |
|---|---|---|
| Computer Vision | Python, OpenCV (`cv2`), NumPy, PyTorch, Ultralytics YOLO (model `best_e50.pt`), ByteTrack, paho-mqtt | `testvid_fixed.py`, `kalibrasi.py`, `bytetrack_fixed.yaml`, `best_e50.pt` |
| Komunikasi | MQTT (Mosquitto, port 1883), ESP-NOW (broadcast, kanal Wi-Fi sama) | `mosquitto.conf`; `main.cpp:taskJaringan()`, `kirimState()`, `mqttCallback()`, `espNowTerima()` |
| Edge Control | ESP32 (board `esp32doit-devkit-v1`), Arduino framework via PlatformIO, FreeRTOS (task core 0, antrean), PubSubClient, ArduinoJson, Preferences (NVS) | `main.cpp`, `platformio.ini` |
| Physical Hardware | Push button, piezoelektrik, SRF05, modul LDR (DO), modul relay, lampu merah/kuning/hijau, PJU, buzzer 5 V, 2 × IC 74LS47, seven-segment 2 digit | Peta pin `main.cpp` baris 89–121 |

---

## IV. TENTANG SMART SAFE WALKING PATH

### IV.1 Fungsi Utama

| No | Fungsi | Penjelasan singkat | Sumber |
|---|---|---|---|
| 1 | Pemicu ganda | Tombol **ATAU** (piezo **DAN** ultrasonik) memulai siklus saat IDLE | `main.cpp:loop()` 416–420; `pejalanKakiTerdeteksi()` 1236–1254 |
| 2 | Kalibrasi sensor otomatis | 3 s saat boot: baseline/noise piezo, jarak latar ultrasonik (median) | `main.cpp:kalibrasiSensor()` 1075–1142 |
| 3 | FSM penyeberangan | IDLE → PREPARING (6 s) → TIMER (N+1 s) → HIJAU (7 s) → IDLE | `main.cpp:updateSiklus()` 563–583; `gantiFase()` 521–560 |
| 4 | Penahanan saat NGEBUT | PREPARING ditahan selama CV melaporkan NGEBUT, maks 15 s | `main.cpp:tahanJikaNgebut()` 487–512 |
| 5 | Durasi adaptif | 15/20/25 s dari kategori kepadatan CV; bawaan 15 s | `testvid_fixed.py` 270–275, 432–437; `main.cpp:durasiDariCV()` 464–468 |
| 6 | Seven-segment | Hitung mundur 2 digit via dua IC 74LS47 (BCD); blank dengan kode 1111 | `main.cpp:tampilkanAngka()` 1272–1285; `matikanSevenSegment()` 1288–1295 |
| 7 | Buzzer | Panjang saat PREPARING; 1 beep/s saat sisa ≥ 4; 4 beep/s saat sisa ≤ 3 | `main.cpp:updateBuzzer()` 931–944 |
| 8 | PJU berbasis LDR | LDR dibaca sekali saat pemicu; PJU menyala pada TIMER & HIJAU bila gelap | `main.cpp:mulaiSiklusLokal()` 439–446; `terapkanPJU()` 516–519 |
| 9 | Sinkronisasi dua node | `idSiklus` + posisi siklus; koreksi drift > 200 ms; MQTT + ESP-NOW | `main.cpp:prosesPesanPeer()` 586–624 |
| 10 | Estimasi kecepatan | Homografi 4 titik + regresi kuadrat terkecil posisi-waktu jendela 1 s | `testvid_fixed.py:buat_homografi()` 225–236; `kecepatan_regresi()` 298–304 |
| 11 | Kepadatan kendaraan | Jumlah kendaraan di jalur; nilai maksimum dalam 3 s | `testvid_fixed.py` 427–437 |
| 12 | Pemantauan jarak jauh | Log, status, kalibrasi, sensor via MQTT; log Serial berstempel waktu | `main.cpp:catat()`, `kirimSensorLive()`, `publishMqtt()` |
| 13 | Uji relay saat boot | Tiap relay ON 1 s bergantian (MERAH→KUNING→HIJAU→PJU) | `main.cpp:tesRelay()` 1257–1270; `TES_RELAY_SAAT_BOOT` baris 219 |

### IV.2 Persyaratan Perangkat Keras dan Perangkat Lunak

#### IV.2.1 Perangkat Keras

| Komponen | Jumlah | Keterangan dari kode | Sumber |
|---|---|---|---|
| Mikrokontroler ESP32 (DOIT DevKit V1) | 2 | Satu per sisi penyeberangan (node A dan node B) | `platformio.ini` baris 17, 30–39 |
| Laptop edge | 1 | Menjalankan CV, broker Mosquitto, dan hotspot Wi-Fi 2,4 GHz; GPU CUDA opsional (tanpa GPU berjalan di CPU dengan `imgsz` 640) | `testvid_fixed.py` baris 78–86; `mosquitto.conf` komentar |
| Kamera IP | 1 | Sumber RTSP/RTSPS (URL di `rtsp_url.txt`) | `testvid_fixed.py` baris 92–104 |
| Push button | 1 per node | GPIO32, `INPUT_PULLUP`, ditekan = LOW | `main.cpp` baris 91, 333, 977 |
| Sensor piezoelektrik + pengkondisi sinyal | 1 per node | GPIO35 (ADC1_CH7), 12-bit, atenuasi 11 dB | `main.cpp` baris 98, 341–342 |
| Sensor ultrasonik SRF05 | 1 per node | TRIG GPIO23, ECHO GPIO5 via pembagi tegangan 5 V→3,3 V | `main.cpp` baris 95–100 |
| Modul LDR (keluaran digital DO) | 1 per node | GPIO34; `LDR_GELAP = HIGH` | `main.cpp` baris 92, 215 |
| Modul relay (aktif HIGH) | 4 kanal per node | Merah GPIO27, Kuning GPIO26, Hijau GPIO15, PJU GPIO2 | `main.cpp` baris 103–106, 126–127 |
| Lampu lalu lintas merah/kuning/hijau + PJU | 1 set per node | Dikendalikan relay | idem |
| Buzzer 5 V | 1 per node | GPIO13; OUTPUT+LOW = bunyi, INPUT = mati | `main.cpp` baris 109, 947–960 |
| IC dekoder BCD 74LS47 | 2 per node | Puluhan: GPIO19/16/17/18; Satuan: GPIO25/21/22/33 | `main.cpp` baris 111–121 |
| Seven-segment 2 digit | 1 per node | **[PERLU KONFIRMASI]** jenis (common anode untuk 74LS47) dan ukuran | — |
| Lampu pilot | 1 per node | GPIO4, HIGH selama TIMER. **[PERLU KONFIRMASI]** fungsi fisiknya | `main.cpp` baris 108, 533, 539 |
| Catu daya | — | **[PERLU KONFIRMASI]** spesifikasi | — |

#### IV.2.2 Perangkat Lunak dan Versi Pustaka

| Perangkat lunak / pustaka | Versi | Bukti | Status |
|---|---|---|---|
| PlatformIO, platform `espressif32` | tidak dipatok | `platformio.ini` baris 16 | **[PERLU KONFIRMASI]** versi platform & Arduino core yang dipakai |
| Framework | `arduino` | `platformio.ini` baris 18 | — |
| PubSubClient (knolleary) | `^2.8` (terpasang 2.8) | `platformio.ini` baris 25; `.pio/libdeps/node_a/PubSubClient/library.json` | Terverifikasi |
| ArduinoJson (bblanchon) | `^6.21.3` (terpasang 6.21.6) | `platformio.ini` baris 26; `.pio/libdeps/node_a/ArduinoJson/library.json` | Terverifikasi |
| TM1637 (avishorp, git) | tanpa versi | `platformio.ini` baris 27 | Dideklarasikan tetapi **tidak dipakai** oleh `main.cpp` |
| Python | 3.12.3 (dari `pyvenv.cfg` venv lokal) | `comvis/test_finetune/.venv/pyvenv.cfg` | **[PERLU KONFIRMASI]** — venv lokal kosong (hanya pip) |
| Ultralytics | 8.4.188 (komentar) | `testvid_fixed.py` baris 34, 349 | **[PERLU KONFIRMASI]** |
| PyTorch | contoh "2.12.0+cpu" pada komentar | `testvid_fixed.py` baris 76–77 | **[PERLU KONFIRMASI]** versi CUDA yang dipakai |
| paho-mqtt | 1.x atau ≥ 2.0 (keduanya didukung kode) | `testvid_fixed.py` baris 62–65 | **[PERLU KONFIRMASI]** versi terpasang |
| OpenCV (`cv2`), NumPy | tidak tercantum | `testvid_fixed.py` baris 3, 10 | **[PERLU KONFIRMASI]** |
| Mosquitto | tidak tercantum; path contoh `C:\Program Files\mosquitto\mosquitto.exe` | `mosquitto.conf` baris 3 | **[PERLU KONFIRMASI]** versi |
| Model YOLO | `best_e50.pt` (44.045.593 byte); komentar: yolo26m hasil *fine-tuning* dataset Roboflow, kelas 0 mobil, 1 bus, 2 motor, 3 truk | `testvid_fixed.py` baris 32–34, 81 | **[PERLU KONFIRMASI]** detail dataset & pelatihan |

---

## V. PENJELASAN SISTEM DAN CARA PENGGUNAAN

### V.1 Instalasi

#### V.1.1 Lingkungan Python (modul Computer Vision)

Repositori **tidak memiliki** `requirements.txt`. Daftar paket berikut diturunkan dari pernyataan `import` di `testvid_fixed.py` (baris 1–13); versi bertanda **[PERLU KONFIRMASI]**.

```bash
cd comvis/test_finetune
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install ultralytics==8.4.188 paho-mqtt opencv-python numpy   # versi selain ultralytics: [PERLU KONFIRMASI]
# PyTorch dengan CUDA dipasang sesuai GPU laptop (lihat pytorch.org)            [PERLU KONFIRMASI]
```

Berkas yang harus tersedia di folder `comvis/test_finetune/` (dicari relatif terhadap lokasi skrip, `testvid_fixed.py` baris 41):

| Berkas | Fungsi | Status di repo |
|---|---|---|
| `best_e50.pt` | Bobot model YOLO hasil *fine-tuning* (44,0 MB) | Ada |
| `bytetrack_fixed.yaml` | Konfigurasi pelacak ByteTrack | Ada |
| `rtsp_url.txt` | URL RTSP kamera (berisi kredensial; di-*ignore* git) | Tidak di-commit (sesuai `.gitignore`); contoh format di `rtsp_url.example.txt` |
| `kalibrasi.json` | Titik homografi hasil `kalibrasi.py` (opsional) | Tidak ada → skrip memakai titik bawaan |

#### V.1.2 Firmware ESP32 (PlatformIO)

1. Pasang Visual Studio Code + ekstensi PlatformIO (direkomendasikan oleh `.vscode/extensions.json`).
2. Buka folder `mikon/ESP32-wroom32/`.
3. Sesuaikan port unggah di `platformio.ini` (`upload_port`/`monitor_port`: node_a = `COM15`, node_b = `COM17` pada *working tree*; versi ter-commit node_b = `COM8`).
4. Unggah firmware ke dua node dengan `NODE_ID` berbeda (perintah dari komentar `platformio.ini` baris 12–13):

```bash
pio run -e node_a -t upload     # NODE_ID="A", ADA_BUZZER=1
pio run -e node_b -t upload     # NODE_ID="B", ADA_BUZZER=0
pio device monitor -e node_a    # 115200 baud, filter "time" (stempel jam PC)
```

> Catatan: makro `ADA_BUZZER` didefinisikan di `platformio.ini` tetapi tidak dirujuk oleh `main.cpp`; kedua node menjalankan logika buzzer yang sama. Jika `NODE_ID` kosong, ID diambil dari 6 digit terakhir MAC (`main.cpp` baris 43–45, 373–375).

#### V.1.3 Broker Mosquitto

1. Pasang Mosquitto di laptop **[PERLU KONFIRMASI versi]**.
2. Nyalakan *Mobile Hotspot* Windows (2,4 GHz) **terlebih dahulu** (`mosquitto.conf` baris 2).
3. Jalankan dari folder `mikon/ESP32-wroom32/` (`mosquitto.conf` baris 3):

```bat
"C:\Program Files\mosquitto\mosquitto.exe" -c mosquitto.conf -v
```

Konfigurasi `mosquitto.conf` membuka listener port 1883 pada `127.0.0.1` (untuk CV) dan pada IP laptop di jaringan hotspot (`***`, untuk ESP32), dengan `allow_anonymous true`.

### V.2 Konfigurasi

#### V.2.1 Sumber Video (RTSP)

- Isi `comvis/test_finetune/rtsp_url.txt` dengan satu baris URL, format sesuai `rtsp_url.example.txt`: `rtsps://***:***@***:***/***?enableSrtp`.
- Alternatif: berikan path file video sebagai argumen pertama (`testvid_fixed.py` baris 100–104).
- Skema yang dikenali sebagai sumber *live*: `rtsp://`, `rtsps://`, `http://`, `https://` (`testvid_fixed.py` baris 104).

#### V.2.2 Kalibrasi Homografi

Nilai bawaan (`testvid_fixed.py` baris 209–211):

| Parameter | Nilai |
|---|---|
| `KALIBRASI_TITIK` (A-kiri, A-kanan, B-kanan, B-kiri) | (673, 252), (805, 252), (974, 468), (681, 468) |
| `KALIBRASI_UKURAN_FRAME` | 1280 × 720 |
| `JARAK_KALIBRASI_METER` (A–B) | 13,5 m |

Komentar baris 206–207 menyatakan titik bawaan diambil dari frame kamera 20-10-2026. Bila kamera bergeser:

```bash
python kalibrasi.py            # frame dari RTSP
python kalibrasi.py video.mp4  # frame dari file video
```

Klik kiri menambah titik (urutan A-kiri, A-kanan, B-kanan, B-kiri), klik kanan membatalkan titik terakhir, `S`/`Enter` menyimpan, `Q`/`Esc` membatalkan; kemudian masukkan jarak nyata A–B (bawaan 13,5 m). Hasil tersimpan ke `kalibrasi.json` dan otomatis dipakai `testvid_fixed.py` (`kalibrasi.py` baris 13, 43–83; `testvid_fixed.py` baris 213–222).

#### V.2.3 Broker MQTT

| Sisi | Parameter | Nilai | Sumber |
|---|---|---|---|
| CV | `MQTT_BROKER` / `MQTT_PORT` | `***` / 1883 | `testvid_fixed.py` baris 48–49 |
| CV | `MQTT_TOPIC_PUB` | `jalan/status` | baris 50 |
| CV | `PUBLISH_INTERVAL_S` | 0,5 s | baris 51 |
| ESP32 | `MQTT_HOST` / `MQTT_PORT` | `***` / 1883 | `main.cpp` baris 51–52 |
| ESP32 | Topik subscribe | `penyeberangan/sync`, `jalan/status` | `main.cpp` baris 60–61, 780–781 |
| ESP32 | Keep-alive / socket timeout / TCP timeout | 5 s / 2 s / 1 s | `main.cpp` baris 805–809 |

#### V.2.4 Wi-Fi

`WIFI_SSID = "***"`, `WIFI_PASS = "***"` (`main.cpp` baris 49–50). Kredensial ditulis langsung di kode sumber; ubah sebelum flashing. Kanal Wi-Fi terakhir disimpan di NVS (`Preferences`, namespace `penyeberangan`, kunci `ch`); bila belum pernah tersambung dipakai kanal 1 (`main.cpp` baris 203, 789–790, 827–828).

#### V.2.5 Peta Pin (ESP32 DOIT DevKit V1)

| Fungsi | GPIO | Mode | Sumber |
|---|---|---|---|
| Push button | 32 | INPUT_PULLUP | `main.cpp` 91, 333 |
| LDR (DO) | 34 | INPUT | 92, 334 |
| Piezo (ADC1_CH7) | 35 | ADC 12-bit, 11 dB | 98, 341–342 |
| SRF05 TRIG | 23 | OUTPUT | 99, 337 |
| SRF05 ECHO | 5 | INPUT + interrupt CHANGE (via pembagi tegangan) | 100, 339–340 |
| Relay PJU | 2 | OUTPUT | 103 |
| Relay Kuning | 26 | OUTPUT | 104 |
| Relay Merah | 27 | OUTPUT | 105 |
| Relay Hijau | 15 | OUTPUT | 106 |
| Pilot | 4 | OUTPUT | 108 |
| Buzzer | 13 | OUTPUT LOW = bunyi / INPUT = mati | 109, 947–960 |
| 74LS47 #1 (puluhan) A/B/C/D | 19/16/17/18 | OUTPUT | 112–115 |
| 74LS47 #2 (satuan) A/B/C/D | 25/21/22/33 | OUTPUT | 118–121 |

#### V.2.6 Parameter yang Dapat Disetel

| Parameter | Nilai | Arti | Sumber |
|---|---|---|---|
| `RELAY_ON` / `RELAY_OFF` | HIGH / LOW | Tukar bila relay aktif-LOW | `main.cpp` 126–127 |
| `DURASI_TIMER_DEFAULT` | 15 s | Countdown bila CV tidak tersedia | 131 |
| `DURASI_TIMER_MIN/MAX` | 5 / 99 s | Rentang `timer` CV yang diterima | 132–133 |
| `DURASI_HIJAU_MS` | 7000 ms | Lama fase HIJAU | 134 |
| `KEDIP_KUNING_MS` | 500 ms | Periode setengah kedip kuning | 135 |
| `DEBOUNCE_MS` | 50 ms | Debounce tombol | 136 |
| `KALIBRASI_MS` | 3000 ms | Lama kalibrasi sensor saat boot | 141 |
| `PIEZO_DELTA_MIN` | 400 (ADC) | Ambang minimum di atas baseline | 146 |
| `PIEZO_FAKTOR_NOISE` / `PIEZO_FAKTOR_KALIB` | 5,0 / 1,5 | Pengali ambang adaptif | 147–148 |
| `PIEZO_HOLD_MS` | 1000 ms | Injakan "diingat" menunggu ultrasonik | 150 |
| `BATAS_JARAK_CM` / `MARGIN_LATAR_CM` | 150 / 20 cm | Batas deteksi ultrasonik | 155–156 |
| `ULTRA_KONFIRMASI` | 3 bacaan (× 100 ms) | Konfirmasi ultrasonik | 157 |
| `DURASI_PREPARING_MS` | 6000 ms | PREPARING (buzzer 5 s + diam 1 s) | 175 |
| `BUZZER_JEDA_PREP_MS` | 1000 ms | Diam sebelum countdown | 177 |
| `CV_KEDALUWARSA_MS` | 5000 ms | Batas umur data CV | 193 |
| `POS_TAHAN_MS` | 3500 ms | Posisi siklus saat ditahan | 194 |
| `TAHAN_MAKS_MS` | 15000 ms | Batas penahanan NGEBUT | 195 |
| `HEARTBEAT_AKTIF_MS` / `HEARTBEAT_IDLE_MS` | 500 / 2000 ms | Interval pesan STATE | 198–199 |
| `TOLERANSI_SYNC_MS` | 200 ms | Ambang koreksi drift | 200 |
| `LDR_GELAP` | HIGH | Level DO saat gelap | 215 |
| `TES_RELAY_SAAT_BOOT` | true | Uji relay saat boot | 219 |
| `SPEED_THRESHOLD_KMH` | 20 km/jam (*working tree*; versi ter-commit 40) | Ambang NGEBUT | `testvid_fixed.py` 258 |
| `PADAT_SEDANG_MIN` / `PADAT_PADAT_MIN` | 2 / 4 | Batas kategori | 270–271 |
| `TIMER_SEPI/SEDANG/PADAT` | 15 / 20 / 25 s | Durasi per kategori | 272–274 |
| `KEPADATAN_JENDELA_S` | 3,0 s | Jendela nilai maksimum | 275 |
| `NGEBUT_DEBOUNCE_FRAMES` | 8 | Ambang penghitung NGEBUT | 281 |

### V.3 Pengoperasian Langkah demi Langkah

| Langkah | Tindakan | Hasil yang diharapkan |
|---|---|---|
| 1 | Nyalakan Mobile Hotspot laptop (2,4 GHz) | Jaringan hotspot aktif (`mosquitto.conf` baris 2) |
| 2 | Jalankan Mosquitto: `mosquitto.exe -c mosquitto.conf -v` | Broker mendengarkan port 1883 di localhost dan IP hotspot |
| 3 | Nyalakan node A dan node B; **jangan menginjak piezo atau berdiri di depan ultrasonik** | Serial/MQTT log: `BOOT` → `RELAY` (tiap relay ON 1 s: MERAH, KUNING, HIJAU, PJU) → `KALIBRASI` 3 s → `Sistem siap -> IDLE` (`main.cpp:setup()` 390–400) |
| 4 | Amati log jaringan | `ESP-NOW Siap (channel n)`; `WIFI Terhubung, IP ***, channel n`; `MQTT Terhubung ke broker` (`main.cpp` 800, 829, 778) |
| 5 | Periksa hasil kalibrasi | Log `KALIBRASI Piezo: diam …, ambang …` dan `Ultra: latar … cm -> terdeteksi jika < … cm`; juga di topik `penyeberangan/node/<id>/kalibrasi` (retained) |
| 6 | Jalankan CV: `python testvid_fixed.py` (atau `python testvid_fixed.py video.mp4`) | Konsol: status GPU/CPU, `Memuat model best_e50.pt`, info FPS & resolusi, `[MQTT] Terhubung ke broker`; jendela "Smart Safe Walking Path - Edge Analytics" tampil |
| 7 | Verifikasi tampilan CV | Kotak kendaraan dengan label `ID:n kelas | xx km/h` (hijau = aman, merah + "NGEBUT!" = melebihi ambang), garis kalibrasi A/B, penggaris tiap 5 m, teks Kendaraan, Status, Countdown (kategori), status MQTT |
| 8 | Kondisi IDLE | Kedua node: lampu kuning berkedip (0,5 s ON/0,5 s OFF), merah/hijau mati, seven-segment kosong, PJU mati |
| 9 | Tekan tombol **atau** injak piezo sambil berdiri di depan ultrasonik | Log `SIKLUS BARU`, `TRIGGER`, `LDR`, `CV timer xx s` (atau `pakai default 15 s`); node lain log `SYNC Ikut siklus …` |
| 10 | Fase PREPARING (6 s) | Kuning tetap berkedip; buzzer berbunyi panjang 5 s lalu diam 1 s |
| 10a | Bila CV melaporkan NGEBUT saat PREPARING | Log `TAHAN Kendaraan NGEBUT -> PREPARING ditahan (maks 15 s)`; buzzer panjang berlanjut; dilepas saat AMAN/data hilang/15 s |
| 11 | Fase TIMER | Merah menyala, pilot ON, PJU ON bila gelap; seven-segment N → 0 (tiap 1 s); buzzer 1 beep/s, lalu 4 beep/s pada 3–0 |
| 12 | Fase HIJAU (7 s) | Hijau menyala, seven-segment kosong, buzzer diam |
| 13 | Kembali ke IDLE | PJU mati, kuning berkedip; log `IDLE : siklus selesai` |
| 14 | Menghentikan CV | Tekan `q` pada jendela CV; kecepatan maksimum tiap track dicetak, koneksi MQTT ditutup (`testvid_fixed.py` 531–548) |
| (opsional) | Tekan `SPASI` pada jendela CV | Simulasi countdown lokal di layar laptop saja; **tidak** memengaruhi ESP32 (`testvid_fixed.py` 287–288, 534–539) |

### V.4 Mekanisme Kerja

#### V.4.1 Mesin Keadaan (FSM)

Enum `FaseSistem { FASE_IDLE, FASE_PREP, FASE_TIMER, FASE_HIJAU }` dengan nama log `IDLE`, `PREPARING`, `TIMER`, `HIJAU` (`main.cpp` baris 280–282). Fase **tidak** disimpan sebagai transisi berbasis kejadian, melainkan dihitung ulang setiap iterasi dari **posisi siklus** `posisi = millis() − waktuMulaiSiklus` (`main.cpp:updateSiklus()` baris 563–583), dengan N = durasi countdown siklus berjalan:

| Posisi siklus | Fase |
|---|---|
| 0 ≤ posisi < 6000 ms (`MS_PREP`) | PREPARING |
| 6000 ≤ posisi < 6000 + (N+1)·1000 ms (`msTimer(N)`) | TIMER |
| `msTimer(N)` ≤ posisi < `msTimer(N)` + 7000 ms (`msSiklus(N)`) | HIJAU |
| posisi ≥ `msSiklus(N)` | kembali IDLE |

| State | Indikator lampu | Buzzer | Seven-segment | Durasi | Kondisi transisi keluar | Sumber |
|---|---|---|---|---|---|---|
| **IDLE** | Kuning berkedip 500 ms ON/500 ms OFF; merah, hijau, PJU, pilot mati | Diam | Blank (kode 1111) | Tak terbatas | Tombol (tepi turun, debounce 50 ms) **atau** tepi naik (piezo aktif ∧ ultrasonik aktif) → `mulaiSiklusLokal()`; **atau** pesan siklus aktif dari node lain → `aturSiklus()` | `main.cpp:loop()` 416–420; `updateLampu()` 911–924; `gantiFase()` 545–557; `prosesPesanPeer()` 594–602 |
| **PREPARING** | Kuning tetap berkedip; merah/hijau mati; PJU mati | Bunyi kontinu selama posisi < 5000 ms, diam 5000–6000 ms | Blank | 6 s (5 s buzzer + 1 s diam); dapat diperpanjang hingga +15 s oleh penahanan NGEBUT | posisi ≥ 6000 ms → TIMER | `updateBuzzer()` 933–934; `tahanJikaNgebut()` 487–512; `gantiFase()` 524–530 |
| **TIMER** (countdown) | Merah ON, pilot ON, PJU ON bila LDR gelap saat pemicu; kuning & hijau mati | Sisa ≥ 4: bunyi 500 ms/diam 500 ms; sisa ≤ 3: bunyi 125 ms/diam 125 ms (4 kali per detik) | N, N−1, …, 0 (tiap angka 1 s) | (N+1) s; N = 15/20/25 dari CV atau 15 bawaan | posisi ≥ `msTimer(N)` → HIJAU | `gantiFase()` 532–536; `updateSiklus()` 575–582; `updateBuzzer()` 935–942 |
| **HIJAU** | Hijau ON; merah, kuning mati; pilot OFF; PJU tetap seperti fase TIMER | Diam | Blank | 7 s | posisi ≥ `msSiklus(N)` → IDLE | `gantiFase()` 538–543; `updateLampu()` 921–923 |

Ringkasan durasi siklus total (tanpa penahanan): SEPI 6 + 16 + 7 = **29 s**; SEDANG 6 + 21 + 7 = **34 s**; PADAT 6 + 26 + 7 = **39 s**. Catatan: karena angka 0 juga ditampilkan selama 1 detik, durasi merah = N + 1 detik (`main.cpp:msTimer()` baris 185).

**[PERLU KONFIRMASI]** Kode hanya menamai lampu sebagai `LAMPU_MERAH`, `LAMPU_KUNING`, `LAMPU_HIJAU` tanpa menyebut apakah lampu ditujukan bagi kendaraan atau pejalan kaki; naskah ini mengikuti konsep (merah = kendaraan berhenti selama countdown).

#### V.4.2 Mekanisme Pemicu (Trigger)

Rumus yang diimplementasikan: **TRIGGER = PUSH_BUTTON ∨ (PIEZO_VALID ∧ ULTRASONIC_VALID)**, hanya dievaluasi saat `fase == FASE_IDLE` (`main.cpp:loop()` baris 416–420). Selain itu, node juga memasuki siklus bila menerima pesan siklus aktif dari node lain.

1. **Push button** — `tombolDitekan()` (`main.cpp` 964–980): perubahan bacaan mencatat waktu; bila stabil ≥ 50 ms dan berbeda dari status stabil, status diperbarui; mengembalikan `true` **sekali** pada tepi turun (ditekan = LOW). Menahan tombol tidak memicu berulang.
2. **Piezo** — `updatePiezo()` (`main.cpp` 1045–1070): ADC di-*sampling* setiap iterasi `loop()`, puncaknya dievaluasi tiap 10 ms. Injakan terdeteksi bila `puncak − baseline > ambangPiezo()`, dengan `ambangPiezo() = max(400, 5 × noise, 1,5 × lonjakan maks saat kalibrasi)` (`main.cpp` 1040–1042). Baseline dan noise hanya diperbarui dari sinyal diam (α = 0,01). `piezoAktif` bernilai benar selama 1000 ms setelah injakan.
3. **Ultrasonik SRF05** — `updateUltrasonik()` (`main.cpp` 1003–1037): trigger 10 µs tiap 100 ms; lebar pulsa ECHO diukur oleh interrupt `isrEcho()` (bukan `pulseIn`, agar loop tidak tertahan). Jarak = durasi × 0,0343 / 2; tanpa echo atau ≥ 30.000 µs dianggap 400 cm. `ultraDeteksi` benar bila jarak < `batasJarak` selama 3 bacaan berturut-turut, dengan `batasJarak = min(150, jarakLatar − 20)` cm dari kalibrasi.
4. **Kombinasi** — `pejalanKakiTerdeteksi()` (`main.cpp` 1236–1254) mengembalikan `true` hanya pada **tepi naik** `piezoAktif ∧ ultraDeteksi`, sehingga orang yang tetap berdiri tidak memicu siklus berulang. Kejadian yang lolos dicatat ke log `LOLOS` dan topik `.../sensor` (retained).
5. **Kalibrasi saat boot** — `kalibrasiSensor()` (`main.cpp` 1075–1142) selama 3 s menghitung baseline, rata-rata noise, dan lonjakan maksimum piezo, serta median jarak latar ultrasonik; peringatan dicetak bila ambang piezo > 4095 atau `batasJarak` < 10 cm.

Status: logika piezo + SRF05 **benar-benar masuk ke FSM** melalui `loop()` baris 419 (`else if (adaPejalan) mulaiSiklusLokal(...)`).

#### V.4.3 Penahanan Saat NGEBUT dan Catatan Keselamatan

`tahanJikaNgebut()` (`main.cpp` 487–512), dipanggil di awal `updateSiklus()`:

1. Hanya berlaku bila: belum `tahanSelesai`, fase = PREPARING, dan node ini adalah **pemilik siklus**.
2. Tidak melakukan apa pun sebelum posisi 3500 ms (`POS_TAHAN_MS`).
3. Bila posisi sudah ≥ 5000 ms (akhir buzzer panjang) tanpa pernah ditahan → tidak ada penahanan pada siklus ini.
4. Bila `cvSegar() && cvNgebut` dan lama penahanan < 15.000 ms → posisi siklus dikunci di 3500 ms (`waktuMulaiSiklus = sekarang − POS_TAHAN_MS`), buzzer panjang dan kedip kuning berlanjut. Node lain mengikuti melalui koreksi drift dari heartbeat pemilik.
5. Dilepas bila status AMAN, data CV kedaluwarsa (> 5 s), atau batas 15 s tercapai; log `TAHAN Dilepas setelah x s (batas waktu tercapai | jalan aman / data CV hilang)`. Setelah dilepas, siklus berlanjut dari posisi 3500 ms (sisa 1,5 s buzzer + 1 s diam) lalu masuk TIMER.

Panjang maksimum PREPARING ≈ 3,5 s + 15 s + 2,5 s ≈ 21 s.

> ⚠️ **CATATAN KESELAMATAN**
> 1. **Countdown tetap berjalan walaupun status masih NGEBUT.** Bila `TAHAN_MAKS_MS` (15 s) habis sementara CV masih melaporkan NGEBUT, cabang `else if (sedangTahan)` (`main.cpp` 507–510) melepas penahanan dengan keterangan "batas waktu tercapai", dan siklus masuk TIMER. Pejalan kaki dapat menerima sinyal menyeberang ketika kendaraan melaju kencang masih terdeteksi. Rekomendasi: tambahkan indikasi peringatan (mis. pola buzzer/lampu khusus), perpanjang penahanan selama NGEBUT, atau minta keputusan desain yang terdokumentasi. **[PERLU KONFIRMASI]** apakah perilaku ini disengaja.
> 2. **Jendela evaluasi sempit.** NGEBUT hanya diperiksa ketika posisi siklus berada pada 3,5–5,0 s PREPARING; kendaraan NGEBUT yang terdeteksi setelahnya (termasuk selama TIMER) tidak memengaruhi siklus.
> 3. **Hanya satu kali penahanan per siklus** (`tahanSelesai`).
> 4. **Kehilangan data CV = lepas penahanan.** Data CV yang kedaluwarsa > 5 s melepas penahanan (sifat *fail-open* terhadap deteksi kecepatan).
> 5. **Hanya node pemilik yang menahan.** Bila tautan antarnode putus selama penahanan, node pengikut melanjutkan ke TIMER sendiri sehingga kedua sisi dapat menampilkan sinyal berbeda.

#### V.4.4 Computer Vision: Kecepatan

| Aspek | Implementasi | Sumber |
|---|---|---|
| Model | `best_e50.pt`; `classes=[0,1,2,3]` (mobil, bus, motor, truk); `conf=0.12`, `iou=0.5`; `imgsz` 960 (GPU) / 640 (CPU); FP16 di GPU (`quantize=16`) | `testvid_fixed.py` 78–90, 340–351 |
| Pelacak | ByteTrack: `track_high_thresh` 0,25; `track_low_thresh` 0,10; `new_track_thresh` 0,25; `track_buffer` 60; `match_thresh` 0,8; `fuse_score: False` | `bytetrack_fixed.yaml` |
| ROI | Lebar 50%–95% frame, tinggi utuh | `testvid_fixed.py` 324–335 |
| Titik acuan | Titik bawah-tengah kotak (kontak ban) dalam koordinat frame asli | 361–364 |
| Homografi | `cv2.getPerspectiveTransform` dari 4 titik ke (0,0),(1,0),(1,L),(0,L), L = 13,5 m; sumbu Y = meter sepanjang jalan | `buat_homografi()` 225–236 |
| Penyaring jalur | Hanya `−0,15 ≤ X ≤ 1,15` yang diproses | 263, 367–369 |
| Riwayat | (timestamp kamera, Y meter) dalam jendela 1,0 s; titik dari kotak yang terpotong tepi bawah tidak dipakai | 260, 387–392 |
| Estimasi | Kemiringan regresi kuadrat terkecil |Δy/Δt| × 3,6 → km/jam; syarat ≥ 6 titik dan rentang ≥ 0,5 s | `kecepatan_regresi()` 298–304; 394–396 |
| Ambang | NGEBUT per kendaraan bila kecepatan **> 20** km/jam (*working tree*; versi ter-commit 40) | 258, 399 |
| Debounce status | Penghitung +2 per frame ada NGEBUT (maks 10), −1 bila tidak; status jalan NGEBUT bila penghitung ≥ 8 | 280–282, 420–422 |
| Laporan | Kecepatan maksimum tiap track dicetak saat track hilang > 3 s | 264, 452–456 |
| Waktu | PTS kamera; fallback waktu terima bila PTS tidak valid > 5 kali | 152–160 |

#### V.4.5 Computer Vision: Kepadatan

- **Area hitung**: seluruh kendaraan terlacak (memiliki ID) pada ROI yang posisi X-nya berada dalam jalur kalibrasi (±0,15); tidak ada batas sumbu Y (`testvid_fixed.py` 356–370).
- **Penghalusan**: `kepadatan_halus` = nilai **maksimum** jumlah kendaraan dalam 3,0 s terakhir (`testvid_fixed.py` 427–430).
- **Kategori** (`testvid_fixed.py` 432–437):

| Kategori | Jumlah kendaraan | `timer` (s) |
|---|---|---|
| SEPI | 0–1 | 15 |
| SEDANG | 2–3 | 20 |
| PADAT | ≥ 4 | 25 |

Status NGEBUT tidak mengubah `timer` (komentar `testvid_fixed.py` 267–269).

#### V.4.6 Komunikasi MQTT

| Topik | Arah | Payload | Retain | Interval | Sumber |
|---|---|---|---|---|---|
| `jalan/status` | CV → ESP32 | `{"kepadatan": int, "kategori": "SEPI|SEDANG|PADAT", "status": "AMAN|NGEBUT", "timer": 15|20|25}` | Tidak | ≥ 0,5 s (hanya saat tersambung) | `testvid_fixed.py` 460–467 |
| `penyeberangan/sync` | ESP32 ⇄ ESP32 | `{"src","evt","cyc","pos","fase","pju","dur","sisa"*}` (*`sisa` hanya saat TIMER) | Tidak | START; FASE; STATE tiap 0,5 s (siklus) / 2 s (IDLE) | `main.cpp:publishMqtt()` 756–774 |
| `penyeberangan/node/<id>/status` | ESP32 → monitor | sama dengan sync | Ya | sama | 773 |
| `penyeberangan/node/<id>/online` | ESP32 → monitor | `online` / LWT `offline` | Ya | saat sambung | 777–779 |
| `penyeberangan/node/<id>/log` | ESP32 → monitor | baris log `[A hh:mm:ss] TAG | pesan` | Tidak | per kejadian | 1158–1177 |
| `penyeberangan/node/<id>/kalibrasi` | ESP32 → monitor | ringkasan kalibrasi | Ya | sekali saat boot | 1138–1141 |
| `penyeberangan/node/<id>/sensor` | ESP32 → monitor | "LOLOS: piezo …, jarak …" | Ya | saat sensor memicu | 1250–1251 |
| `penyeberangan/node/<id>/sensor_live` | ESP32 → monitor | JSON piezo/ambang/jarak/echo | Tidak | 500 ms | 1195–1210 |

ESP32 hanya memakai field `timer` dan `status` dari `jalan/status`; nilai `timer` diambil **sekali saat pemicu** dan dikunci selama siklus (`main.cpp:mulaiSiklusLokal()` 448–453).

#### V.4.7 ESP-NOW dan Sinkronisasi Antarnode

- **Format paket ESP-NOW** (biner, `__attribute__((packed))`): `magic` (0x50594232, "PYB2"), `asal[16]`, `evt[8]`, `idSiklus` (uint32), `posisiMs` (uint32), `fase` (uint8), `pju` (uint8), `dur` (uint8) (`main.cpp` 237–250). Dikirim ke alamat broadcast `FF:FF:FF:FF:FF:FF`, tanpa enkripsi, kanal mengikuti radio (`mulaiEspNow()` 736–746).
- **Jenis pesan**: `START` (saat siklus dimulai), `STATE` (heartbeat), `FASE` (saat fase berubah) (`main.cpp` 227, 426, 454, 559).
- **Aturan penerimaan** (`prosesPesanPeer()` 586–624):
  1. Pesan dengan `idSiklus = 0` (node lain IDLE) diabaikan.
  2. Posisi dikompensasi waktu antrean: `posisi = posisiMs + (sekarang − stempel)`; bila sudah melewati akhir siklus, diabaikan.
  3. Node IDLE → ikut siklus tersebut (kecuali siklus yang baru saja selesai).
  4. Siklus sama → hanya pesan **pemilik siklus** yang menjadi acuan; pesan MQTT diabaikan bila ESP-NOW aktif (paket < 3 s lalu); koreksi bila selisih > 200 ms.
  5. `idSiklus` pengirim lebih kecil → node beralih ke siklus tersebut (konflik tombol hampir bersamaan).
- **ACK**: versi firmware saat ini **tidak memakai mekanisme ACK**. Sinkronisasi bersifat *best-effort* berbasis heartbeat berulang (pesan yang hilang disusul heartbeat berikutnya; komentar `main.cpp` 653). Riwayat git menunjukkan versi sebelumnya (commit `a866357`, 20-10-2026) memakai jabat tangan `START → ACK → COMMIT → ACK` dengan PREPARING 4 s; mekanisme tersebut sudah tidak ada di versi saat ini.
- **Wi-Fi putus**: `taskJaringan()` beralih ke `ST_OFFLINE`, memutus MQTT, mengunci kanal terakhir; ESP-NOW tetap dipakai. Sambung ulang: tiap 30 s bila node lain terdengar (hanya saat IDLE), tiap 8 s bila node lain senyap > 5 s (boleh saat siklus) (`main.cpp` 657–673, 824–867).
- **Pembagian core**: jaringan di core 0 (`xTaskCreatePinnedToCore`, stack 6144), logika lampu di `loop()` core 1; komunikasi antarcore via antrean `qKirim`, `qTerima`, `qLog`, `qLive`, `qLiveTeks` (`main.cpp` 252–264, 380–394).

#### V.4.8 PJU (Penerangan Jalan Umum)

- LDR (modul keluaran digital) dibaca **sekali** saat siklus dipicu oleh node pemilik; keputusan dikunci selama siklus dan dibagikan ke node lain melalui field `pju` (`main.cpp:mulaiSiklusLokal()` 436–446).
- PJU menyala **hanya** pada fase TIMER dan HIJAU bila keputusan = gelap; dimatikan saat IDLE (`terapkanPJU()` 516–519; `gantiFase()` 545–548).
- PJU tidak bergantung pada data kepadatan CV.
- **[PERLU KONFIRMASI]** apakah konsep menghendaki PJU menyala terus saat malam atau hanya selama penyeberangan (perilaku kode: hanya selama penyeberangan).

### V.5 Penanganan Gangguan (Troubleshooting)

| Gejala | Kemungkinan penyebab | Solusi | Dasar kode |
|---|---|---|---|
| CV: `[ERROR] Tidak ada sumber video…` | `rtsp_url.txt` tidak ada/kosong dan tanpa argumen | Isi `rtsp_url.txt` atau jalankan dengan path video | `testvid_fixed.py` 100–102 |
| CV: `[ERROR] Gagal membuka RTSP…` | Laptop tidak satu jaringan dengan kamera / URL salah | Periksa jaringan & URL | 191–193 |
| CV: `[WARNING] Sinyal RTSP terputus! Menyambung ulang...` berulang | Stream putus | Periksa kamera/jaringan; skrip menyambung ulang otomatis | 135–144 |
| CV: `[TIME] PTS stream tidak valid` | PTS kamera melompat | Kecepatan memakai waktu terima frame; akurasi dapat turun | 152–158 |
| CV: `PERINGATAN: torch … CPU!`, FPS rendah | PyTorch versi CPU | Pasang PyTorch versi CUDA | 83–86 |
| UI CV: `MQTT: belum tersambung` | Broker belum berjalan / IP salah | Jalankan Mosquitto; cek `MQTT_BROKER` | 69–73, 521 |
| Kecepatan tidak wajar | Kalibrasi tidak sesuai posisi kamera | Jalankan `kalibrasi.py`; cocokkan penggaris 5 m dengan patokan nyata | 208, 250–253 |
| Kendaraan tidak berkotak / ID sering berganti | Ambang tracker/konfigurasi | Pastikan `fuse_score: False`; cek GPU/`imgsz` | `bytetrack_fixed.yaml` |
| ESP32 log `MQTT Gagal terhubung … (rc=…)` | Broker mati, listener tidak di IP hotspot | Jalankan broker sesudah hotspot aktif | `main.cpp` 783; `mosquitto.conf` |
| ESP32 log `WIFI Gagal tersambung -> OFFLINE` | Hotspot mati / kredensial salah / bukan 2,4 GHz | Nyalakan hotspot 2,4 GHz; periksa SSID/kata sandi | 833–842 |
| Log `LINK … ESP-NOW belum ada paket dari node lain` | Kedua node berada di kanal berbeda / node lain mati | Sambungkan kedua node ke hotspot sekali agar kanal tersimpan; pastikan keduanya menyala | 199–209, 789–796, 894–900 |
| Node tidak sinkron / log `SYNC Koreksi drift` sering | Latensi tinggi atau paket hilang | Dekatkan node; pastikan ESP-NOW aktif (MQTT diabaikan selama ESP-NOW segar) | 604–615 |
| Kedua sisi menampilkan countdown berbeda | Tautan ESP-NOW & MQTT keduanya putus → node berjalan mandiri | Pulihkan Wi-Fi atau jarak ESP-NOW | 32–34 |
| Log `CV tidak ada data CV -> pakai default 15 s` | CV mati/terlambat > 5 s, atau broker putus | Periksa CV & MQTT; sistem tetap aman dengan 15 s | 449–451, 457–468 |
| Penyeberangan terpicu tanpa orang | Ambang terlalu rendah / kalibrasi saat ada orang | Reset node tanpa orang di area sensor; naikkan `PIEZO_DELTA_MIN`, `MARGIN_LATAR_CM`, `ULTRA_KONFIRMASI` | 141–157 |
| Sensor tidak pernah memicu | Ambang piezo > 4095 / ultrasonik terhalang saat kalibrasi / ECHO tidak terbaca | Lihat log `PERINGATAN`; cek `echo_us` = 0 di `sensor_live` (cek wiring/daya SRF05 & pembagi tegangan) | 1013–1015, 1134–1135, 1202–1208 |
| Relay menyala terbalik | Modul relay aktif-LOW | Tukar `RELAY_ON`/`RELAY_OFF` | 124–127 |
| PJU menyala saat terang | Polaritas DO LDR berbeda | Ubah `LDR_GELAP` menjadi LOW | 212–215 |
| Seven-segment menampilkan angka salah | Kabel BCD tertukar | Uji dengan `backup/main_test_7seg.cpp` | backup |
| Buzzer tidak mati | Pin buzzer tidak dilepas | Firmware mematikan dengan `pinMode(INPUT)`; cek rangkaian buzzer 5 V | 947–960 |
| Serial `FATAL: QUEUE GAGAL DIBUAT` | Memori heap tidak cukup | Reset node; kurangi ukuran antrean | 385–388 |

### V.6 Dokumentasi Pengujian

Repositori **tidak berisi log atau hasil uji** untuk skenario sistem terintegrasi (tabel hasil di `mikon/ESP32-C3-piezo/docs/dokumentasi-laporan.md` bagian 7 juga masih kosong). Kolom hasil diisi **[PERLU KONFIRMASI]**.

| No | Skenario | Prosedur | Hasil yang diharapkan (menurut kode) | Hasil aktual |
|---|---|---|---|---|
| 1 | Operasi normal (tombol, CV aktif, SEPI) | Tekan tombol node A saat 0–1 kendaraan | A & B: PREPARING 6 s → TIMER 15→0 (16 s) → HIJAU 7 s → IDLE | [PERLU KONFIRMASI] |
| 2 | Kategori SEDANG | Picu saat CV melaporkan 2–3 kendaraan | Countdown 20→0 | [PERLU KONFIRMASI] |
| 3 | Kategori PADAT | Picu saat CV melaporkan ≥ 4 kendaraan | Countdown 25→0 | [PERLU KONFIRMASI] |
| 4 | NGEBUT lalu AMAN | Picu saat kendaraan > 20 km/jam lewat | Log `TAHAN …`; buzzer panjang diperpanjang; dilepas saat AMAN | [PERLU KONFIRMASI] |
| 5 | NGEBUT terus-menerus | Status NGEBUT > 15 s | Dilepas "batas waktu tercapai", countdown berjalan | [PERLU KONFIRMASI] |
| 6 | CV mati | Hentikan `testvid_fixed.py`, tunggu > 5 s, picu | Log `pakai default 15 s` | [PERLU KONFIRMASI] |
| 7 | Wi-Fi putus | Matikan hotspot, picu node A | Node B ikut via ESP-NOW; log `WIFI Terputus -> sinkron lewat ESP-NOW saja` | [PERLU KONFIRMASI] |
| 8 | Wi-Fi pulih | Nyalakan hotspot kembali | Sambung ulang (30 s saat IDLE / 8 s bila node lain senyap) | [PERLU KONFIRMASI] |
| 9 | Broker mati, Wi-Fi hidup | Hentikan Mosquitto | Coba ulang MQTT tiap 5 s; sinkron via ESP-NOW | [PERLU KONFIRMASI] |
| 10 | Trigger tombol | Tekan & tahan tombol | Satu siklus saja | [PERLU KONFIRMASI] |
| 11 | Trigger sensor | Injak piezo + berdiri < batas jarak | Log `LOLOS`, siklus dimulai | [PERLU KONFIRMASI] |
| 12 | Sensor parsial | Hanya injak piezo / hanya berdiri | Tidak memicu | [PERLU KONFIRMASI] |
| 13 | Tombol bersamaan A & B | Tekan keduanya hampir bersamaan | Kedua node memakai `idSiklus` terkecil | [PERLU KONFIRMASI] |
| 14 | PJU gelap/terang | Tutup LDR saat pemicu / kondisi terang | PJU ON di TIMER & HIJAU / tetap OFF | [PERLU KONFIRMASI] |
| 15 | Akurasi kecepatan | Bandingkan dengan speedometer/radar | Selisih km/jam | [PERLU KONFIRMASI] |
| 16 | Akurasi kepadatan | Bandingkan hitung manual | Kategori sesuai | [PERLU KONFIRMASI] |
| 17 | Node B tidak terdengar > 5 s | Matikan node B | Node A tetap jalan mandiri; retry Wi-Fi 8 s | [PERLU KONFIRMASI] |

---

## VI. KESIMPULAN

1. Smart Safe Walking Path telah diimplementasikan sebagai program komputer tiga lapis: modul Computer Vision (`testvid_fixed.py`), firmware edge controller dua node ESP32 (`main.cpp`), dan infrastruktur komunikasi MQTT + ESP-NOW.
2. Pemicu ganda (tombol ∨ (piezo ∧ ultrasonik)), FSM IDLE–PREPARING–TIMER–HIJAU, durasi adaptif 15/20/25 s, homografi 4 titik dengan jarak acuan 13,5 m, regresi posisi-waktu jendela 1 s, serta publikasi `jalan/status` tiap 0,5 s telah sesuai dengan konsep 27 Oktober 2026.
3. Sistem memiliki mekanisme *fail-safe*: durasi bawaan 15 s bila data CV tidak tersedia, sinkronisasi paralel MQTT dan ESP-NOW, serta operasi mandiri tiap node bila kedua jalur komunikasi gagal.
4. Terdapat perbedaan terhadap konsep yang perlu ditindaklanjuti, terutama: ambang 20 km/jam belum di-commit (versi ter-commit 40 km/jam); ESP-NOW berjalan paralel (bukan sekadar *fallback*); dan countdown tetap berjalan bila batas penahanan 15 s habis walau status masih NGEBUT (risiko keselamatan).
5. Pengujian terintegrasi belum terdokumentasi di repositori; Bab V.6 menyediakan kerangka uji yang perlu dilengkapi.

---

## VII. TIM PENGEMBANG

| No | Nama | Program Studi | Peran |
|---|---|---|---|
| 1 | Muhammad Khaira Rahmadya Nauval | Teknologi Informasi | Ketua tim — [PERLU KONFIRMASI peran teknis] |
| 2 | Ameliana Hardianti Utari | Teknologi Informasi | [PERLU KONFIRMASI peran] |
| 3 | Deona Gracia Putri | Teknik Biomedis | [PERLU KONFIRMASI peran] |
| 4 | Nathania Ratnadewi | Teknologi Informasi | [PERLU KONFIRMASI peran] |

Dosen Pembimbing: Dr. M. Aidiel Rachman Putra, S.Kom., M.Kom.

> Catatan: riwayat git mencatat dua akun penulis commit, `amelianahardianti` dan `nathaniaaa`. Pemetaan akun ke anggota tim dan pembagian peran tidak dapat dipastikan dari kode. **[PERLU KONFIRMASI]**

---

## VIII. LAMPIRAN SOURCE CODE

Cuplikan berikut disalin dari kode sumber (kredensial disamarkan `***`). Nomor baris merujuk pada berkas di *working tree* saat audit (03-11-2026).

### VIII.1 Firmware ESP32 (`mikon/ESP32-wroom32/src/main.cpp`)

**VIII.1.1 Konfigurasi jaringan dan topik — baris 47–61** (kredensial disamarkan)

```cpp
// ================= KONFIGURASI WIFI & MQTT ================= //
const char* WIFI_SSID = "***";
const char* WIFI_PASS = "***";
const char* MQTT_HOST = "***";    // IP laptop (Mosquitto)
const uint16_t MQTT_PORT = 1883;
...
const char* TOPIC_SYNC = "penyeberangan/sync";
const char* TOPIC_CV   = "jalan/status";
```
Penjelasan: node tersambung ke hotspot laptop, berlangganan topik sinkronisasi dan topik hasil CV.

**VIII.1.2 Konstanta waktu siklus — baris 131–136, 175–186, 193–195**

```cpp
const int DURASI_TIMER_DEFAULT = 15;            // Hitung mundur 15 -> 0 (detik)
const int DURASI_TIMER_MIN = 5;                 // rentang timer CV yang diterima (7-segment 2 digit)
const int DURASI_TIMER_MAX = 99;
const unsigned long DURASI_HIJAU_MS = 7000;     // Hijau nyala 7 detik setelah countdown
const unsigned long KEDIP_KUNING_MS = 500;      // Kuning ON 0,5 s / OFF 0,5 s
const unsigned long DEBOUNCE_MS = 50;           // Debounce tombol
...
const unsigned long DURASI_PREPARING_MS = 6000;
const unsigned long BUZZER_JEDA_PREP_MS = 1000;
...
const unsigned long MS_PREP = DURASI_PREPARING_MS;
unsigned long msTimer(int n)  { return MS_PREP + (n + 1) * 1000UL; }
unsigned long msSiklus(int n) { return msTimer(n) + DURASI_HIJAU_MS; }
...
const unsigned long CV_KEDALUWARSA_MS = 5000;   // tidak ada data CV selama ini -> pakai default
const unsigned long POS_TAHAN_MS      = 3500;   // posisi siklus saat ditahan
const unsigned long TAHAN_MAKS_MS     = 15000;  // batas penahanan
```
Penjelasan: seluruh fase diturunkan dari posisi siklus; `msTimer()` dan `msSiklus()` menentukan batas TIMER dan HIJAU.

**VIII.1.3 Pemicu di loop utama — baris 404–430**

```cpp
void loop() {
  bool ditekan = tombolDitekan(); // dibaca tiap loop agar debounce tetap akurat
  bool adaPejalan = pejalanKakiTerdeteksi(millis()); // sampling piezo secepat mungkin

  // Pesan dari node lain
  PesanSync masuk;
  while (xQueueReceive(qTerima, &masuk, 0) == pdTRUE) {
    prosesPesanPeer(masuk);
  }

  unsigned long sekarang = millis();

  // Tombol / sensor hanya memulai siklus saat IDLE
  if (fase == FASE_IDLE) {
    if (ditekan) mulaiSiklusLokal(sekarang, "Push button ditekan");
    else if (adaPejalan) mulaiSiklusLokal(sekarang, "Pejalan kaki terdeteksi (piezo + ultrasonik)");
  }

  updateSiklus(sekarang);
  sedangSiklus = (idSiklus != 0);

  unsigned long intervalHB = idSiklus ? HEARTBEAT_AKTIF_MS : HEARTBEAT_IDLE_MS;
  if (sekarang - waktuHeartbeat >= intervalHB) kirimState("STATE", sekarang);

  updateBuzzer(sekarang);
  updateLampu(sekarang);
}
```
Penjelasan: implementasi TRIGGER = tombol ∨ (piezo ∧ ultrasonik), hanya pada IDLE.

**VIII.1.4 Pemilihan durasi dari CV — baris 457–468**

```cpp
bool cvSegar() {
  unsigned long t = cvWaktuTerima;
  return t != 0 && millis() - t < CV_KEDALUWARSA_MS;
}

int durasiDariCV() {
  int t = cvTimer;
  if (cvSegar() && t >= DURASI_TIMER_MIN && t <= DURASI_TIMER_MAX) return t;
  return DURASI_TIMER_DEFAULT;
}
```
Penjelasan: durasi dari CV hanya dipakai bila data < 5 s dan dalam rentang 5–99; selain itu 15 s.

**VIII.1.5 Penahanan NGEBUT — baris 487–512**

```cpp
void tahanJikaNgebut(unsigned long sekarang) {
  if (tahanSelesai || fase != FASE_PREP || strcmp(pemilikSiklus, idNode) != 0) return;

  unsigned long posisi = sekarang - waktuMulaiSiklus;
  if (posisi < POS_TAHAN_MS) return;

  bool sedangTahan = (waktuTahanMulai != 0);
  // Lewat bagian buzzer panjang tanpa pernah ditahan -> tidak ada penahanan di siklus ini
  if (!sedangTahan && posisi >= MS_PREP - BUZZER_JEDA_PREP_MS) {
    tahanSelesai = true;
    return;
  }

  bool perlu = cvSegar() && cvNgebut;
  if (perlu && (!sedangTahan || sekarang - waktuTahanMulai < TAHAN_MAKS_MS)) {
    if (!sedangTahan) {
      waktuTahanMulai = sekarang;
      catat("TAHAN", "Kendaraan NGEBUT -> PREPARING ditahan (maks %lu s)", TAHAN_MAKS_MS / 1000);
    }
    waktuMulaiSiklus = sekarang - POS_TAHAN_MS;
  } else if (sedangTahan) {
    tahanSelesai = true;
    catat("TAHAN", "Dilepas setelah %.1f s (%s)", (sekarang - waktuTahanMulai) / 1000.0f,
         perlu ? "batas waktu tercapai" : "jalan aman / data CV hilang");
  }
}
```
Penjelasan: lihat V.4.3; cabang `else if (sedangTahan)` dengan `perlu == true` adalah kondisi countdown berjalan walau NGEBUT.

**VIII.1.6 Penentuan fase dari posisi siklus — baris 563–583**

```cpp
void updateSiklus(unsigned long sekarang) {
  if (idSiklus == 0) return;

  tahanJikaNgebut(sekarang);

  unsigned long posisi = sekarang - waktuMulaiSiklus;
  FaseSistem target = (posisi < MS_PREP)            ? FASE_PREP
                    : (posisi < msTimer(durTimer))  ? FASE_TIMER
                    : (posisi < msSiklus(durTimer)) ? FASE_HIJAU
                    : FASE_IDLE;
  if (target != fase) gantiFase(target, sekarang);

  if (fase == FASE_TIMER) {
    int angka = durTimer - (int)((posisi - MS_PREP) / 1000);
    if (angka != angkaTampil) {
      angkaTampil = angka;
      tampilkanAngka(angka);
      catat("COUNTDOWN", "%2d", angka);
    }
  }
}
```

**VIII.1.7 Sinkronisasi antarnode — baris 586–624**

```cpp
void prosesPesanPeer(const PesanSync& p) {
  if (p.idSiklus == 0) return; // node lain IDLE: tidak memaksa apa pun

  unsigned long sekarang = millis();
  uint32_t posisi = p.posisiMs + (sekarang - p.stempel);
  int durPeer = (p.dur >= 1 && p.dur <= 99) ? p.dur : DURASI_TIMER_DEFAULT;
  if (posisi >= msSiklus(durPeer)) return; // siklus node lain sudah selesai

  if (idSiklus == 0) {
    if (p.idSiklus == idSiklusSelesai) return;
    ...
    aturSiklus(p.idSiklus, p.asal, p.pju, durPeer, posisi, sekarang);

  } else if (p.idSiklus == idSiklus) {
    if (strcmp(p.asal, pemilikSiklus) != 0) return;
    if (p.jalur == JALUR_MQTT && sekarang - waktuNowTerakhir < ESPNOW_SEGAR_MS) return;

    long selisih = (long)(sekarang - waktuMulaiSiklus) - (long)posisi;
    if (labs(selisih) > TOLERANSI_SYNC_MS) {
      catat("SYNC", "Koreksi drift %ld ms", selisih);
      waktuMulaiSiklus = sekarang - posisi;
      updateSiklus(sekarang);
    }

  } else if (p.idSiklus < idSiklus) {
    ...
    aturSiklus(p.idSiklus, p.asal, p.pju, durPeer, posisi, sekarang);
  }
}
```
(baris log `catat(...)` dipersingkat dengan `...`)

**VIII.1.8 Penerimaan data CV via MQTT — baris 679–689**

```cpp
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  StaticJsonDocument<256> doc;
  if (deserializeJson(doc, payload, length)) return;

  // Hasil CV dari laptop: hanya disimpan, loop() yang memakainya saat trigger
  if (strcmp(topic, TOPIC_CV) == 0) {
    cvTimer = doc["timer"] | 0;   // "HOLD"/non-angka dari CV versi lama -> 0 -> default
    cvNgebut = strcmp(doc["status"] | "", "NGEBUT") == 0;
    cvWaktuTerima = millis();
    return;
  }
  ...
}
```

**VIII.1.9 Lampu dan buzzer — baris 911–944**

```cpp
void updateLampu(unsigned long sekarang) {
  if (fase == FASE_IDLE || fase == FASE_PREP) {
    if (sekarang - waktuKedipTerakhir >= KEDIP_KUNING_MS) {
      statusLampuKuning = !statusLampuKuning;
      waktuKedipTerakhir = sekarang;
    }
  } else {
    statusLampuKuning = false;
  }

  digitalWrite(LAMPU_MERAH,  fase == FASE_TIMER ? RELAY_ON : RELAY_OFF);
  digitalWrite(LAMPU_HIJAU,  fase == FASE_HIJAU ? RELAY_ON : RELAY_OFF);
  digitalWrite(LAMPU_KUNING, statusLampuKuning  ? RELAY_ON : RELAY_OFF);
}

void updateBuzzer(unsigned long sekarang) {
  bool bunyi = false;
  if (fase == FASE_PREP) {
    bunyi = (sekarang - waktuMulaiSiklus) < (MS_PREP - BUZZER_JEDA_PREP_MS);
  } else if (fase == FASE_TIMER) {
    unsigned long posisi = (sekarang - waktuMulaiSiklus - MS_PREP) % 1000; // 0-999 ms di detik ini
    if (angkaTampil >= 4) {
      bunyi = (posisi < 500);
    } else {
      bunyi = (posisi % 250) < 125;
    }
  }
  setBuzzer(bunyi);
}
```

**VIII.1.10 Deteksi pejalan kaki — baris 1236–1254**

```cpp
bool pejalanKakiTerdeteksi(unsigned long sekarang) {
  static bool sebelumnya = false;

  updatePiezo(sekarang);
  updateUltrasonik(sekarang);
  kirimSensorLive(sekarang);

  bool deteksi = piezoAktif && ultraDeteksi;
  bool tepiNaik = deteksi && !sebelumnya;
  sebelumnya = deteksi;
  ...
  return tepiNaik;
}
```

**VIII.1.11 Seven-segment via 74LS47 — baris 1272–1295**

```cpp
void tampilkanAngka(int angka) {
  int puluhan = angka / 10;
  int satuan  = angka % 10;

  digitalWrite(DEC1_A, bitRead(puluhan, 0));
  digitalWrite(DEC1_B, bitRead(puluhan, 1));
  digitalWrite(DEC1_C, bitRead(puluhan, 2));
  digitalWrite(DEC1_D, bitRead(puluhan, 3));

  digitalWrite(DEC2_A, bitRead(satuan, 0));
  digitalWrite(DEC2_B, bitRead(satuan, 1));
  digitalWrite(DEC2_C, bitRead(satuan, 2));
  digitalWrite(DEC2_D, bitRead(satuan, 3));
}

void matikanSevenSegment() {
  // Kirim sinyal biner 1111 (Angka 15) agar IC 74LS47 melakukan "BLANK"
  ...
}
```

**VIII.1.12 Konfigurasi build — `mikon/ESP32-wroom32/platformio.ini` baris 15–39**

```ini
[env]
platform = espressif32
board = esp32doit-devkit-v1
framework = arduino
monitor_speed = 115200
monitor_filters = time
lib_deps =
    knolleary/PubSubClient @ ^2.8
    bblanchon/ArduinoJson @ ^6.21.3
    https://github.com/avishorp/TM1637.git

[env:node_a]
upload_port = COM15
monitor_port = COM15
build_flags = -D NODE_ID=\"A\" -D ADA_BUZZER=1

[env:node_b]
upload_port = COM17
monitor_port = COM17
build_flags = -D NODE_ID=\"B\" -D ADA_BUZZER=0
```

### VIII.2 Computer Vision (`comvis/test_finetune/testvid_fixed.py`)

**VIII.2.1 Konfigurasi MQTT — baris 48–51**

```python
MQTT_BROKER = "***"
MQTT_PORT   = 1883
MQTT_TOPIC_PUB = "jalan/status"
PUBLISH_INTERVAL_S = 0.5  # ESP hanya butuh data terbaru, tidak perlu tiap frame
```

**VIII.2.2 Kalibrasi dan homografi — baris 209–236**

```python
KALIBRASI_TITIK        = [(673, 252), (805, 252), (974, 468), (681, 468)]
KALIBRASI_UKURAN_FRAME = (1280, 720)
JARAK_KALIBRASI_METER  = 13.5
...
def buat_homografi(w, h):
    sx, sy = w / KALIBRASI_UKURAN_FRAME[0], h / KALIBRASI_UKURAN_FRAME[1]
    src = np.float32([(x * sx, y * sy) for x, y in KALIBRASI_TITIK])
    L   = JARAK_KALIBRASI_METER
    dst = np.float32([(0, 0), (1, 0), (1, L), (0, L)])
    return cv2.getPerspectiveTransform(src, dst)
```
Penjelasan: titik piksel dipetakan ke koordinat jalan; sumbu Y dalam meter sepanjang jalan.

**VIII.2.3 Parameter kecepatan dan kepadatan — baris 258–275**

```python
SPEED_THRESHOLD_KMH = 20

JENDELA_S        = 1.0
MIN_DURASI_S     = 0.5
MIN_TITIK        = 6
BATAS_LUAR_JALUR = 0.15
HAPUS_TRACK_S    = 3.0
...
PADAT_SEDANG_MIN    = 2    # kendaraan >= 2  → SEDANG   (0-1 = SEPI)
PADAT_PADAT_MIN     = 4    # kendaraan >= 4  → PADAT
TIMER_SEPI          = 15   # detik
TIMER_SEDANG        = 20
TIMER_PADAT         = 25
KEPADATAN_JENDELA_S = 3.0
```
(komentar sebaris dipersingkat; nilai 20 berasal dari *working tree* yang belum di-commit)

**VIII.2.4 Regresi kecepatan — baris 298–304**

```python
def kecepatan_regresi(riwayat):
    t = np.array([p[0] for p in riwayat])
    y = np.array([p[1] for p in riwayat])
    t = t - t.mean()
    return abs(float((t * (y - y.mean())).sum() / (t * t).sum())) * 3.6
```

**VIII.2.5 Debounce NGEBUT dan keputusan countdown — baris 420–437**

```python
ngebut_counter = min(ngebut_counter + 2, NGEBUT_DEBOUNCE_FRAMES + 2) if ada_ngebut \
                 else max(ngebut_counter - 1, 0)
status_jalan   = "NGEBUT" if ngebut_counter >= NGEBUT_DEBOUNCE_FRAMES else "AMAN"

riwayat_padat.append((now, kepadatan))
while riwayat_padat and now - riwayat_padat[0][0] > KEPADATAN_JENDELA_S:
    riwayat_padat.popleft()
kepadatan_halus = max(k for _, k in riwayat_padat)

if kepadatan_halus >= PADAT_PADAT_MIN:
    kategori, target_timer = "PADAT", TIMER_PADAT
elif kepadatan_halus >= PADAT_SEDANG_MIN:
    kategori, target_timer = "SEDANG", TIMER_SEDANG
else:
    kategori, target_timer = "SEPI", TIMER_SEPI
```

**VIII.2.6 Publikasi MQTT — baris 460–467**

```python
if client.is_connected() and now - terakhir_publish >= PUBLISH_INTERVAL_S:
    terakhir_publish = now
    client.publish(MQTT_TOPIC_PUB, json.dumps({
        "kepadatan": kepadatan_halus,
        "kategori" : kategori,
        "status"   : status_jalan,
        "timer"    : target_timer
    }))
```

**VIII.2.7 Konfigurasi ByteTrack — `bytetrack_fixed.yaml`**

```yaml
tracker_type: bytetrack
track_high_thresh: 0.25
track_low_thresh: 0.10
new_track_thresh: 0.25
track_buffer: 60
match_thresh: 0.8
fuse_score: False
```

### VIII.3 Arsip Pendukung

Berkas berikut ada di repositori tetapi **bukan** bagian jalur eksekusi sistem utama. **[PERLU KONFIRMASI]** apakah turut didaftarkan sebagai bagian ciptaan.

| Berkas | Isi / tujuan | Catatan |
|---|---|---|
| `mikon/ESP32-wroom32/backup/main_tahap1_logging.cpp` (848 baris) | Versi firmware sinkronisasi 2 node + log diagnostik; komentar kepala menyebut siklus IDLE → TIMER dengan pemicu push button atau pesan START | Arsip |
| `mikon/ESP32-wroom32/backup/main_tahap2_wifi.cpp` (931 baris) | Versi dengan pengelolaan sambung ulang Wi-Fi (hanya saat IDLE) | Arsip |
| `mikon/ESP32-wroom32/backup/main_test_7seg.cpp` (154 baris) | Uji perangkat keras seven-segment 2 × 74LS47 (9→0 per digit, lalu 99…00) | Alat uji |
| `mikon/ESP32-wroom32/backup/main_traffic_light.cpp` (131 baris) | Program lampu lalu lintas awal | Arsip |
| `mikon/ESP32-C3-piezo/src/main.cpp` (+ README, docs) | Firmware uji sensor piezo pada ESP32-C3 Super Mini: ADC GPIO0, 200 Hz, baseline EMA, ambang dengan histeresis, plot Teleplot; fungsi `calibrateBaseline()` baris 155, `handleCommand()` 184, `loop()` 260 | Alat uji/karakterisasi |
| `mikon/esp32_node_master/src/main.cpp` | Demo LDR + LED + MQTT (subscribe `jalan/status`) pada ESP32-C3 DevKitM-1; fungsi `callback()` 35, `reconnect()` 58, `bacaLDR()` 75 | Demo awal; memuat kredensial Wi-Fi dan IP broker tertulis di kode (disamarkan di sini) |
| `comvis/main.py`, `comvis/test_simulasi.py` | CV awal YOLOv8n/`best.pt` dengan garis virtual START/END, webcam | Versi awal |
| `comvis/test_video.py` | CV dengan video lokal, MQTT `localhost`, ambang 60 km/jam | Versi awal |
| `comvis/test_video2.py` | "Final Edge CV Module v6": metode garis virtual (jarak 7,5 m, ambang 40 km/jam), subscribe `jalan/trigger` | Versi sebelumnya |
| `comvis/test_ytcctv.py` | Uji stream CCTV YouTube (`yt_dlp`) + serial | Eksperimen |
| `comvis/video_source.py` | Pustaka sumber video file/RTSP dengan *reconnect backoff* (`open_source()`, `RTSPSource`, `FileSource`) | Dipakai `test_video2.py`, tidak dipakai `testvid_fixed.py` |
| `comvis/test_kamera.py` | Uji membuka kamera OpenCV | Alat uji |
| Model: `comvis/best.pt` (6.247.082 B), `comvis/yolov8n.pt` (6.549.796 B), `comvis/yolov8s.pt` (22.588.772 B), `comvis/test_finetune/best_e50.pt` (44.045.593 B) | Bobot model | Hanya `best_e50.pt` dipakai modul utama |
| Video: `comvis/aman.mp4` (26.424.833 B), `comvis/vid.mp4` (4.960.975 B) | Video uji | — |
