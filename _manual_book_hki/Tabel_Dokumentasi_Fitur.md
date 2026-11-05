# Tabel Dokumentasi Fitur — Smart Safe Walking Path

Sumber audit: branch `Amelia`, commit `859f761` (27-10-2026) + perubahan *working tree* yang belum di-commit (03-11-2026).
Singkatan: `main.cpp` = `mikon/ESP32-wroom32/src/main.cpp`; `testvid_fixed.py` = `comvis/test_finetune/testvid_fixed.py`.

Status: **Terimplementasi** · **Sebagian** · **Belum** · **PERLU KONFIRMASI**

| No | Fitur | Status | File & fungsi sumber | Catatan perbedaan dengan konsep (27-10-2026) |
|---|---|---|---|---|
| 1 | Pemicu push button (debounce 50 ms, tepi turun) | Terimplementasi | `main.cpp:tombolDitekan()` 964–980; `loop()` 418 | Sesuai. Menahan tombol tidak memicu berulang. |
| 2 | Pemicu sensor piezo ∧ ultrasonik | Terimplementasi | `main.cpp:pejalanKakiTerdeteksi()` 1236–1254; `updatePiezo()` 1045–1070; `updateUltrasonik()` 1003–1037; `loop()` 419 | Sesuai rumus TRIGGER. Dipicu pada tepi naik; piezo "diingat" 1 s; ultrasonik perlu 3 bacaan berturut-turut. |
| 3 | Kalibrasi sensor otomatis saat boot (3 s) | Terimplementasi | `main.cpp:kalibrasiSensor()` 1075–1142 | Tidak disebut di konsep (fitur tambahan). |
| 4 | Ambang piezo adaptif (maks 400; 5×noise; 1,5×lonjakan kalibrasi) | Terimplementasi | `main.cpp:ambangPiezo()` 1040–1042; konstanta 146–150 | Nilai 400 berasal dari commit "piezo 400 ambang"; validasi lapangan [PERLU KONFIRMASI]. |
| 5 | State IDLE — kuning berkedip | Terimplementasi | `main.cpp:updateLampu()` 911–924; `gantiFase()` 545–557 | Sesuai; periode 500 ms ON/500 ms OFF. |
| 6 | State PREPARING — buzzer panjang 5 s + diam 1 s | Terimplementasi | `main.cpp:updateBuzzer()` 933–934; konstanta 175–177 | Sesuai. Kuning tetap berkedip. Komentar kepala berkas masih menyebut "3 detik" (baris 17) — inkonsistensi dokumentasi. |
| 7 | Penahanan PREPARING saat NGEBUT (maks `TAHAN_MAKS_MS` = 15 s) | Sebagian | `main.cpp:tahanJikaNgebut()` 487–512 | Ada, tetapi: hanya dievaluasi pada posisi 3,5–5,0 s; hanya oleh node pemilik; sekali per siklus; dilepas bila data CV > 5 s; **countdown tetap berjalan saat batas habis walau masih NGEBUT**. |
| 8 | State TIMER/COUNTDOWN — merah + seven-segment | Terimplementasi | `main.cpp:updateSiklus()` 563–583; `gantiFase()` 532–536; `tampilkanAngka()` 1272–1285 | Sesuai; tampil N→0 sehingga merah menyala N+1 detik. Peruntukan lampu (kendaraan/pejalan kaki) [PERLU KONFIRMASI]. |
| 9 | Pola buzzer countdown (1 beep/s; 4 beep/s pada 3–0) | Terimplementasi | `main.cpp:updateBuzzer()` 935–942 | Tidak dirinci di konsep. Komentar menyebut "sisa 15-4" walau durasi bisa 20/25. |
| 10 | State HIJAU 7 s lalu IDLE | Terimplementasi | `main.cpp:gantiFase()` 538–543; `DURASI_HIJAU_MS` 134 | Sesuai. |
| 11 | Seven-segment 2 digit via 2 × 74LS47 (blank = 1111) | Terimplementasi | `main.cpp:tampilkanAngka()`, `matikanSevenSegment()`, `resetSevenSegment()` 1272–1303 | Sesuai. Pustaka TM1637 dideklarasikan di `platformio.ini` tetapi tidak dipakai. |
| 12 | Relay lampu merah/kuning/hijau/PJU (aktif HIGH) | Terimplementasi | `main.cpp` 102–106, 124–127, `updateLampu()` | — |
| 13 | Uji relay saat boot | Terimplementasi | `main.cpp:tesRelay()` 1257–1270; `TES_RELAY_SAAT_BOOT = true` 219 | Tidak di konsep; lampu merah & hijau menyala bergantian saat boot (lihat risiko di Ringkasan Audit). |
| 14 | Lampu pilot (GPIO4) selama TIMER | Terimplementasi | `main.cpp` 108, 533, 539, 546 | Fungsi fisik [PERLU KONFIRMASI]. |
| 15 | Durasi countdown dari kategori kepadatan (SEPI 15 / SEDANG 20 / PADAT 25) | Terimplementasi | `testvid_fixed.py` 270–275, 432–437; `main.cpp:durasiDariCV()` 464–468 | Sesuai. Durasi dikunci saat pemicu. |
| 16 | Kepadatan = nilai maksimum dalam jendela 3 s | Terimplementasi | `testvid_fixed.py` 427–430 | Sesuai. Area hitung = jalur kalibrasi ±0,15 lebar, tanpa batas sumbu Y. |
| 17 | Countdown bawaan saat CV tidak ada/kedaluwarsa (15 s) | Terimplementasi | `main.cpp:cvSegar()`, `durasiDariCV()` 457–468 | Sesuai. Batas kedaluwarsa 5 s. |
| 18 | Deteksi kendaraan YOLO (model `best_e50.pt`, 4 kelas) | Terimplementasi | `testvid_fixed.py` 78–90, 340–351 | Detail dataset/pelatihan [PERLU KONFIRMASI]. |
| 19 | Pelacakan ByteTrack | Terimplementasi | `testvid_fixed.py` 90, 343; `bytetrack_fixed.yaml` | Sesuai. |
| 20 | Homografi 4 titik, jarak A–B 13,5 m | Terimplementasi | `testvid_fixed.py:buat_homografi()` 209–236 | Sesuai. Dapat diganti via `kalibrasi.json` (berkas tidak ada di repo → titik bawaan). |
| 21 | Alat kalibrasi interaktif | Terimplementasi | `comvis/test_finetune/kalibrasi.py` | Tidak di konsep (fitur tambahan). |
| 22 | Estimasi kecepatan regresi posisi-waktu jendela 1 s | Terimplementasi | `testvid_fixed.py:kecepatan_regresi()` 298–304; 387–396 | Sesuai (jendela 1,0 s; min 6 titik & 0,5 s). |
| 23 | Ambang NGEBUT 20 km/jam | Sebagian | `testvid_fixed.py` 258, 399 | Nilai 20 hanya di *working tree* (belum di-commit; HEAD = 40). Perbandingan `>` 20 (tepat 20 km/jam tidak NGEBUT). Ditambah debounce penghitung ≥ 8. |
| 24 | Publikasi MQTT `jalan/status` tiap 0,5 s, payload {kepadatan, kategori, status, timer} | Terimplementasi | `testvid_fixed.py` 48–51, 458–467 | Sesuai. Hanya terkirim saat tersambung; non-retained. ESP32 hanya memakai `timer` & `status`. |
| 25 | Pembaca RTSP berthread + PTS + sambung ulang | Terimplementasi | `testvid_fixed.py:FrameReader` 107–185 | Tidak di konsep (fitur pendukung). |
| 26 | Dua node firmware sama dibedakan `NODE_ID` | Terimplementasi | `platformio.ini` env `node_a`/`node_b`; `main.cpp` 40–45, 372–378 | Sesuai. Flag `ADA_BUZZER` tidak dipakai kode. |
| 27 | Sinkronisasi dua node (idSiklus + posisi, koreksi drift > 200 ms, id terkecil menang) | Terimplementasi | `main.cpp:prosesPesanPeer()` 586–624; `kirimState()` 629–655 | Tidak memakai ACK (versi `a866357` dengan START/ACK/COMMIT sudah diganti). |
| 28 | ESP-NOW | Terimplementasi | `main.cpp:mulaiEspNow()` 736–746; `espNowTerima()` 707–734; `kirimState()` 640–651 | **Berbeda**: dikirim paralel dengan MQTT setiap saat (dan diutamakan untuk koreksi drift), bukan hanya *fallback*. |
| 29 | Manajemen Wi-Fi (timeout 10 s, retry 30 s/8 s, kunci kanal, simpan kanal NVS) | Terimplementasi | `main.cpp:taskJaringan()` 787–905; `kunciChannel()` 749–753 | Tidak dirinci di konsep. |
| 30 | MQTT di firmware (LWT, retained status, log, kalibrasi, sensor_live) | Terimplementasi | `main.cpp:hubungkanMQTT()` 776–785; `publishMqtt()` 756–774; `kirimSensorLive()` 1195–1232 | Fitur pemantauan tambahan. |
| 31 | PJU dikendalikan LDR, terpisah dari kepadatan | Sebagian | `main.cpp:mulaiSiklusLokal()` 439–446; `terapkanPJU()` 516–519 | LDR dibaca sekali saat pemicu; PJU hanya menyala di TIMER & HIJAU. Apakah konsep menghendaki PJU menyala terus saat malam [PERLU KONFIRMASI]. |
| 32 | Simulasi countdown lokal (tombol SPASI) di UI CV | Terimplementasi | `testvid_fixed.py` 287–291, 440–450, 534–539 | Hanya tampilan laptop; tidak memengaruhi ESP32. |
| 33 | Log terstruktur Serial + MQTT | Terimplementasi | `main.cpp:catat()`, `catatSerial()`, `tulisLog()`, `formatBaris()` 1156–1192 | — |
| 34 | Autentikasi/enkripsi MQTT & ESP-NOW | Belum | `mosquitto.conf` (`allow_anonymous true`); `main.cpp` 744 (`encrypt = false`) | Tidak di konsep; risiko keamanan. |
| 35 | Berkas `requirements.txt` / pematokan versi pustaka | Belum | — | Diperlukan untuk reprodusibilitas [PERLU KONFIRMASI versi]. |
| 36 | Log/hasil pengujian terintegrasi | Belum | — | Tidak ada di repositori. |
| 37 | Firmware uji piezo ESP32-C3 | Terimplementasi (arsip uji) | `mikon/ESP32-C3-piezo/src/main.cpp` | Bukan bagian sistem utama; tabel hasil uji di docs masih kosong. |
| 38 | Demo LDR + MQTT (`esp32_node_master`) | Terimplementasi (arsip demo) | `mikon/esp32_node_master/src/main.cpp` | Bukan bagian sistem utama. |
