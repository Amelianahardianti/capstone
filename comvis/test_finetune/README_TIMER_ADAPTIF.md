# Timer adaptif berbasis pola lalu lintas

Subsistem CV menentukan rekomendasi durasi penyeberangan dari hitungan kendaraan dan rekaman pada area pantauan yang sama. Model pola berada di `pola_lalu_lintas.py`, lalu dipakai `testvid_fixed.py` untuk mengisi atribut `timer` pada pesan `jalan/status`.

## Pengolahan

1. Hitungan kendaraan mengikuti filter lajur dan batas jauh `(145/720) × tinggi frame`. Kendaraan di luar area hitung tetap dilacak untuk estimasi kecepatan.
2. `KepadatanLive` mengambil nilai terbesar rerata hitungan 15 dan 60 detik.
3. `PolaLaluLintas` menghitung persentil kepadatan terhadap distribusi rekaman per menit. Nilai yang sama memakai peringkat tengah.
4. Persentil dipetakan ke rentang durasi 15–25 detik dan dibulatkan ke detik terdekat dengan aturan setengah ke atas. Batas minimum dan maksimum dapat diatur melalui halaman Admin.
5. Profil slot waktu menjadi cadangan selama riwayat live belum mencakup 15 detik. Ketika rekaman acuan belum tersedia, keluaran memakai durasi minimum dan kategori `TANPA DATA`.

Kategori SEPI, SEDANG, dan PADAT merupakan label persentil. Angka durasi dihitung langsung oleh CV. Status AMAN/NGEBUT tetap memakai pemeriksaan kecepatan, arah mendekat, zona jarak henti, dan debounce.

## Profil dan perekaman

`perekam_data.py` mencatat `area_id`, `id_sesi`, dan rentang pengamatan pada ringkasan menit. Identitas area dihitung dari batas hitung, toleransi lajur, dan kalibrasi yang dinormalisasi terhadap resolusi frame. Profil hanya memakai data dengan identitas area yang sesuai, sedikitnya 100 frame, dan rentang pengamatan minimal 55 detik. Sampel duplikat disaring.

Profil slot 15 menit memerlukan sedikitnya lima sampel menit per tanggal. Penggabungan antartanggal menggunakan EWMA dengan bobot 0,3. Profil pada satu hari memakai nilai inisialisasi.

Rekaman serta profil runtime dikelola secara lokal di `data_rekaman/area_<id>/`. Program membangun profil dari data yang tersedia saat mulai berjalan. Pengujian unit menggunakan data sintetis dalam direktori sementara; dataset CCTV dan hasil evaluasi lapangan tetap berada pada penyimpanan lokal.

## Pengujian offline

Dari folder utama repositori, gunakan lingkungan Python dengan NumPy dan paho-mqtt:

```sh
python -m unittest discover -s comvis/test_finetune/tests -p "test_timer_adaptif.py" -v
```

Pengujian mencakup pemisahan area, penyaringan sampel, penyimpanan profil aktif, EWMA, peralihan cadangan ke live, persentil, pembulatan, jendela kepadatan, batas area, dan perekaman ringkasan menit. Klien MQTT dimock. Pengujian ini berjalan tanpa kamera, GUI, maupun bobot YOLO dan tidak menggantikan pengujian lapangan pada laporan.
