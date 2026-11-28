"""
TERMINAL 2 - Cek keadaan SEMUA KOMUNIKASI (laptop <-> broker <-> Node A/B, ESP-NOW A <-> B, CV).

Yang diperiksa:
  Laptop -> broker            : koneksi monitor ini ke Mosquitto
  Status node (LWT)           : penyeberangan/node/<id>/online  ("online"/"offline", dari broker)
  Heartbeat sinkron           : penyeberangan/sync (STATE tiap 0,5 s saat siklus, 2 s saat IDLE)
  RTT MQTT                    : laptop kirim ping ke penyeberangan/ping tiap 1 s,
                                ESP membalas di penyeberangan/node/<id>/pong
  ESP-NOW (ESP <-> ESP)       : statistik RTT yang diukur ESP sendiri, topik node/<id>/latensi (tiap 5 s)
  CV -> broker                : laju pesan jalan/status
  Kejadian                    : log WIFI / MQTT / ESP-NOW / SYNC / BOOT dari node

Jalankan dari folder repo (broker Mosquitto di laptop harus menyala):
  python cek_sistem\\cek_komunikasi.py
  python cek_sistem\\cek_komunikasi.py --host 192.168.137.1 --tanpa-ping
Ping memakai awalan "CK:" sehingga tidak tertukar dengan logger_uji.py ("L5:").
"""
import json
import re
import time
from collections import deque, Counter

from monitor_umum import (Monitor, ok, gagal, awas, info, redup, tebal,
                          umur, jam, urut_node, tabel)

TOPIK_PING = "penyeberangan/ping"
AWALAN = "CK"
INTERVAL_PING_S = 1.0
BATAS_PONG_S = 2.0       # pong lebih lambat dari ini = hilang
JENDELA_PING = 60        # statistik dari 60 ping terakhir (~1 menit)
HB_BASI_S = 5.0          # heartbeat IDLE tiap 2 s
LATENSI_BASI_S = 12.0    # laporan ESP-NOW tiap 5 s
CV_BASI_S = 5.0
TAG_KOMUNIKASI = ("WIFI", "MQTT", "ESP-NOW", "SYNC", "BOOT", "TAHAN", "DIAG")
DIAG_BASI_S = 12.0       # laporan diag tiap 5 s
ALASAN_WIFI = {0: "-", 2: "AUTH_EXPIRE", 3: "AUTH_LEAVE", 4: "ASSOC_EXPIRE", 5: "ASSOC_TOOMANY",
               6: "NOT_AUTHED", 7: "NOT_ASSOCED", 8: "ASSOC_LEAVE", 15: "4WAY_HANDSHAKE_TIMEOUT",
               200: "BEACON_TIMEOUT", 201: "NO_AP_FOUND", 202: "AUTH_FAIL", 203: "ASSOC_FAIL",
               204: "HANDSHAKE_TIMEOUT", 205: "CONNECTION_FAIL"}
STATE_MQTT = {-4: "CONNECTION_TIMEOUT", -3: "CONNECTION_LOST", -2: "CONNECT_FAILED", -1: "DISCONNECTED",
              0: "-", 2: "BAD_CLIENT_ID", 3: "UNAVAILABLE", 4: "BAD_CREDENTIALS", 5: "UNAUTHORIZED"}
RESET_BURUK = ("BROWNOUT", "PANIC", "INT_WDT", "TASK_WDT", "WDT")
RE_LOG = re.compile(r"^\[(\S+) [\d:.]+\]\s+(\S+)\s*\|\s?(.*)$")
RE_IP = re.compile(r"IP (\S+), channel (\d+)")


class NodeKom:
    def __init__(self):
        self.online = None           # "online" / "offline" / None
        self.t_online = 0
        self.t_hb = 0
        self.hb_terakhir = None
        self.evt = Counter()
        self.rtt = {}                # seq -> rtt detik
        self.now_lalu = None         # laporan latensi sebelumnya
        self.now = None              # ringkasan ESP-NOW terhitung
        self.t_now = 0
        self.wifi = None             # "IP x, ch y" atau "OFFLINE (ESP-NOW saja)"
        self.diag = None             # laporan terakhir topik node/<id>/diag
        self.t_diag = 0
        self.rssi_min = None         # RSSI terburuk sejak monitor jalan


class CekKomunikasi(Monitor):
    JUDUL = "CEK KOMUNIKASI  -  Smart Safe Walking Path"

    def tambah_argumen(self, p):
        p.add_argument("--tanpa-ping", action="store_true",
                       help="jangan kirim ping MQTT (RTT laptop<->ESP tidak diukur)")

    def __init__(self):
        super().__init__()
        self.node = {}
        self.ping = deque(maxlen=JENDELA_PING)   # (seq, t_kirim)
        self.seq = 0
        self.t_cv = 0
        self.cv_waktu = deque()
        self.cv_sumber = None

    def topik(self):
        return ["penyeberangan/node/+/online", "penyeberangan/node/+/pong",
                "penyeberangan/node/+/latensi", "penyeberangan/node/+/log",
                "penyeberangan/node/+/diag",
                "penyeberangan/sync", "jalan/status"]

    def n(self, nid):
        return self.node.setdefault(nid, NodeKom())

    # ------------------------------------------------------------------ ping MQTT tiap 1 s
    def tiap_detik(self):
        if self.args.tanpa_ping or not self.terhubung:
            return
        self.seq += 1
        t = time.time()
        self.ping.append((self.seq, t))
        self.klien.publish(TOPIK_PING, f"{AWALAN}:{self.seq}", qos=0)
        seq_aktif = {s for s, _ in self.ping}
        for nd in self.node.values():
            for s in [s for s in nd.rtt if s not in seq_aktif]:
                del nd.rtt[s]

    # ------------------------------------------------------------------ pesan masuk
    def pesan(self, topik, isi, retain):
        sekarang = time.time()
        if topik == "jalan/status":
            self.t_cv = sekarang
            self.cv_waktu.append(sekarang)
            return

        if topik == "penyeberangan/sync":
            d = json.loads(isi)
            nd = self.n(d.get("src", "?"))
            nd.t_hb = sekarang
            nd.hb_terakhir = d
            nd.evt[d.get("evt", "?")] += 1
            return

        bagian = topik.split("/")
        nid, sub = bagian[2], bagian[3]
        nd = self.n(nid)

        if sub == "online":
            if isi != nd.online:
                if nd.online is not None or not retain:
                    warna = ok if isi == "online" else gagal
                    self.catat_kejadian(f"Node {nid}", warna(f"status broker -> {isi.upper()}"))
                nd.online, nd.t_online = isi, sekarang
            return

        if sub == "pong":
            if not isi.startswith(AWALAN + ":"):
                return  # pong untuk alat ukur lain
            seq = int(isi.split(":")[1])
            for s, t in self.ping:
                if s == seq:
                    nd.rtt[seq] = sekarang - t
                    break
            return

        if sub == "latensi":
            d = json.loads(isi)
            lalu, nd.now_lalu = nd.now_lalu, d
            nd.t_now = sekarang
            kirim, balas, total = d["now_kirim"], d["now_balas"], d["now_total_us"]
            r = dict(kirim=kirim, balas=balas, rata_ms=(total / balas / 1000) if balas else None,
                     min_ms=d["now_min_us"] / 1000, maks_ms=d["now_maks_us"] / 1000,
                     akhir_ms=d["now_terakhir_us"] / 1000, d_kirim=None, d_balas=None, d_rata=None)
            if lalu and kirim >= lalu["now_kirim"]:   # kirim mengecil = ESP restart
                r["d_kirim"] = kirim - lalu["now_kirim"]
                r["d_balas"] = balas - lalu["now_balas"]
                if r["d_balas"] > 0:
                    r["d_rata"] = (total - lalu["now_total_us"]) / r["d_balas"] / 1000
            nd.now = r
            return

        if sub == "diag":
            d = json.loads(isi)
            if nd.diag and d["uptime_s"] < nd.diag["uptime_s"]:
                w = gagal if d["reset"] in RESET_BURUK else awas
                self.catat_kejadian(f"Node {nid}", w(f"ESP RESTART terdeteksi, alasan: {d['reset']}"))
            nd.diag, nd.t_diag = d, sekarang
            if d["rssi"] and (nd.rssi_min is None or d["rssi"] < nd.rssi_min):
                nd.rssi_min = d["rssi"]
            return

        if sub == "log":
            m = RE_LOG.match(isi.strip())
            if not m:
                return
            _, tag, teks = m.groups()
            if tag == "WIFI":
                ip = RE_IP.search(teks)
                if ip:
                    nd.wifi = f"IP {ip.group(1)}, ch {ip.group(2)}"
                elif "OFFLINE" in teks or "Terputus" in teks:
                    nd.wifi = "OFFLINE (ESP-NOW saja)"
            if tag in TAG_KOMUNIKASI:
                buruk = ("GAGAL", "gagal", "Terputus", "OFFLINE", "putus ke-", "BROWNOUT", "CRASH", "WATCHDOG")
                warna = gagal if any(b in teks for b in buruk) else ok if "kembali" in teks else (lambda x: x)
                self.catat_kejadian(f"Node {nid}", warna(f"{tag}: {teks}"))

    # ------------------------------------------------------------------ penilaian per node
    def statistik_ping(self, nd):
        """(terakhir_ms, rata_ms, min_ms, maks_ms, hilang, dinilai) dari ping yang sudah lewat batas."""
        sekarang = time.time()
        dinilai = [(s, t) for s, t in self.ping if sekarang - t > BATAS_PONG_S]
        rtt = [nd.rtt[s] * 1000 for s, _ in dinilai if s in nd.rtt and nd.rtt[s] <= BATAS_PONG_S]
        hilang = len(dinilai) - len(rtt)
        terbaru = [nd.rtt[s] * 1000 for s, _ in self.ping if s in nd.rtt]
        akhir = terbaru[-1] if terbaru else None
        if not rtt:
            return akhir, None, None, None, hilang, len(dinilai)
        return akhir, sum(rtt) / len(rtt), min(rtt), max(rtt), hilang, len(dinilai)

    def kolom_node(self, nid):
        nd = self.node.get(nid) or NodeKom()
        sekarang = time.time()

        # --- status broker (LWT)
        if nd.online == "online":
            online = ok("ONLINE") + redup(f"  (sejak {jam(nd.t_online)})")
        elif nd.online == "offline":
            online = gagal("OFFLINE") + redup(f"  (sejak {jam(nd.t_online)})")
        else:
            online = gagal("TIDAK DIKENAL broker")

        wifi = nd.wifi or redup("? (muncul saat node menyambung)")
        if nd.wifi and "OFFLINE" in nd.wifi:
            wifi = gagal(nd.wifi)

        # --- heartbeat sinkron
        if not nd.t_hb:
            hb = gagal("belum ada pesan sync")
            fase = redup("-")
        else:
            h = nd.hb_terakhir
            hb = (ok if sekarang - nd.t_hb <= HB_BASI_S else gagal)(f"terakhir {umur(nd.t_hb)}")
            fase = f"{info(h.get('fase', '?'))} evt {h.get('evt', '?')}"
            if "sisa" in h:
                fase += f"  sisa {h['sisa']} s"
            fase += redup(f"  cyc {h.get('cyc', 0):08X}") if isinstance(h.get("cyc"), int) else ""
        evt = ", ".join(f"{k} {v}" for k, v in nd.evt.most_common()) or redup("-")

        # --- RTT MQTT
        if self.args.tanpa_ping:
            mqtt1 = mqtt2 = redup("ping dimatikan (--tanpa-ping)")
        else:
            akhir, rata, mn, mk, hilang, dinilai = self.statistik_ping(nd)
            if dinilai == 0:
                mqtt1, mqtt2 = redup("mengukur..."), redup("-")
            elif rata is None:
                mqtt1 = gagal("TIDAK ADA BALASAN")
                mqtt2 = gagal(f"hilang {hilang}/{dinilai}")
            else:
                warna = ok if rata < 100 else awas if rata < 300 else gagal
                mqtt1 = warna(f"rata2 {rata:.0f} ms") + f"  terakhir {akhir:.0f} ms" if akhir else warna(f"rata2 {rata:.0f} ms")
                persen = 100 * hilang / dinilai
                h = (ok if hilang == 0 else awas if persen < 10 else gagal)(f"hilang {hilang}/{dinilai} ({persen:.0f}%)")
                mqtt2 = f"min {mn:.0f} / maks {mk:.0f} ms  " + h

        # --- ESP-NOW
        r = nd.now
        if r is None:
            now1, now2 = redup("belum ada laporan"), redup("-")
        else:
            basi = sekarang - nd.t_now > LATENSI_BASI_S
            if r["d_kirim"] is None:
                now1 = redup("menunggu laporan ke-2...")
            elif r["d_kirim"] > 0 and r["d_balas"] == 0:
                now1 = gagal(f"PEER TIDAK MEMBALAS (0/{r['d_kirim']} ping)")
            elif r["d_kirim"] > 0:
                hilang = max(0, r["d_kirim"] - r["d_balas"])
                persen = 100 * hilang / r["d_kirim"]
                w = ok if persen == 0 else awas if persen < 20 else gagal
                now1 = w(f"rata2 {r['d_rata']:.1f} ms  hilang {hilang}/{r['d_kirim']} ({persen:.0f}%)")
            else:
                now1 = awas("ESP-NOW tidak mengirim ping")
            total_hilang = (100 * (r["kirim"] - r["balas"]) / r["kirim"]) if r["kirim"] else 0
            now2 = redup(f"total {r['balas']}/{r['kirim']} ({total_hilang:.0f}% hilang) "
                         f"min {r['min_ms']:.1f}/maks {r['maks_ms']:.1f}ms")
            if basi:
                now1 = gagal(f"laporan berhenti ({umur(nd.t_now)})")

        # --- Diagnosa (firmware dengan topik diag)
        g = nd.diag
        if g is None:
            rssi = uptime = riwayat = redup("belum ada (firmware lama / offline)")
        else:
            r = g["rssi"]
            w, ket = ((ok, "BAGUS") if r >= -60 else (ok, "cukup") if r >= -70 else
                      (awas, "LEMAH") if r >= -80 else (gagal, "SANGAT LEMAH"))
            rssi = w(f"{r} dBm {ket}") + f"  ch {g['ch']}"
            if nd.rssi_min is not None:
                rssi += redup(f"  terburuk {nd.rssi_min}")
            u = g["uptime_s"]
            reset = (gagal if g["reset"] in RESET_BURUK else redup)(g["reset"])
            uptime = f"uptime {u // 3600}j {u // 60 % 60}m {u % 60}d  reset: " + reset
            wp, mp = g["wifi_putus"], g["mqtt_putus"]
            sebab_m = "WiFi putus" if g["mqtt_krn_wifi"] else STATE_MQTT.get(g["mqtt_state"], g["mqtt_state"])
            riwayat = (f"WiFi {wp}x" + (f" ({ALASAN_WIFI.get(g['wifi_alasan'], g['wifi_alasan'])})" if wp else "") +
                       f", MQTT {mp}x" + (f" ({sebab_m})" if mp else ""))
            riwayat = awas(riwayat) if wp or mp else ok(riwayat)
            if sekarang - nd.t_diag > DIAG_BASI_S:
                rssi, uptime, riwayat = redup(rssi), redup(uptime), redup(riwayat)

        return dict(online=online, wifi=wifi, hb=hb, fase=fase, evt=evt,
                    mqtt1=mqtt1, mqtt2=mqtt2, now1=now1, now2=now2,
                    rssi=rssi, uptime=uptime, riwayat=riwayat)

    # ------------------------------------------------------------------ gambar layar
    def layar(self):
        daftar = urut_node(self.node)
        kolom = [self.kolom_node(n) for n in daftar]
        ambil = lambda k: [c[k] for c in kolom]

        baris = [
            ("Status di broker", ambil("online")),
            ("WiFi", ambil("wifi")),
            ("Sinyal (RSSI)", ambil("rssi")),
            ("ESP", ambil("uptime")),
            ("Riwayat putus", ambil("riwayat")),
            (None, None),
            ("Heartbeat sync", ambil("hb")),
            ("  fase", ambil("fase")),
            ("  jumlah pesan", ambil("evt")),
            (None, None),
            ("MQTT laptop<->ESP", ambil("mqtt1")),
            ("  (60 ping)", ambil("mqtt2")),
            (None, None),
            ("ESP-NOW ke node", ambil("now1")),
            ("  lain (5 s)", ambil("now2")),
        ]
        out = tabel(["JALUR"] + [f"NODE {n}" for n in daftar], baris, lebar_label=19, lebar_kolom=56)

        # --- CV -> broker
        sekarang = time.time()
        while self.cv_waktu and sekarang - self.cv_waktu[0] > 10:
            self.cv_waktu.popleft()
        out += ["", tebal("CV (laptop) -> broker  (jalan/status)")]
        if not self.t_cv:
            out.append("  " + gagal("belum ada pesan") + redup("  -> program CV belum jalan / tidak terhubung broker"))
        else:
            w = ok if sekarang - self.t_cv <= CV_BASI_S else gagal
            out.append("  " + w(f"terakhir {umur(self.t_cv)}") + f"   laju {len(self.cv_waktu) / 10:.1f} pesan/s")

        # --- Ringkasan cepat
        out += ["", tebal("RINGKASAN")]
        out += ["  " + s for s in self.ringkasan(daftar)]

        out += ["", tebal("KEJADIAN KOMUNIKASI TERAKHIR")]
        out += ["  " + k for k in self.kejadian] or ["  " + redup("(belum ada)")]
        return out

    def ringkasan(self, daftar):
        hasil = []
        if not self.terhubung:
            return [gagal("Laptop tidak terhubung ke broker: nyalakan Mosquitto / cek --host")]
        for nid in daftar:
            nd = self.node.get(nid)
            if nd is None or nd.online != "online":
                hasil.append(gagal(f"Node {nid}: tidak terhubung MQTT") +
                             redup(" (mati / WiFi putus / hotspot beda). Sinkron A-B masih bisa lewat ESP-NOW."))
                continue
            masalah = []
            if not nd.t_hb or time.time() - nd.t_hb > HB_BASI_S:
                masalah.append("heartbeat sync berhenti")
            if nd.now and nd.now["d_kirim"] and nd.now["d_balas"] == 0:
                masalah.append("ESP-NOW tidak mendengar node lain")
            if not self.args.tanpa_ping:
                _, rata, _, _, hilang, dinilai = self.statistik_ping(nd)
                if dinilai and rata is None:
                    masalah.append("tidak membalas ping MQTT")
                elif dinilai >= 10 and hilang / dinilai >= 0.1:
                    masalah.append(f"ping MQTT banyak hilang ({hilang}/{dinilai})")
            if nd.now and nd.now["d_kirim"] and nd.now["d_balas"] and \
                    (nd.now["d_kirim"] - nd.now["d_balas"]) / nd.now["d_kirim"] >= 0.2:
                masalah.append("ESP-NOW banyak paket hilang")
            if nd.diag:
                if nd.diag["rssi"] and nd.diag["rssi"] < -75:
                    masalah.append(f"sinyal WiFi lemah ({nd.diag['rssi']} dBm): dekatkan ke laptop")
                if nd.diag["reset"] in RESET_BURUK:
                    masalah.append(f"restart terakhir {nd.diag['reset']}")
            hasil.append(awas(f"Node {nid}: " + ", ".join(masalah)) if masalah else ok(f"Node {nid}: semua jalur OK"))
        return hasil


if __name__ == "__main__":
    CekKomunikasi().jalankan()
