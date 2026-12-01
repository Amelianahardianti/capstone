"""Uji offline timer dengan data sintetis dan klien MQTT yang dimock.

Tidak membuka kamera, memuat bobot YOLO, atau menjalankan GUI.
"""
import ast
import csv
from datetime import datetime
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

CV_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CV_DIR))

from pola_lalu_lintas import (KepadatanLive, PolaLaluLintas, hitung_durasi,
                              id_area_kepadatan, label_kategori,
                              spesifikasi_area_kepadatan)
from perekam_data import PerekamData


def tulis_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class ProfilAreaTimer(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='uji_timer_adaptif_')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.area = spesifikasi_area_kepadatan(
            .2, .15, [(0, 0), (100, 0), (100, 100), (0, 100)], (100, 100))
        self.ident = id_area_kepadatan(self.area)
        self.folder = self.base / ('area_' + self.ident)
        self.folder.mkdir()

    def row(self, minute='2026-11-16 15:00', k=2, session='sintetis'):
        return dict(menit=minute, frame=120, kepadatan_rata=k,
                    area_id=self.ident, id_sesi=session, cakupan_s=59.5,
                    sumber='uji_sintetis')

    def model(self):
        return PolaLaluLintas(folder=self.base, area=self.area, cetak=False)

    def test_tanpa_rekaman_memakai_durasi_minimum(self):
        result = self.model().putuskan(20, None, 15, 25)
        self.assertEqual(result['timer'], 15)
        self.assertEqual(result['dasar'], 'belum ada data')
        self.assertIsNone(result['p'])
        self.assertEqual(result['kategori'], 'TANPA DATA')

    def test_data_lama_dipisahkan_dan_area_aktif_dimuat_ulang(self):
        tulis_csv(self.base / 'lama_menit.csv', [self.row(k=99)])
        self.assertEqual(len(PolaLaluLintas(folder=self.base, cetak=False).distribusi), 0)
        tulis_csv(self.folder / 'baru_menit.csv', [self.row(k=2)])
        model = self.model()
        self.assertEqual(model.distribusi.tolist(), [2])
        self.assertTrue(model.simpan(aktifkan=True))
        automatic = PolaLaluLintas(folder=self.base, cetak=False)
        self.assertEqual(automatic.area_id, self.ident)
        self.assertEqual(automatic.distribusi.tolist(), [2])
        changed = dict(self.area, batas_jauh_y_fraksi=.3)
        self.assertEqual(len(PolaLaluLintas(folder=self.base, area=changed, cetak=False).distribusi), 0)

    def test_area_salah_menit_pendek_dan_duplikat_ditolak(self):
        wrong = self.row('2026-11-16 15:01'); wrong['area_id'] = 'area_lain'
        short = self.row('2026-11-16 15:02'); short['cakupan_s'] = 20
        tulis_csv(self.folder / 'a_menit.csv', [self.row(), wrong, short])
        tulis_csv(self.folder / 'b_menit.csv', [self.row()])
        model = self.model()
        self.assertEqual(model.distribusi.tolist(), [2])
        self.assertEqual(dict(model.diabaikan),
                         {'area_berbeda': 1, 'menit_pendek': 1, 'duplikat': 1})

    def test_identitas_area_tetap_saat_resolusi_diskalakan(self):
        doubled = spesifikasi_area_kepadatan(
            .2, .15, [(0, 0), (200, 0), (200, 200), (0, 200)], (200, 200))
        self.assertEqual(id_area_kepadatan(doubled), self.ident)

    def test_ema_dan_peralihan_cadangan_ke_live(self):
        rows = [self.row(f'2026-11-{day} 15:0{minute}', k=k, session=day)
                for day, k in (('16', 2), ('17', 4)) for minute in range(5)]
        tulis_csv(self.folder / 'uji_menit.csv', rows)
        model = self.model()
        self.assertAlmostEqual(model.profil[('kerja', '15:00')]['k'], 2.6)
        moment = datetime(2026, 11, 17, 15, 1).timestamp()
        self.assertEqual(model.putuskan(0, moment, 15, 25, False)['dasar'], 'pola jam')
        self.assertEqual(model.putuskan(0, moment, 15, 25, True)['timer'], 15)
        self.assertEqual(model.putuskan(0, None, 15, 25, False)['dasar'], 'kondisi live')
        timers = [model.putuskan(float(k), None, 15, 25)['timer'] for k in np.linspace(0, 8, 801)]
        self.assertTrue(all(a <= b for a, b in zip(timers, timers[1:])))
        self.assertEqual((min(timers), max(timers)), (15, 25))

    def test_persentil_memakai_peringkat_tengah(self):
        rows = [self.row(f'2026-11-16 15:0{i}', k=k)
                for i, k in enumerate((1, 2, 2, 4))]
        tulis_csv(self.folder / 'uji_menit.csv', rows)
        model = self.model()
        self.assertEqual(model.persentil(0), 0)
        self.assertEqual(model.persentil(2), .5)
        self.assertEqual(model.persentil(5), 1)

    def test_rekaman_baru_dapat_dibaca_profil_area_yang_sama(self):
        with patch('perekam_data.mqtt.Client'):
            recorder = PerekamData(True, folder_data=str(self.folder), area_id=self.ident)
            start = datetime(2026, 11, 16, 15, 0).timestamp()
            for index in range(120):
                recorder.frame(start + index * .5, 1, set(), 'AMAN', 'SEPI', 15, 40, 2)
            recorder.tutup()
        self.assertEqual(self.model().distribusi.tolist(), [1])
        with next(self.folder.glob('*_menit.csv')).open(encoding='utf-8-sig') as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row['area_id'], self.ident)
        self.assertEqual(float(row['cakupan_s']), 59.5)


class KepadatanDanDurasi(unittest.TestCase):
    def test_jendela_live_memerlukan_lima_belas_detik(self):
        live = KepadatanLive(15, 60)
        for second in range(15):
            _, enough = live.tambah(second, 2)
            self.assertFalse(enough)
        self.assertEqual(live.tambah(15, 2), (2, True))

    def test_lonjakan_diikuti_jendela_pendek_dan_penurunan_diredam(self):
        live = KepadatanLive(15, 60)
        for second in range(61):
            live.tambah(second, 0)
        self.assertEqual(live.tambah(61, 4)[0], 4 / 16)
        for second in range(62, 78):
            live.tambah(second, 4)
        density, enough = live.tambah(78, 0)
        self.assertTrue(enough)
        self.assertGreater(density, 0)
        self.assertLess(density, 4)

    def test_jeda_panjang_mengosongkan_riwayat_lama(self):
        live = KepadatanLive(15, 60)
        live.tambah(0, 4)
        live.tambah(15, 4)
        self.assertEqual(live.tambah(90, 0), (0, False))

    def test_pembulatan_dan_kategori(self):
        self.assertEqual(hitung_durasi(None, 15, 25), 15)
        self.assertEqual(hitung_durasi(.05, 15, 25), 16)
        self.assertEqual(hitung_durasi(.55, 15, 25), 21)
        self.assertEqual(hitung_durasi(1, 15, 25), 25)
        self.assertEqual(label_kategori(0), 'SEPI')
        self.assertEqual(label_kategori(1 / 3), 'SEDANG')
        self.assertEqual(label_kategori(2 / 3), 'PADAT')

    def test_batas_area_hitung_mengikuti_resolusi_frame(self):
        # Ambil hanya fungsi murni dari program utama, tanpa mengeksekusi
        # inisialisasi kamera, model, broker, atau GUI.
        tree = ast.parse((CV_DIR / 'testvid_fixed.py').read_text(encoding='utf-8'))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == 'dalam_area_kepadatan')
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), '<fungsi_area>', 'exec'), namespace)
        inside = namespace['dalam_area_kepadatan']
        self.assertFalse(inside(144.99, 720, 145 / 720))
        self.assertTrue(inside(145, 720, 145 / 720))
        self.assertFalse(inside(72.49, 360, 145 / 720))
        self.assertTrue(inside(72.5, 360, 145 / 720))


if __name__ == '__main__':
    unittest.main()
