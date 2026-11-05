# Rekomendasi Gambar dan Diagram — Manual Book Smart Safe Walking Path

Setiap gambar disertai nomor, caption usulan, penempatan bab, isi yang wajib terlihat, dan cara pembuatan. Seluruh tangkapan layar **wajib menyamarkan** SSID, kata sandi, URL RTSP, dan alamat IP (blur atau kotak hitam).

| No | Judul / caption usulan | Bab | Isi yang harus terlihat | Cara membuat |
|---|---|---|---|---|
| Gambar 1 | Logo Universitas Gadjah Mada | Halaman judul | Logo resmi UGM | Unduh dari sumber resmi UGM |
| Gambar 2 | Permasalahan penyeberangan konvensional | II.1 | Ilustrasi pejalan kaki tak terdeteksi, kendaraan melaju kencang, durasi tetap | Ilustrasi sederhana (draw.io/Canva) atau foto lokasi |
| Gambar 3 | Arsitektur tiga lapisan Smart Safe Walking Path | III.1 | Lapisan CV (kamera → YOLO → ByteTrack → homografi → MQTT), Edge Control (2 × ESP32, core 0/core 1), Physical Hardware (sensor & aktuator); panah MQTT dan ESP-NOW | draw.io / diagrams.net, berdasarkan diagram ASCII Bab III.1 |
| Gambar 4 | Diagram alur data end-to-end | III.2 | Kamera → `FrameReader` → `model.track` → `kecepatan_regresi` → `jalan/status` → `mqttCallback` → `durasiDariCV`/`tahanJikaNgebut` → relay/buzzer/7-seg | Flowchart draw.io; label nama fungsi sesuai kode |
| Gambar 5 | Kondisi fail-safe sistem | III.3 | Cabang: CV mati → default 15 s; Wi-Fi putus → ESP-NOW; keduanya putus → node mandiri | Diagram keputusan (draw.io) |
| Gambar 6 | Diagram state FSM penyeberangan | V.4.1 | State IDLE, PREPARING, TIMER, HIJAU; transisi dengan syarat (trigger, posisi ≥ 6000 ms, ≥ msTimer(N), ≥ msSiklus(N)); loop penahanan NGEBUT (maks 15 s) pada PREPARING | Mermaid `stateDiagram-v2` atau PlantUML, lalu ekspor PNG |
| Gambar 7 | Diagram waktu (timing) satu siklus | V.4.1 | Garis waktu: PREPARING 0–6 s (buzzer 0–5 s, diam 5–6 s), TIMER 6 s–(6+N+1) s, HIJAU 7 s; tiga baris untuk SEPI/SEDANG/PADAT; status lampu, buzzer, 7-seg per segmen | Gantt/timing diagram (WaveDrom atau spreadsheet) |
| Gambar 8 | Flowchart pemicu (trigger) | V.4.2 | Tombol (debounce 50 ms) → OR ← AND (piezo > ambang, ditahan 1 s; ultrasonik < batas 3×100 ms); hanya bila IDLE; tepi naik | draw.io berdasarkan `loop()` dan `pejalanKakiTerdeteksi()` |
| Gambar 9 | Flowchart penahanan NGEBUT | V.4.3 | Syarat pemilik siklus & PREPARING; jendela 3,5–5,0 s; cabang tahan/lepas (AMAN, data hilang, 15 s); tanda peringatan pada cabang "batas waktu tercapai" | draw.io berdasarkan `tahanJikaNgebut()` |
| Gambar 10 | Ilustrasi kalibrasi homografi 4 titik | V.2.2 / V.4.4 | Frame kamera dengan titik A-kiri, A-kanan, B-kanan, B-kiri; garis A dan B; label jarak 13,5 m | Tangkapan layar jendela `kalibrasi.py` setelah 4 titik diklik |
| Gambar 11 | Tampilan output Computer Vision | V.3 / V.4.4 | Kotak kendaraan dengan `ID`, kelas, km/jam; label "NGEBUT!" merah; garis A/B dan penggaris 5 m; teks Kendaraan, Status, Countdown (kategori), MQTT OK, FPS, GPU/PTS | Tangkapan layar jendela "Smart Safe Walking Path - Edge Analytics" saat ada kendaraan aman dan NGEBUT (dua gambar 11a/11b) |
| Gambar 12 | Contoh kategori kepadatan SEPI/SEDANG/PADAT | V.4.5 | Tiga tangkapan layar CV dengan jumlah kendaraan 0–1, 2–3, ≥ 4 dan teks Countdown 15/20/25 s | Tangkapan layar dari video uji (`aman.mp4`/`vid.mp4`) atau RTSP |
| Gambar 13 | Diagram sekuens MQTT CV → ESP32 | V.4.6 | CV publish `jalan/status` tiap 0,5 s → broker → node A & B `mqttCallback` (simpan); node A trigger → `durasiDariCV()` | Mermaid `sequenceDiagram` / PlantUML |
| Gambar 14 | Diagram sekuens sinkronisasi dua node (MQTT + ESP-NOW) | V.4.7 | Node A: START (ESP-NOW broadcast + MQTT `penyeberangan/sync`) → node B `aturSiklus`; heartbeat STATE 0,5 s; koreksi drift > 200 ms; skenario Wi-Fi putus (hanya ESP-NOW) | Mermaid `sequenceDiagram` |
| Gambar 15 | Struktur paket ESP-NOW `PaketNow` | V.4.7 | Field `magic` (4 B), `asal` (16 B), `evt` (8 B), `idSiklus` (4 B), `posisiMs` (4 B), `fase`, `pju`, `dur` (1 B masing-masing) | Tabel/diagram byte (draw.io) |
| Gambar 16 | State koneksi Wi-Fi pada `taskJaringan` | V.4.7 / V.5 | MENYAMBUNG → ONLINE / OFFLINE; timeout 10 s; retry 30 s (IDLE) / 8 s (node lain senyap); MQTT retry 5 s | Mermaid `stateDiagram-v2` |
| Gambar 17 | Skema wiring / peta pin node ESP32 | V.2.5 | ESP32 DOIT DevKit V1 dengan: tombol GPIO32, LDR GPIO34, piezo GPIO35, SRF05 TRIG 23/ECHO 5 (dengan pembagi tegangan), relay 27/26/15/2, pilot 4, buzzer 13, 74LS47 #1 (19/16/17/18), #2 (25/21/22/33) | Fritzing atau KiCad; cocokkan dengan perangkat keras nyata |
| Gambar 18 | Rangkaian pengkondisi sinyal piezo | V.2.5 / IV.2.1 | Pembagi tegangan, filter, proteksi zener (dan usulan Schottky) | Gambar ulang dari `mikon/ESP32-C3-piezo/docs/analisis-rangkaian.md` (KiCad/Fritzing); [PERLU KONFIRMASI] rangkaian yang terpasang pada ESP32-WROOM32 |
| Gambar 19 | Rangkaian seven-segment dengan 2 × 74LS47 | IV.2.1 / VIII.1.11 | Pin A–D dekoder ke ESP32, keluaran a–g ke seven-segment, resistor | Fritzing/KiCad + foto modul |
| Gambar 20 | Konfigurasi PlatformIO dua node | V.1.2 | `platformio.ini` env `node_a` dan `node_b`, build flags `NODE_ID` | Tangkapan layar VS Code |
| Gambar 21 | Proses unggah firmware node A dan node B | V.1.2 | Terminal `pio run -e node_a -t upload` berhasil (SUCCESS) | Tangkapan layar terminal |
| Gambar 22 | Menjalankan broker Mosquitto | V.1.3 | Terminal `mosquitto.exe -c mosquitto.conf -v` dengan listener aktif (IP disamarkan) | Tangkapan layar terminal |
| Gambar 23 | Pemantauan topik `jalan/status` | V.4.6 | MQTT Explorer atau `mosquitto_sub -t jalan/status -v` menampilkan JSON `{kepadatan, kategori, status, timer}` | MQTT Explorer / terminal |
| Gambar 24 | Pemantauan topik `penyeberangan/#` | V.4.6 / V.4.7 | Pohon topik `penyeberangan/sync`, `node/A|B/status`, `online`, `log`, `kalibrasi`, `sensor_live` | MQTT Explorer (tampilan tree + grafik `sensor_live`) |
| Gambar 25 | Serial Monitor saat boot | V.3 langkah 3–5 | Log `BOOT`, `RELAY`, `KALIBRASI`, `ESP-NOW Siap`, `WIFI Terhubung` (IP disamarkan), `MQTT Terhubung`, `Sistem siap -> IDLE` | `pio device monitor -e node_a` |
| Gambar 26 | Serial Monitor per state (26a IDLE, 26b PREPARING, 26c TIMER/COUNTDOWN, 26d HIJAU) | V.4.1 | Log `SIKLUS BARU`, `TRIGGER`, `LDR`, `CV`, `FASE PREPARING`, `COUNTDOWN 15..0`, `FASE HIJAU`, `FASE IDLE` | Serial Monitor node A dan node B berdampingan (filter `time`) |
| Gambar 27 | Serial Monitor saat penahanan NGEBUT | V.4.3 | Log `TAHAN Kendaraan NGEBUT -> PREPARING ditahan` dan `TAHAN Dilepas …` | Serial Monitor saat uji skenario NGEBUT |
| Gambar 28 | Serial Monitor saat Wi-Fi putus | V.5 / V.6 | Log `WIFI Terputus -> sinkron lewat ESP-NOW saja`, `LINK …`, node B tetap `SYNC Ikut siklus … via ESP-NOW` | Matikan hotspot saat uji |
| Gambar 29 | Foto prototipe keseluruhan | IV / V.3 | Dua tiang/node, lampu lalu lintas, PJU, tombol, sensor piezo & ultrasonik, kamera | Foto langsung |
| Gambar 30 | Foto seven-segment saat countdown | V.4.1 | Angka dua digit (mis. 15, 03) terbaca jelas | Foto langsung |
| Gambar 31 | Foto lampu tiap fase (IDLE kuning, TIMER merah, HIJAU) | V.4.1 | Tiga foto lampu pada fase berbeda | Foto langsung |
| Gambar 32 | Foto pemasangan kamera dan area pantau | II.4 / V.2.2 | Posisi kamera terhadap jalan, lajur yang dipantau | Foto lapangan |
| Gambar 33 | Foto/diagram pemasangan sensor pijakan dan ultrasonik | V.4.2 | Letak piezo di pijakan, arah SRF05 | Foto lapangan |
