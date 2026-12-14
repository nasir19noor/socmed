"""Laporan performa Instagram mingguan + rencana konten minggu depan (dipakai laporan.py; tidak dijalankan sendiri).

Data (di laporan.db yang sama, tabel ig_*): postingan Instagram skill ini (dari antrian: slot dengan
ig.status terposting), metrik per pengambilan (reach, likes, comments, saved, shares; yang terbaru berlaku),
follower per pengambilan, ringkasan per minggu, dan rencana konten per minggu tujuan.

Pola dihitung dari 8 minggu terakhir (postingan per minggu sedikit, jadi satu minggu saja belum bermakna):
per rubrik, kategori, jam tayang, hari, dan visual — rata-rata reach ("paling ramai") dan rasio
interaksi/reach. Interaksi = suka + komentar + disimpan + dibagikan.

Rencana minggu depan ditulis agen (Mode 5) sebagai JSON:
  {"fokus": "1–3 kalimat arah minggu depan",
   "slot": [{"tanggal": "YYYY-MM-DD", "slot": "jam08", "topik": "…", "alasan": "…"}, …],
   "catatan": ["…"]}
tanggal harus di dalam minggu tujuan (Senin–Minggu), slot harus slot sumber Instagram akun itu, satu entri per
(tanggal, slot). Mode 6/9 membaca entri hari itu lewat `laporan rencana --tanggal … --slot …`.
"""
import datetime as dt
import json

import antrian
import laporan as lp
import post_instagram as ig

METRIK = ("reach", "likes", "comments", "saved", "shares")
MINGGU_POLA = 8
POLA = (("Rubrik", "rubrik"), ("Kategori", "kategori"), ("Jam", "jam"), ("Hari", "hari"), ("Visual", "visual"))


# ---------------------------------------------------------------- data dari antrian & API

def slot_akun(akun: str) -> list:
    """Slot sumber Instagram akun ini yang bisa direncanakan, urut jam tayang: [(slot, jam, rubrik)]. Slot
    REPURPOSE tidak ikut (isinya ditentukan pemilik saat meminta)."""
    hasil = [(j["dari"], j["jam"], antrian.RUBRIK[j["dari"]]["nama"])
             for j in antrian.JADWAL_IG.values()
             if antrian.AKUN_SLOT[j["dari"]] == akun and j["dari"] not in antrian.REPURPOSE]
    return sorted(hasil, key=lambda x: x[1])


def nama_hari(waktu_iso: str) -> str:
    t = dt.datetime.fromisoformat(waktu_iso).astimezone(lp.WIB)
    return antrian.NAMA_HARI[(t.weekday() + 1) % 7]


def postingan_antrian(akun: str, mulai: dt.datetime, akhir: dt.datetime) -> list:
    """Postingan Instagram akun ini yang tayang dalam [mulai, akhir), dari berkas antrian."""
    hasil, h = [], mulai.date() - dt.timedelta(days=1)
    while h <= akhir.date():
        for slot, s in antrian.muat(h.isoformat()).get("slot", {}).items():
            g = s.get("ig") or {}
            if g.get("status") != "terposting" or not g.get("media_id") or antrian.akun_slot(s) != akun:
                continue
            o = s["opsi"][(s.get("disetujui") or 1) - 1]
            waktu = g.get("diposting")
            if not waktu:
                jam = antrian.jam_tayang(slot) if slot in antrian.SLOT else "12:00"
                waktu = dt.datetime.combine(h, dt.time(*map(int, jam.split(":"))), lp.WIB).isoformat()
            if not mulai <= dt.datetime.fromisoformat(waktu) < akhir:
                continue
            hasil.append({"media_id": str(g["media_id"]), "waktu": waktu, "tanggal": h.isoformat(), "slot": slot,
                          "rubrik": (antrian.RUBRIK.get(slot) or {}).get("nama") or "manual",
                          "kategori": o.get("kategori"), "topik": o.get("topik") or lp.cuplik(o["posts"][0], 50),
                          "format": ig.format_opsi(o, slot), "visual": lp.jenis_visual(o.get("gambar")),
                          "slide": g.get("slide"), "permalink": g.get("tautan", "")})
        h += dt.timedelta(days=1)
    return hasil


def insight(media_id: str):
    """Metrik satu postingan, atau None bila tidak tersedia (dihapus, belum ada insight)."""
    try:
        r = ig.get(f"{media_id}/insights", metric=",".join(METRIK))
    except Exception:
        return None
    m = {k: 0 for k in METRIK}
    for item in r.get("data", []):
        if item.get("name") in m:
            m[item["name"]] = lp.nilai(item)
    return m


def simpan_postingan(con, akun: str, posts: list, diambil: str) -> int:
    """Simpan postingan + metrik terbaru. Mengembalikan jumlah postingan tanpa metrik."""
    tanpa = 0
    for p in posts:
        con.execute(
            """INSERT INTO ig_postingan (akun, media_id, waktu, tanggal, slot, rubrik, kategori, topik, format,
                                         visual, slide, permalink)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(akun, media_id) DO UPDATE SET permalink=excluded.permalink, topik=excluded.topik,
                 kategori=excluded.kategori, rubrik=excluded.rubrik, visual=excluded.visual""",
            (akun, p["media_id"], p["waktu"], p["tanggal"], p["slot"], p["rubrik"], p["kategori"], p["topik"],
             p["format"], p["visual"], p["slide"], p["permalink"]))
        m = insight(p["media_id"])
        if m is None:
            tanpa += 1
            continue
        con.execute("INSERT OR REPLACE INTO ig_metrik VALUES (?,?,?,?,?,?,?,?)",
                    (akun, p["media_id"], diambil, *[m[k] for k in METRIK]))
    return tanpa


def catat_follower(con, akun: str, waktu: dt.datetime) -> int:
    n = int(ig.get(ig.user_id(), fields="followers_count").get("followers_count") or 0)
    con.execute("INSERT OR REPLACE INTO ig_follower VALUES (?,?,?)", (akun, waktu.isoformat(timespec="seconds"), n))
    return n


def follower_lalu(con, akun: str, acuan: dt.datetime):
    r = con.execute("SELECT jumlah FROM ig_follower WHERE akun = ? AND diambil <= ? ORDER BY diambil DESC LIMIT 1",
                    (akun, (acuan - dt.timedelta(days=6)).isoformat())).fetchone()
    return r["jumlah"] if r else None


def muat(con, akun: str, mulai: dt.datetime, akhir: dt.datetime) -> list:
    """Postingan dalam rentang dengan metrik terbarunya (postingan tanpa metrik tidak ikut)."""
    rows = con.execute(
        """SELECT p.*, m.reach, m.likes, m.comments, m.saved, m.shares FROM ig_postingan p
           JOIN ig_metrik m ON m.akun = p.akun AND m.media_id = p.media_id
           WHERE p.akun = ? AND p.waktu >= ? AND p.waktu < ?
             AND m.diambil = (SELECT MAX(diambil) FROM ig_metrik WHERE akun = p.akun AND media_id = p.media_id)
           ORDER BY p.waktu""",
        (akun, mulai.isoformat(), akhir.isoformat())).fetchall()
    hasil = []
    for r in rows:
        p = dict(r)
        p["jam"], p["hari"] = lp.waktu_bagian(p["waktu"]), nama_hari(p["waktu"])
        hasil.append(p)
    return hasil


# ---------------------------------------------------------------- menghitung

def interaksi(p: dict) -> int:
    return sum(int(p.get(k) or 0) for k in ("likes", "comments", "saved", "shares"))


def statistik(posts: list) -> dict:
    reach = sum(int(p.get("reach") or 0) for p in posts)
    inter = sum(interaksi(p) for p in posts)
    hasil = {"postingan": len(posts), "reach": reach, "interaksi": inter, "rasio": lp.rasio(inter, reach),
             "rata_reach": reach / len(posts) if posts else 0}
    for k in ("likes", "comments", "saved", "shares"):
        hasil[k] = sum(int(p.get(k) or 0) for p in posts)
    return hasil


def kelompok(posts: list, kunci: str) -> list:
    """[(nilai, rata-rata reach, rasio interaksi/reach, jumlah)] urut rata-rata reach tertinggi."""
    grup = {}
    for p in posts:
        if p.get(kunci):
            grup.setdefault(p[kunci], []).append(p)
    hasil = [(k, statistik(v)["rata_reach"], statistik(v)["rasio"], len(v)) for k, v in grup.items()]
    return sorted(hasil, key=lambda x: (x[1], x[2] or 0, x[3]), reverse=True)


def baris_pola(judul: str, grup: list) -> str:
    return f"- {judul}: " + " · ".join(f"{k} {lp.angka(round(r))} ({lp.persen(q)}, {n})" for k, r, q, n in grup)


def pola(posts: list) -> dict:
    return {kunci: kelompok(posts, kunci) for _, kunci in POLA}


def teks_pola(posts: list) -> list:
    g = pola(posts)
    return [baris_pola(j, g[k]) for j, k in POLA if g[k]]


# ---------------------------------------------------------------- pesan

def awal_pola(kini: dt.datetime) -> dt.datetime:
    return lp.awal_minggu(kini) - dt.timedelta(weeks=MINGGU_POLA - 1)


def minggu_depan(kini: dt.datetime) -> tuple:
    """(label, senin, minggu) minggu setelah minggu `kini`."""
    senin = lp.awal_minggu(kini) + dt.timedelta(days=7)
    return lp.label_minggu(senin), senin.date(), senin.date() + dt.timedelta(days=6)


def susun_pesan(handle: str, rentang: str, ini: list, lalu: list, delapan: list, follower: dict,
                tanpa_metrik: int) -> str:
    s = statistik(ini)
    baris = [f"📸 Laporan performa Instagram {handle} — {rentang}", ""]
    if follower.get("awal") is None:
        baris.append(f"Follower: {lp.angka(follower['sekarang'])} (titik awal; penambahan tampil mulai laporan "
                     f"berikutnya)")
    else:
        baris.append(f"Follower: {lp.angka(follower['awal'])} → {lp.angka(follower['sekarang'])} "
                     f"({lp.selisih(follower['tambah'])})")
    if ini:
        baris.append(f"Ringkasan: {s['postingan']} postingan · reach {lp.angka(s['reach'])} · interaksi "
                     f"{lp.angka(s['interaksi'])} ({lp.persen(s['rasio'])}) · suka {lp.angka(s['likes'])} · "
                     f"komentar {lp.angka(s['comments'])} · disimpan {lp.angka(s['saved'])} · dibagikan "
                     f"{lp.angka(s['shares'])}")
        atas_reach = max(ini, key=lambda p: int(p.get("reach") or 0))
        atas_inter = max(ini, key=interaksi)
        baris += ["",
                  f"👀 Reach tertinggi: {atas_reach['topik']} ({atas_reach['rubrik']}, {atas_reach['hari']} "
                  f"{atas_reach['jam']}) — {lp.angka(atas_reach['reach'])}",
                  f"🏆 Interaksi terbanyak: {atas_inter['topik']} — {lp.angka(interaksi(atas_inter))} "
                  f"(disimpan {lp.angka(atas_inter['saved'])}, dibagikan {lp.angka(atas_inter['shares'])})"]
        if len(ini) > 1:
            sepi = min(ini, key=lambda p: int(p.get("reach") or 0))
            baris.append(f"📉 Paling sepi: {sepi['topik']} ({sepi['rubrik']}) — reach {lp.angka(sepi['reach'])}")
    else:
        baris.append("Belum ada postingan Instagram minggu ini.")
    if tanpa_metrik:
        baris.append(f"({tanpa_metrik} postingan belum punya data insight, tidak dihitung.)")
    if lalu:
        sl = statistik(lalu)
        baris += ["", f"Minggu lalu (angka final): {sl['postingan']} postingan · reach {lp.angka(sl['reach'])} · "
                      f"interaksi {lp.angka(sl['interaksi'])} ({lp.persen(sl['rasio'])})"]
    if delapan:
        baris += ["", f"Pola {MINGGU_POLA} minggu ({len(delapan)} postingan; rata-rata reach, rasio interaksi/reach, "
                      f"jumlah):"] + teks_pola(delapan)
        if len(delapan) < 6:
            baris.append("(Data masih sedikit; pola belum bisa disimpulkan dengan yakin.)")
    tautan = [p for p in sorted(ini, key=lambda p: -int(p.get("reach") or 0))[:3] if p.get("permalink")]
    if tautan:
        baris += ["", "Tautan 3 teratas:"] + [f"{n}. {p['permalink']}" for n, p in enumerate(tautan, 1)]
    return "\n".join(baris)


def petunjuk_rencana(con, akun: str, kini: dt.datetime) -> str:
    """Baris untuk agen (tidak dikirim ke pemilik): minggu tujuan, tanggal, dan slot yang bisa direncanakan."""
    label, senin, minggu = minggu_depan(kini)
    slot = ", ".join(f"{s} {r} {j}" for s, j, r in slot_akun(akun))
    ada = con.execute("SELECT 1 FROM ig_rencana WHERE akun = ? AND minggu = ?", (akun, label)).fetchone()
    return (f"[untuk agen] Rencana minggu {label} ({senin.isoformat()} s.d. {minggu.isoformat()}): "
            f"{'sudah ada (simpan ulang untuk mengganti)' if ada else 'belum ada'}. Slot: {slot}. "
            f"Simpan: laporan rencana-simpan --akun {akun} --minggu {label}")


def buat(con, akun: str, kini: dt.datetime) -> str:
    """Ambil data 8 minggu (metrik minggu ini & lalu diperbarui), simpan ringkasan, kembalikan pesan + petunjuk."""
    ig.AKUN = akun
    awal = lp.awal_minggu(kini)
    awal_lalu = awal - dt.timedelta(days=7)
    diambil = kini.isoformat(timespec="seconds")
    tanpa = simpan_postingan(con, akun, postingan_antrian(akun, awal_lalu, kini), diambil)
    awal_f = follower_lalu(con, akun, kini)
    n = catat_follower(con, akun, kini)
    follower = {"sekarang": n, "awal": awal_f, "tambah": None if awal_f is None else n - awal_f}
    ini, lalu = muat(con, akun, awal, kini), muat(con, akun, awal_lalu, awal)
    delapan = muat(con, akun, awal_pola(kini), kini)
    rentang = lp.rentang_teks(awal, awal + dt.timedelta(days=7))
    handle = antrian.handle_akun(akun)
    pesan = susun_pesan(handle, rentang, ini, lalu, delapan, follower, tanpa)
    label = lp.label_minggu(kini)
    ringkas = {"akun": akun, "handle": handle, "minggu": label, "rentang": rentang, "statistik": statistik(ini),
               "minggu_lalu": statistik(lalu), "follower": follower, "pola_8_minggu": pola(delapan),
               "postingan_8_minggu": len(delapan)}
    con.execute(
        """INSERT INTO ig_laporan (akun, minggu, dibuat, ringkasan) VALUES (?,?,?,?)
           ON CONFLICT(akun, minggu) DO UPDATE SET dibuat=excluded.dibuat, ringkasan=excluded.ringkasan""",
        (akun, label, diambil, json.dumps(ringkas, ensure_ascii=False)))
    con.commit()
    folder = lp.DIR / akun
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"ig-{label}.json").write_text(json.dumps(ringkas, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / f"ig-{label}.md").write_text(pesan + "\n", encoding="utf-8")
    return pesan + "\n\n" + petunjuk_rencana(con, akun, kini)


# ---------------------------------------------------------------- rencana konten

def validasi_rencana(data, akun: str, minggu: str) -> list:
    """Daftar kesalahan rencana (kosong = sah). minggu = label ISO tujuan, mis. 2026-W52."""
    if not isinstance(data, dict):
        return ["rencana harus objek JSON"]
    err = []
    if not str(data.get("fokus") or "").strip():
        err.append("fokus kosong")
    try:
        th, mg = minggu.split("-W")
        senin = dt.date.fromisocalendar(int(th), int(mg), 1)
    except ValueError:
        return err + [f"minggu tidak sah: {minggu} (mis. 2026-W52)"]
    tanggal_sah = {(senin + dt.timedelta(days=i)).isoformat() for i in range(7)}
    slot_sah = {s for s, _, _ in slot_akun(akun)}
    entri = data.get("slot")
    if not isinstance(entri, list) or not entri:
        return err + ["slot harus daftar berisi minimal satu entri"]
    lihat = set()
    for i, e in enumerate(entri, 1):
        if not isinstance(e, dict):
            err.append(f"slot {i}: harus objek")
            continue
        t, s = str(e.get("tanggal") or ""), str(e.get("slot") or "")
        if t not in tanggal_sah:
            err.append(f"slot {i}: tanggal {t or '(kosong)'} di luar minggu {minggu} "
                       f"({min(tanggal_sah)} s.d. {max(tanggal_sah)})")
        if s not in slot_sah:
            err.append(f"slot {i}: slot {s or '(kosong)'} bukan slot Instagram akun {akun} "
                       f"({', '.join(sorted(slot_sah))})")
        if not str(e.get("topik") or "").strip():
            err.append(f"slot {i}: topik kosong")
        if (t, s) in lihat:
            err.append(f"slot {i}: {t} {s} sudah ada di entri lain")
        lihat.add((t, s))
    if "catatan" in data and not (isinstance(data["catatan"], list)
                                   and all(isinstance(c, str) for c in data["catatan"])):
        err.append("catatan harus daftar teks")
    return err


def teks_rencana(akun: str, minggu: str, data: dict) -> str:
    rubrik = {s: r for s, _, r in slot_akun(akun)}
    baris = [f"🗓️ Rencana konten {antrian.handle_akun(akun)} minggu {minggu}", f"Fokus: {data['fokus'].strip()}"]
    for e in sorted(data["slot"], key=lambda e: (e["tanggal"], antrian.jam_tayang(e["slot"]))):
        hari = antrian.NAMA_HARI[(dt.date.fromisoformat(e["tanggal"]).weekday() + 1) % 7]
        baris.append(f"- {hari} {e['tanggal'][5:]} {antrian.jam_tayang(e['slot'])} {e['slot']} "
                     f"({rubrik.get(e['slot'], '')}): {e['topik'].strip()}"
                     + (f" — {e['alasan'].strip()}" if str(e.get("alasan") or "").strip() else ""))
    if data.get("catatan"):
        baris += ["Catatan:"] + [f"- {c}" for c in data["catatan"]]
    return "\n".join(baris)


def simpan_rencana(con, akun: str, minggu: str, data: dict) -> str:
    teks = teks_rencana(akun, minggu, data)
    con.execute(
        """INSERT INTO ig_rencana (akun, minggu, dibuat, rencana) VALUES (?,?,?,?)
           ON CONFLICT(akun, minggu) DO UPDATE SET dibuat=excluded.dibuat, rencana=excluded.rencana""",
        (akun, minggu, lp.sekarang().isoformat(timespec="seconds"), json.dumps(data, ensure_ascii=False)))
    con.commit()
    folder = lp.DIR / akun
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"rencana-{minggu}.md").write_text(teks + "\n", encoding="utf-8")
    return teks


def rencana_minggu(con, akun: str, minggu: str):
    r = con.execute("SELECT rencana FROM ig_rencana WHERE akun = ? AND minggu = ?", (akun, minggu)).fetchone()
    return json.loads(r["rencana"]) if r else None


def lihat_rencana(con, akun: str, tanggal: str, slot: str = "") -> str:
    """Rencana yang berlaku pada `tanggal` (minggu ISO-nya); dengan `slot`, hanya entri hari & slot itu."""
    minggu = lp.label_minggu(dt.datetime.combine(dt.date.fromisoformat(tanggal), dt.time(12), lp.WIB))
    data = rencana_minggu(con, akun, minggu)
    if not data:
        return f"Belum ada rencana konten {akun} untuk minggu {minggu}; pilih topik sendiri sesuai rubrik."
    if not slot:
        return teks_rencana(akun, minggu, data)
    cocok = [e for e in data["slot"] if e["tanggal"] == tanggal and e["slot"] == slot]
    if not cocok:
        return (f"Rencana minggu {minggu} tidak punya entri untuk {slot} {tanggal}; pilih topik sendiri sesuai "
                f"rubrik.\nFokus minggu ini: {data['fokus'].strip()}")
    e = cocok[0]
    return (f"Rencana {slot} {tanggal} (minggu {minggu}): {e['topik'].strip()}"
            + (f"\nAlasan: {e['alasan'].strip()}" if str(e.get("alasan") or "").strip() else "")
            + f"\nFokus minggu ini: {data['fokus'].strip()}")


def teks_pelajaran(con, akun_filter=None) -> list:
    """Bagian Instagram untuk pelajaran.md / `laporan ringkas`: pola 8 minggu, 4 laporan terakhir, rencana."""
    akun = [r["akun"] for r in con.execute("SELECT DISTINCT akun FROM ig_laporan ORDER BY akun")]
    akun = [x for x in akun if not akun_filter or x == akun_filter]
    out = []
    for nama in akun:
        out.append(f"## Instagram {antrian.handle_akun(nama)} (akun {nama})")
        delapan = muat(con, nama, awal_pola(lp.sekarang()), lp.sekarang() + dt.timedelta(days=1))
        if delapan:
            out += [f"Pola {MINGGU_POLA} minggu ({len(delapan)} postingan; rata-rata reach, rasio interaksi/reach, "
                    f"jumlah):"] + teks_pola(delapan)
        for r in con.execute("SELECT minggu, ringkasan FROM ig_laporan WHERE akun = ? ORDER BY minggu DESC LIMIT 4",
                             (nama,)):
            j = json.loads(r["ringkasan"])
            s, f = j["statistik"], j.get("follower") or {}
            out.append(f"- {r['minggu']}: {s['postingan']} postingan, reach {lp.angka(s['reach'])}, interaksi "
                       f"{lp.angka(s['interaksi'])} ({lp.persen(s['rasio'])})"
                       + (f", follower {lp.selisih(f['tambah'])}" if f.get("tambah") is not None else ""))
        minggu = lp.label_minggu(lp.sekarang())
        data = rencana_minggu(con, nama, minggu)
        if data:
            out += ["", teks_rencana(nama, minggu, data)]
        out.append("")
    return out
