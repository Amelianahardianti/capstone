"""
Analisis log pengujian Bab 5 (Skenario 5 & 6) - Smart Safe Walking Path.

Dipanggil otomatis oleh logger_uji.py saat logger dihentikan, atau manual:
    python analisis_uji.py hasil\\20261116_090000_S5_sinkron

Keluaran (di folder sesi yang sama):
    ringkasan.txt        ringkasan semua angka
    tabel_rtt.csv        RTT MQTT per jalur
    tabel_espnow.csv     RTT ESP-NOW per node (dihitung ESP sendiri)
    tabel_sinkron.csv    selisih awal MERAH/TIMER dan HIJAU antar-node per siklus
    tabel_cv_trigger.csv data CV yang dipakai ESP saat trigger vs jalan/status terakhir
    kronologi.txt        urutan kejadian penting kedua node + catatan operator

Semua angka dihitung dari log. Tidak ada nilai yang ditebak.
Catatan penting:
  - RTT = waktu pulang-pergi, BUKAN latensi satu arah.
  - Selisih antar-node diukur dari timestamp laptop saat baris Serial diterima, jadi
    mengandung ketidakpastian timestamp Serial (lihat bagian "Ketidakpastian" di ringkasan).
  - 200 ms adalah ambang koreksi firmware (TOLERANSI_SYNC_MS), bukan kriteria lulus.
"""
import csv
import json
import math
import os
import re
import statistics
import sys
from datetime import datetime

NODE = ("A", "B")

# "[A 00:01:23] FASE      | MERAH     : countdown 15 s, PJU ON"
RE_BARIS = re.compile(r"^\[(\S+) (\d+):(\d\d):(\d\d)(?:\.\d+)?\] (\S+)\s*\|\s?(.*)$")
RE_ID = re.compile(r"siklus ([0-9A-Fa-f]{8}), pemilik node (\S+)")
RE_IKUT = re.compile(r"Ikut siklus ([0-9A-Fa-f]{8}) dari node (\S+) via (\S+)")
RE_KONFLIK = re.compile(r"Konflik siklus, ikut ([0-9A-Fa-f]{8}) dari node (\S+) via (\S+)")
RE_KOREKSI = re.compile(r"Koreksi drift (-?\d+) ms")
RE_N = re.compile(r"countdown (\d+) s")
RE_CV_TIMER = re.compile(r"timer (\d+) s, status (\S+)")
RE_CV_DEFAULT = re.compile(r"tidak ada data CV -> pakai default (\d+) s")

TAG_KRONOLOGI = {"BOOT", "WIFI", "MQTT", "ESP-NOW", "TRIGGER", "SYNC", "TAHAN", "FASE", "CV", "LINK", "DIAG"}


# ---------------------------------------------------------------- utilitas
def ke_detik(teks_waktu):
    return datetime.fromisoformat(teks_waktu).timestamp()


def jam_teks(t):
    return datetime.fromtimestamp(t).isoformat(timespec="milliseconds")


def statistik(nilai):
    """n, rata, min, maks, p95 (nearest-rank), simpangan baku sampel."""
    if not nilai:
        return None
    urut = sorted(nilai)
    n = len(urut)
    return {
        "n": n,
        "rata": statistics.mean(urut),
        "median": statistics.median(urut),
        "min": urut[0],
        "maks": urut[-1],
        "p95": urut[max(0, math.ceil(0.95 * n) - 1)],
        "sd": statistics.stdev(urut) if n > 1 else 0.0,
    }


def f2(x):
    return "" if x is None else f"{x:.2f}"


def tulis_csv(path, kolom, baris):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(kolom)
        w.writerows(baris)


# ---------------------------------------------------------------- pembacaan file
def baca_serial(path):
    """[(t, tag, isi, mentah)] dari serial_X.log (format: waktu<TAB>baris)."""
    hasil = []
    if not os.path.exists(path):
        return hasil
    with open(path, encoding="utf-8", errors="replace") as f:
        for baris in f:
            bagian = baris.rstrip("\n").split("\t", 1)
            if len(bagian) != 2:
                continue
            try:
                t = ke_detik(bagian[0])
            except ValueError:
                continue
            m = RE_BARIS.match(bagian[1])
            if m:
                hasil.append((t, m.group(5), m.group(6), bagian[1]))
    return hasil


def baca_mqtt(path):
    """[(t, topik, retain, payload)] dari mqtt.log."""
    hasil = []
    if not os.path.exists(path):
        return hasil
    with open(path, encoding="utf-8", errors="replace") as f:
        for baris in f:
            bagian = baris.rstrip("\n").split("\t", 3)
            if len(bagian) != 4:
                continue
            try:
                hasil.append((ke_detik(bagian[0]), bagian[1], bagian[2] == "1", bagian[3]))
            except ValueError:
                continue
    return hasil


def baca_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- RTT MQTT
def analisis_rtt(folder):
    baris = baca_csv(os.path.join(folder, "rtt_mqtt.csv"))
    n_kirim = sum(1 for b in baris if b["jalur"] == "KIRIM")
    per_jalur = {}
    for b in baris:
        if b["jalur"] == "KIRIM" or not b["rtt_ms"]:
            continue
        per_jalur.setdefault(b["jalur"], []).append(float(b["rtt_ms"]))
    tabel = []
    for jalur in sorted(per_jalur):
        s = statistik(per_jalur[jalur])
        hilang = 100.0 * (1 - s["n"] / n_kirim) if n_kirim else None
        tabel.append([jalur, n_kirim, s["n"], f2(max(0.0, hilang) if hilang is not None else None),
                      f2(s["rata"]), f2(s["median"]), f2(s["min"]), f2(s["maks"]), f2(s["p95"]), f2(s["sd"])])
    tulis_csv(os.path.join(folder, "tabel_rtt.csv"),
              ["jalur", "ping_terkirim", "balasan", "hilang_persen", "rtt_rata_ms", "rtt_median_ms",
               "rtt_min_ms", "rtt_maks_ms", "rtt_p95_ms", "rtt_sd_ms"], tabel)
    return n_kirim, tabel


# ---------------------------------------------------------------- RTT ESP-NOW
def analisis_espnow(folder):
    baris = baca_csv(os.path.join(folder, "espnow.csv"))
    per_node = {}
    for b in baris:
        try:
            per_node.setdefault(b["node"], []).append({k: int(b[k]) for k in (
                "now_kirim", "now_balas", "now_total_us", "now_min_us", "now_maks_us")})
        except (KeyError, ValueError):
            continue
    tabel = []
    for node in sorted(per_node):
        snap = per_node[node]
        catatan = []
        if len(snap) == 1:
            dk, db, dt = snap[0]["now_kirim"], snap[0]["now_balas"], snap[0]["now_total_us"]
            catatan.append("hanya 1 snapshot: dihitung sejak ESP menyala")
        else:
            dk = db = dt = 0
            for sebelum, sesudah in zip(snap, snap[1:]):
                if sesudah["now_kirim"] < sebelum["now_kirim"]:   # ESP restart di tengah sesi
                    dk += sesudah["now_kirim"]; db += sesudah["now_balas"]; dt += sesudah["now_total_us"]
                    catatan.append("ESP restart di tengah sesi")
                else:
                    dk += sesudah["now_kirim"] - sebelum["now_kirim"]
                    db += sesudah["now_balas"] - sebelum["now_balas"]
                    dt += sesudah["now_total_us"] - sebelum["now_total_us"]
        akhir = snap[-1]
        rata = dt / db / 1000 if db > 0 else None
        hilang = 100.0 * (1 - db / dk) if dk > 0 else None
        tabel.append([node, dk, db, f2(max(0.0, hilang) if hilang is not None else None), f2(rata),
                      f2(akhir["now_min_us"] / 1000 if akhir["now_balas"] else None),
                      f2(akhir["now_maks_us"] / 1000 if akhir["now_balas"] else None),
                      "; ".join(dict.fromkeys(catatan)) or "min/maks sejak ESP terakhir menyala"])
    tulis_csv(os.path.join(folder, "tabel_espnow.csv"),
              ["node_pengirim_ping", "ping_terkirim", "pong_kembali", "hilang_persen", "rtt_rata_ms",
               "rtt_min_ms_sejak_boot", "rtt_maks_ms_sejak_boot", "catatan"], tabel)
    return tabel


# ---------------------------------------------------------------- Serial: siklus & sinkronisasi
def siklus_baru(id_siklus):
    return {"id": id_siklus, "pemilik": None, "t_awal": None, "trigger": None, "cv_esp": None,
            "node": {n: {"merah": [], "hijau": [], "ikut_via": None, "koreksi": [], "tahan": [],
                         "N": None, "konflik": False} for n in NODE}}


def analisis_serial(folder):
    per_node = {n: baca_serial(os.path.join(folder, f"serial_{n}.log")) for n in NODE}
    siklus = {}
    jitter = {n: [] for n in NODE}
    kronologi = []

    def ambil(id_siklus, t):
        s = siklus.setdefault(id_siklus.upper(), siklus_baru(id_siklus.upper()))
        if s["t_awal"] is None or t < s["t_awal"]:
            s["t_awal"] = t
        return s

    for node, daftar in per_node.items():
        cur = None
        trig = None
        cv = None
        cd_akhir = None   # (t, angka, id) baris COUNTDOWN terakhir
        for t, tag, isi, mentah in daftar:
            if tag in TAG_KRONOLOGI and not (tag == "FASE" and isi.startswith(" ")):
                kronologi.append((t, node, f"{tag:<9}| {isi}"))

            if tag == "TRIGGER":
                trig, cv = (t, isi), None
                continue
            if tag == "CV":
                cv = isi
                continue

            m = RE_KONFLIK.search(isi)
            if m:
                if cur:
                    siklus[cur]["node"][node]["konflik"] = True
                cur = m.group(1).upper()
                s = ambil(cur, t)
                s["pemilik"] = m.group(2)
                s["node"][node]["ikut_via"] = m.group(3) + " (konflik)"
                cd_akhir = None
                continue
            m = RE_IKUT.search(isi)
            if m:
                cur = m.group(1).upper()
                s = ambil(cur, t)
                s["pemilik"] = m.group(2)
                s["node"][node]["ikut_via"] = m.group(3)
                cd_akhir = None
                continue
            m = RE_ID.search(isi)
            if m:
                cur = m.group(1).upper()
                s = ambil(cur, t)
                s["pemilik"] = m.group(2)
                if m.group(2) == node and trig:
                    s["trigger"] = (trig[0], node, trig[1])
                    s["cv_esp"] = cv
                trig = cv = None
                continue

            if cur is None:
                continue
            nd = siklus[cur]["node"][node]
            if tag == "FASE" and isi.startswith("MERAH"):
                nd["merah"].append(t)
                m = RE_N.search(isi)
                if m:
                    nd["N"] = int(m.group(1))
            elif tag == "FASE" and isi.startswith("HIJAU"):
                nd["hijau"].append(t)
            elif tag == "FASE" and isi.startswith("IDLE"):
                cur = None
                cd_akhir = None
            elif tag == "SYNC":
                m = RE_KOREKSI.search(isi)
                if m:
                    nd["koreksi"].append(int(m.group(1)))
                    cd_akhir = None   # interval countdown yang terkena koreksi tidak dipakai
            elif tag == "TAHAN":
                nd["tahan"].append(isi)
            elif tag == "COUNTDOWN":
                try:
                    angka = int(isi.strip())
                except ValueError:
                    continue
                if cd_akhir and cd_akhir[2] == cur and cd_akhir[1] == angka + 1:
                    jitter[node].append((t - cd_akhir[0]) * 1000 - 1000)
                cd_akhir = (t, angka, cur)

    # ---- tabel sinkron
    tabel = []
    delta_merah = []
    for s in sorted(siklus.values(), key=lambda x: x["t_awal"]):
        pemilik = s["pemilik"]
        pengikut = next((n for n in NODE if n != pemilik), None) if pemilik in NODE else None
        catatan = []
        if pemilik not in NODE:
            catatan.append("pemilik tidak dikenal")
        np_ = s["node"].get(pemilik) if pemilik in NODE else None
        ng = s["node"].get(pengikut) if pengikut else None

        def selisih(kunci):
            if not np_ or not ng or not np_[kunci] or not ng[kunci]:
                return None
            return (ng[kunci][0] - np_[kunci][0]) * 1000

        dm, dh = selisih("merah"), selisih("hijau")
        for n in NODE:
            if len(s["node"][n]["merah"]) > 1:
                catatan.append(f"MERAH node {n} tercatat {len(s['node'][n]['merah'])} kali (fase berulang)")
            if s["node"][n]["konflik"]:
                catatan.append(f"node {n} pindah siklus (konflik)")
        if np_ and ng and (not np_["merah"] or not ng["merah"]):
            catatan.append("MERAH tidak tercatat di salah satu node")
        tahan = any(s["node"][n]["tahan"] for n in NODE)
        if tahan:
            catatan.append("ada penahanan NGEBUT: pisahkan dari data sinkron normal")
        if dm is not None and not tahan:
            delta_merah.append(dm)
        N = (np_ or {}).get("N") or (ng or {}).get("N")
        tabel.append([
            s["id"], pemilik or "", pengikut or "", (ng or {}).get("ikut_via") or "",
            N or "", s["trigger"][2] if s["trigger"] else "",
            jam_teks(np_["merah"][0]) if np_ and np_["merah"] else "",
            jam_teks(ng["merah"][0]) if ng and ng["merah"] else "",
            f2(dm), f2(dh),
            len(ng["koreksi"]) if ng else "", " ".join(str(k) for k in ng["koreksi"]) if ng else "",
            "ya" if tahan else "tidak", "; ".join(catatan)])
    tulis_csv(os.path.join(folder, "tabel_sinkron.csv"),
              ["id_siklus", "pemilik", "pengikut", "jalur_ikut_pengikut", "N_detik", "pemicu",
               "t_MERAH_pemilik", "t_MERAH_pengikut", "delta_MERAH_ms(pengikut-pemilik)",
               "delta_HIJAU_ms(pengikut-pemilik)", "jumlah_koreksi_pengikut", "nilai_koreksi_ms",
               "penahanan_NGEBUT", "catatan"], tabel)
    return siklus, tabel, delta_merah, jitter, kronologi


# ---------------------------------------------------------------- CV -> ESP
def analisis_cv(folder, siklus):
    pesan = baca_mqtt(os.path.join(folder, "mqtt.log"))
    js = []
    for t, topik, retain, payload in pesan:
        if topik == "jalan/status":
            try:
                js.append((t, json.loads(payload)))
            except ValueError:
                js.append((t, {}))
    # kontinuitas jalan/status (interval antar pesan yang DITERIMA logger)
    interval = [(b[0] - a[0]) * 1000 for a, b in zip(js, js[1:])]
    celah = sorted(((b[0] - a[0], a[0], b[0]) for a, b in zip(js, js[1:])), reverse=True)[:3]

    tabel = []
    for s in sorted(siklus.values(), key=lambda x: x["t_awal"]):
        if not s["trigger"]:
            continue
        t_trig, node, pemicu = s["trigger"]
        sebelum = [x for x in js if x[0] <= t_trig]
        terakhir = sebelum[-1] if sebelum else None
        umur = (t_trig - terakhir[0]) * 1000 if terakhir else None
        cv_esp = s["cv_esp"] or ""
        N = s["node"][node]["N"]
        m1, m2 = RE_CV_TIMER.search(cv_esp), RE_CV_DEFAULT.search(cv_esp)
        if m1:
            cocok = "sesuai" if terakhir and str(terakhir[1].get("timer")) == m1.group(1) else "PERIKSA"
        elif m2:
            cocok = "sesuai (data CV basi / tidak ada)" if (umur is None or umur > 5000) else "PERIKSA"
        else:
            cocok = "baris CV tidak ditemukan"
        if umur is not None and 4500 < umur < 5500:
            cocok += " (dekat batas 5 s, periksa manual)"
        tabel.append([s["id"], node, pemicu, jam_teks(t_trig), cv_esp,
                      json.dumps(terakhir[1], ensure_ascii=False) if terakhir else "",
                      f2(umur), N or "", cocok])
    tulis_csv(os.path.join(folder, "tabel_cv_trigger.csv"),
              ["id_siklus", "node_pemicu", "pemicu", "t_trigger", "log_CV_di_ESP",
               "jalan_status_terakhir_di_laptop", "umur_jalan_status_ms", "N_di_MERAH", "kesesuaian"], tabel)
    return js, interval, celah, tabel


# ---------------------------------------------------------------- utama
def analisis(folder):
    folder = os.path.abspath(folder)
    out = []
    p = out.append

    info = os.path.join(folder, "info.txt")
    p("=" * 78)
    p(f"RINGKASAN PENGUJIAN - {os.path.basename(folder)}")
    p("=" * 78)
    if os.path.exists(info):
        with open(info, encoding="utf-8") as f:
            p(f.read().rstrip())
    p("")

    # RTT MQTT
    n_kirim, t_rtt = analisis_rtt(folder)
    p("1. RTT MQTT (laptop -> broker -> ESP -> broker -> laptop), satuan ms")
    p("   RTT = pulang-pergi, BUKAN latensi satu arah.")
    if t_rtt:
        p(f"   {'jalur':<16}{'kirim':>7}{'balas':>7}{'hilang%':>9}{'rata':>8}{'median':>8}{'min':>8}"
          f"{'maks':>8}{'p95':>8}{'sd':>8}")
        for b in t_rtt:
            p(f"   {b[0]:<16}{b[1]:>7}{b[2]:>7}{b[3]:>9}{b[4]:>8}{b[5]:>8}{b[6]:>8}{b[7]:>8}{b[8]:>8}{b[9]:>8}")
        if not any(b[0].startswith("Laptop-ESP") for b in t_rtt):
            p("   PERHATIAN: tidak ada balasan dari ESP. Firmware ping belum ter-flash / ESP tidak tersambung?")
    else:
        p("   (tidak ada data ping)")
    p("")

    # ESP-NOW
    t_now = analisis_espnow(folder)
    p("2. RTT ESP-NOW (diukur ESP: PING ke node lain, PONG kembali), satuan ms")
    if t_now:
        for b in t_now:
            p(f"   Node {b[0]}: ping {b[1]}, pong {b[2]}, hilang {b[3]}%, rata {b[4]} | "
              f"min {b[5]} maks {b[6]} ({b[7]})")
    else:
        p("   (tidak ada data topik node/<id>/latensi)")
    p("")

    # Sinkron
    siklus, t_sync, delta, jitter, kronologi = analisis_serial(folder)
    p("3. SINKRONISASI (awal fase MERAH/TIMER, timestamp laptop dari Serial)")
    p(f"   Siklus tercatat: {len(t_sync)}; dengan selisih MERAH kedua node (tanpa penahanan NGEBUT): "
      f"{len(delta)}")
    s = statistik([abs(d) for d in delta])
    if s:
        p(f"   |delta| MERAH: rata {s['rata']:.1f} ms, median {s['median']:.1f}, min {s['min']:.1f}, "
          f"maks {s['maks']:.1f}, p95 {s['p95']:.1f}")
        s2 = statistik(delta)
        p(f"   delta bertanda (pengikut - pemilik): rata {s2['rata']:.1f} ms, sd {s2['sd']:.1f} ms")
    koreksi = sum(int(b[10] or 0) for b in t_sync)
    p(f"   Koreksi drift (>200 ms) tercatat di pengikut: {koreksi} kali (rincian di tabel_sinkron.csv)")
    p("   200 ms = ambang koreksi firmware, BUKAN kriteria lulus otomatis.")
    p("")

    p("4. KETIDAKPASTIAN TIMESTAMP SERIAL (empiris)")
    p("   Firmware menulis angka countdown tepat tiap 1000 ms. Penyimpangan interval antar-baris")
    p("   COUNTDOWN yang diterima laptop menunjukkan jitter timestamp Serial.")
    sd_node = {}
    for n in NODE:
        sj = statistik(jitter[n])
        if sj:
            sd_node[n] = sj["sd"]
            p(f"   Node {n}: {sj['n']} interval, penyimpangan rata {sj['rata']:+.1f} ms, sd {sj['sd']:.1f} ms, "
              f"|maks| {max(abs(sj['min']), abs(sj['maks'])):.1f} ms")
        else:
            p(f"   Node {n}: tidak ada data COUNTDOWN")
    if len(sd_node) == 2:
        u = math.sqrt((sd_node['A'] ** 2 + sd_node['B'] ** 2) / 2)
        p(f"   Perkiraan ketidakpastian acak satu nilai delta: +/- {u:.1f} ms (1 sd).")
        p("   Bias tetap (mis. beda latensi chip USB-Serial kedua board) TIDAK terlihat dari angka ini.")
    p("")

    # CV
    js, interval, celah, t_cv = analisis_cv(folder, siklus)
    p("5. DISTRIBUSI HASIL CV (topik jalan/status, diterima logger di laptop)")
    if js:
        si = statistik(interval)
        p(f"   Pesan diterima: {len(js)}; interval rata {si['rata']:.0f} ms, min {si['min']:.0f}, "
          f"maks {si['maks']:.0f}; interval > 1000 ms: {sum(1 for x in interval if x > 1000)}")
        for d, a, b in celah:
            p(f"   celah terbesar: {d:.2f} s ({jam_teks(a)[11:]} -> {jam_teks(b)[11:]})")
    else:
        p("   Tidak ada pesan jalan/status (CV tidak berjalan selama sesi ini).")
    for b in t_cv:
        p(f"   Siklus {b[0]} dipicu node {b[1]}: ESP '{b[4]}' | jalan/status terakhir umur {b[6]} ms | {b[8]}")
    p("")

    # Kronologi
    catatan = baca_csv(os.path.join(folder, "catatan.csv"))
    for c in catatan:
        try:
            kronologi.append((ke_detik(c["waktu"]), "LAPTOP", f"{c['sumber']:<9}| {c['catatan']}"))
        except (KeyError, ValueError):
            pass
    kronologi.sort(key=lambda x: x[0])
    with open(os.path.join(folder, "kronologi.txt"), "w", encoding="utf-8") as f:
        for t, sumber, teks in kronologi:
            f.write(f"{jam_teks(t)}  {sumber:<6} {teks}\n")
    p(f"Kronologi lengkap: kronologi.txt ({len(kronologi)} baris). Tabel: tabel_*.csv")

    teks = "\n".join(out)
    with open(os.path.join(folder, "ringkasan.txt"), "w", encoding="utf-8") as f:
        f.write(teks + "\n")
    return teks


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        print("Pemakaian: python analisis_uji.py <folder_sesi>")
        sys.exit(1)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(analisis(sys.argv[1]))
