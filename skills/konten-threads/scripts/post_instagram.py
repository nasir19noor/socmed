#!/usr/bin/env python3
"""Posting konten slot ke Instagram: satu gambar (rubrik pendek) atau carousel (rubrik panjang), JPEG 1080x1350.

  jalankan post_instagram --dari jam08             # slot jam08 hari ini (cron "Threads instagram ig10")
  jalankan post_instagram --dari jam08 --dry-run   # render slide + caption saja, tanpa upload/posting
  jalankan post_instagram --cek [--akun A]         # cek token, akun, kuota posting, masa berlaku token
  jalankan post_instagram --refresh-token [--akun A]   # tukar token jadi long-lived (butuh IG_APP_ID/SECRET)

Jadwal: antrian.JADWAL_IG (ig10 ← jam08 Deep Dive 10:00, ig19 ← jam16 Kisah Nyata 19:00, keduanya carousel);
cron-setup.sh membacanya lewat `antrian cron-ig`. Dua jenis slot sumber:
- slot IG saja (akun di antrian.NONAKTIF, mis. `bisnis`): konten dibuat khusus Instagram, cukup `disetujui`,
  tidak pernah ke Threads; slide dan caption tanpa sebutan Threads.
- cross-post (akun masih aktif di Threads): utas harus sudah `terposting` di Threads.
Akun Instagram = akun slot sumbernya. Env (~/.openclaw/.env), akun `bisnis` berakhiran
_BISNIS (akun utama tanpa akhiran): IG_USER_ID_BISNIS, IG_ACCESS_TOKEN_BISNIS, opsional IG_HASHTAG_BISNIS
("#a #b"), IG_APP_ID / IG_APP_SECRET (untuk --refresh-token), IMGBB_API_KEY (hosting gambar, sama dengan Threads).
Token = token Instagram API "Unified login" (diawali EAA…), jadi API-nya graph.facebook.com.

Slide: rubrik pendek = tepat satu gambar (gambar rubrik, atau satu kartu teks bila tidak ada gambar); teks
lengkapnya di caption. Rubrik panjang = gambar (bila ada) sebagai sampul, lalu satu slide teks per postingan
(postingan 1 menjadi sampul teks bila tidak ada gambar), lalu slide penutup "follow". Maks 10 slide.
Caption = postingan 1 + sumber + 3–5 hashtag (tag topik + IG_HASHTAG); ajakan "utas lengkap di Threads" hanya
bila akunnya masih aktif di Threads.

Anti posting ganda: status Instagram disimpan di slot sumber (kunci "ig", antrian.klaim_ig) sebelum apa pun
dikirim. Gagal sebelum publish → status dihapus (aman diulang); gagal saat/sesudah publish → `gagal`, tidak
diulang otomatis (pemilik cek Instagram, lalu `antrian ig-ulang --slot S`).
Kode keluar: 0 sukses, 2 dilewati (slot IG saja belum disetujui, Threads belum terposting, sudah/sedang diposting, akun nonaktif), 1 error.
"""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import antrian  # noqa: E402
import post_threads as pt  # noqa: E402

API = "https://graph.facebook.com/v21.0"
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "carousel.html"
FOLDER = antrian.DATA.parent / "instagram"
MAKS_SLIDE = 10
BATAS_CAPTION = 2200
MAKS_HASHTAG = 5
HASHTAG_BAWAAN = {"bisnis": "#teknologi #techindonesia #lantipai"}
# (aksen, aksen muda, dasar, tinta): varian palet teknologi, dipilih tetap per tanggal+slot.
PALET = [("#2457d6", "#d9e4ff", "#f3f6ff", "#0b1a3d"), ("#0f9d8a", "#c9f2ea", "#f0fbf8", "#062b26"),
         ("#7b2ff7", "#e6d9ff", "#f8f4ff", "#1a0b36"), ("#1e3a8a", "#dbe4f7", "#f5f7fb", "#0a1430"),
         ("#c2410c", "#fed7aa", "#fff7ed", "#3b1305")]

AKUN = antrian.AKUN_IG or antrian.AKUN_UTAMA  # akun Instagram bawaan (sumber JADWAL_IG pertama)


def nama_env(dasar: str, akun: str = None) -> str:
    akun = akun or AKUN
    return dasar if akun == antrian.AKUN_UTAMA else f"{dasar}_{akun.upper()}"


def env(dasar: str, wajib: bool = True) -> str:
    v = os.environ.get(nama_env(dasar), "").strip()
    if wajib and not v:
        sys.exit(f"Akun {AKUN}: {nama_env(dasar)} belum diisi di ~/.openclaw/.env (lihat README, Instagram)")
    return v


def token() -> str:
    return env("IG_ACCESS_TOKEN")


def user_id() -> str:
    return env("IG_USER_ID")


def punya_ig(akun: str) -> bool:
    return bool(os.environ.get(nama_env("IG_ACCESS_TOKEN", akun)) and os.environ.get(nama_env("IG_USER_ID", akun)))


def get(path: str, **param) -> dict:
    param["access_token"] = token()
    return pt.http("GET", f"{API}/{path}?{urllib.parse.urlencode(param)}")


def post(path: str, **data) -> dict:
    data["access_token"] = token()
    return pt.http("POST", f"{API}/{path}", data)


# ---------------------------------------------------------------- slide

def paragraf(teks: str) -> str:
    """Teks postingan → <p> per paragraf; URL dikecilkan (tidak bisa diklik di Instagram)."""
    out = []
    for p in re.split(r"\n\s*\n", teks.strip()):
        e = html.escape(p.strip()).replace("\n", "<br>")
        e = re.sub(r"(https?://\S+)", r'<span class="url">\1</span>', e)
        out.append(f"<p>{e}</p>")
    return "".join(out)


def threads_aktif_akun(akun: str = None) -> bool:
    """True bila akun masih aktif di Threads (tidak di antrian.NONAKTIF)."""
    return (akun or AKUN) not in antrian.NONAKTIF


def isi_slide(jenis: str, handle: str, label: str = "", nomor: str = "", teks: str = "", gambar: Path = None,
              geser: bool = True, threads_aktif: bool = None) -> str:
    h = html.escape(handle)
    if threads_aktif is None:
        threads_aktif = threads_aktif_akun()
    if jenis == "gambar":
        return f'<img class="gambar" src="{gambar.as_uri()}">'
    if jenis == "penutup":
        kalimat, kanal = (("untuk utas teknologi setiap hari.", "Threads · Instagram") if threads_aktif else
                          ("untuk konten teknologi setiap hari.", "Instagram"))
        return (f'<div class="teks"><div>Follow {h}</div><div class="kecil">{kalimat}<br>'
                f'Simpan &amp; bagikan bila bermanfaat.</div></div>'
                f'<div class="bawah"><span class="handle">{h}</span><span class="geser">{kanal}</span></div>')
    atas = (f'<div class="atas"><span class="label">{html.escape(label)}</span>' if label else '<div class="atas"><span></span>')
    atas += f'<span class="nomor">{html.escape(nomor)}</span></div>'
    bawah = f'<div class="bawah"><span class="handle">{h}</span><span class="geser">{"Geser →" if geser else ""}</span></div>'
    return f'<div class="pita"></div>{atas}<div class="teks">{paragraf(teks)}</div>{bawah}'


def format_opsi(o: dict, slot: str) -> str:
    """Format opsi (diisi antrian.validasi_opsi); cadangan: format rubrik slot."""
    return o.get("format") or ("panjang" if slot in antrian.SLOT_PANJANG else "pendek")


def susun_slide(o: dict, slot: str, handle: str, threads_aktif: bool = None) -> list:
    """Daftar (jenis, kwargs) slide.

    pendek: tepat satu slide (gambar rubrik bila ada, jika tidak satu kartu teks); teks lengkap ada di caption.
    panjang: sampul gambar/teks, satu slide per postingan, penutup; maks MAKS_SLIDE.
    """
    if threads_aktif is None:
        threads_aktif = threads_aktif_akun()
    posts = o["posts"]
    gbr = o.get("gambar")
    gbr = Path(os.path.expanduser(gbr)) if gbr and Path(os.path.expanduser(gbr)).exists() else None
    label = (antrian.RUBRIK.get(slot) or {}).get("nama") or o.get("kategori") or ""
    if format_opsi(o, slot) == "pendek":
        if gbr:
            return [("gambar", {"gambar": gbr})]
        return [("sampul", {"label": label, "teks": posts[0], "geser": False, "nomor": ""})]
    teks = posts[1:] if gbr else posts
    slide = [("gambar", {"gambar": gbr})] if gbr else []
    ruang = MAKS_SLIDE - len(slide) - 1  # sisakan satu untuk penutup
    if len(teks) > ruang:
        ruang += 1  # penutup dikorbankan dulu
        teks = teks[:ruang]
        penutup = False
    else:
        penutup = True
    for i, t in enumerate(teks):
        jenis = "sampul" if not gbr and i == 0 else "isi"
        slide.append((jenis, {"label": label if jenis == "sampul" else "", "teks": t,
                              "geser": i < len(teks) - 1 or penutup}))
    if penutup:
        slide.append(("penutup", {"threads_aktif": threads_aktif}))
    total = len(slide)
    for n, (_, kw) in enumerate(slide, 1):
        if "teks" in kw:
            kw["nomor"] = f"{n}/{total}"
    return slide


def render(slide: list, handle: str, folder: Path, kunci_palet: str) -> list:
    """Render tiap slide ke JPEG (Instagram hanya menerima JPEG) dengan Playwright."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("playwright belum terpasang di venv (pip install playwright && "
                           "python -m playwright install chromium)")
    aksen, muda, dasar, tinta = PALET[int(hashlib.md5(kunci_palet.encode()).hexdigest(), 16) % len(PALET)]
    tpl = TEMPLATE.read_text(encoding="utf-8")
    folder.mkdir(parents=True, exist_ok=True)
    for lama in folder.glob("slide-*.jpg"):
        lama.unlink()
    hasil = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350})
        for n, (jenis, kw) in enumerate(slide, 1):
            halaman = (tpl.replace("{{AKSEN}}", aksen).replace("{{MUDA}}", muda).replace("{{DASAR}}", dasar)
                       .replace("{{TINTA}}", tinta).replace("{{JENIS}}", jenis)
                       .replace("{{ISI}}", isi_slide(jenis, handle, **kw)))
            hp = Path(tmp) / f"slide-{n}.html"
            hp.write_text(halaman, encoding="utf-8")
            pg.goto(hp.as_uri())
            try:
                pg.wait_for_function("window.__siap === true", timeout=10000)
            except Exception:
                pass  # font online gagal dimuat → font cadangan
            out = folder / f"slide-{n:02d}.jpg"
            pg.screenshot(path=str(out), type="jpeg", quality=92, clip={"x": 0, "y": 0, "width": 1080, "height": 1350})
            hasil.append(out)
        b.close()
    return hasil


# ---------------------------------------------------------------- caption

def hashtag(o: dict) -> list:
    tag = re.sub(r"[^\w]", "", (o.get("tag") or ""), flags=re.UNICODE)
    calon = ([f"#{tag}"] if tag else []) + (os.environ.get(nama_env("IG_HASHTAG")) or HASHTAG_BAWAAN.get(AKUN, "")).split()
    hasil, lihat = [], set()
    for h in calon:
        h = "#" + h.lstrip("#")
        if len(h) > 1 and h.lower() not in lihat:
            lihat.add(h.lower())
            hasil.append(h)
    return hasil[:MAKS_HASHTAG]


def caption(o: dict, carousel: bool, threads_aktif: bool = None) -> str:
    if threads_aktif is None:
        threads_aktif = threads_aktif_akun()
    bagian = [o["posts"][0].strip()]
    if carousel:
        bagian.append("👉 Geser untuk baca selengkapnya.")
    sumber = [u for u in o.get("sumber") or [] if str(u).startswith("http")][:3]
    if sumber:
        bagian.append("Sumber:\n" + "\n".join(sumber))
    if threads_aktif:
        bagian.append(f"Utas lengkapnya juga di Threads {antrian.handle_akun(AKUN)}.")
    tag = " ".join(hashtag(o))
    teks = "\n\n".join(bagian)
    maks = BATAS_CAPTION - len(tag) - 2
    if len(teks) > maks:
        teks = teks[:maks - 1].rstrip() + "…"
    return f"{teks}\n\n{tag}" if tag else teks


# ---------------------------------------------------------------- posting

def tunggu_siap(cid: str, maks: int = 90) -> None:
    for _ in range(maks // 3):
        st = get(cid, fields="status_code,status").get("status_code")
        if st in ("FINISHED", "PUBLISHED"):
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Container Instagram {cid} {st}")
        time.sleep(3)
    raise RuntimeError(f"Container Instagram {cid} belum siap setelah {maks} detik")


def terbitkan(urls: list, teks: str, jejak: dict) -> str:
    if len(urls) == 1:
        cid = post(f"{user_id()}/media", image_url=urls[0], caption=teks)["id"]
    else:
        anak = []
        for u in urls:
            anak.append(post(f"{user_id()}/media", image_url=u, is_carousel_item="true")["id"])
        for c in anak:
            tunggu_siap(c)
        cid = post(f"{user_id()}/media", media_type="CAROUSEL", children=",".join(anak), caption=teks)["id"]
    tunggu_siap(cid)
    jejak["terbit"] = True  # sejak publish dikirim, postingan mungkin sudah tayang
    return post(f"{user_id()}/media_publish", creation_id=cid)["id"]


def jalankan(slot: str, tanggal: str, dry: bool) -> None:
    global AKUN
    s = antrian.muat(tanggal)["slot"].get(slot)
    status = (s or {}).get("status", "kosong")
    ig_saja = antrian.slot_ig_saja(slot)
    if ig_saja:
        # Akun nonaktif di Threads: konten dibuat khusus Instagram, cukup `disetujui`.
        if status != "disetujui":
            print(f"Slot {slot} ({tanggal}) belum punya konten disetujui (status {status}); Instagram dilewati.")
            sys.exit(2)
    elif status != "terposting":
        print(f"Slot {slot} ({tanggal}) belum terposting di Threads (status {status}); Instagram dilewati.")
        sys.exit(2)
    AKUN = antrian.akun_slot(s)
    if AKUN in antrian.NONAKTIF and not ig_saja:
        print(f"Akun {AKUN} nonaktif, Instagram dilewati."); sys.exit(2)
    if not dry:
        token(), user_id()  # cek env sebelum klaim
    o = s["opsi"][s["disetujui"] - 1]
    handle = antrian.handle_akun(AKUN)
    threads_aktif = AKUN not in antrian.NONAKTIF
    slide = susun_slide(o, slot, handle, threads_aktif)
    teks = caption(o, len(slide) > 1, threads_aktif)
    folder = FOLDER / f"{tanggal}_{slot}"

    if dry:
        file = render(slide, handle, folder, f"{tanggal}{slot}")
        print(f"[DRY-RUN] {slot} → Instagram {handle} ({AKUN}), {len(file)} slide di {folder}")
        print(f"--- caption ({len(teks)} karakter)\n{teks}")
        return

    antrian.klaim_ig(tanggal, slot)
    jejak = {"terbit": False}
    try:
        file = render(slide, handle, folder, f"{tanggal}{slot}")
        urls = [pt.unggah_gambar(str(f)) for f in file]
        mid = terbitkan(urls, teks, jejak)
    except BaseException as e:
        if not jejak["terbit"]:
            antrian.ubah_ig(tanggal, slot, status=None)  # belum ada yang tayang: aman diulang
            raise
        antrian.ubah_ig(tanggal, slot, status="gagal", galat=str(e)[:500])
        raise RuntimeError(f"Instagram slot {slot} gagal saat publish ({e}). Status 'gagal': JANGAN dijalankan "
                           f"ulang — cek {handle} di Instagram, lalu bila belum tayang `antrian ig-ulang --slot {slot}`."
                           ) from None
    try:
        link = get(mid, fields="permalink").get("permalink", "")
    except Exception:
        link = ""
    antrian.ubah_ig(tanggal, slot, status="terposting", media_id=mid, tautan=link, slide=len(file),
                    diposting=dt.datetime.now(antrian.WIB).isoformat(timespec="seconds"))
    shutil.rmtree(folder, ignore_errors=True)  # slide sudah di imgbb/Instagram; dry-run & gagal tetap disimpan
    bentuk = f"carousel {len(file)} slide" if len(file) > 1 else "1 gambar"
    print(f"✅ Instagram {handle}: {bentuk} dari {slot}: {link or mid}")


# ---------------------------------------------------------------- cek, token, laporan

def cek() -> None:
    r = get(user_id(), fields="id,username,followers_count,media_count")
    print(f"Token OK. Akun {AKUN}: @{r.get('username')} id={r.get('id')} follower={r.get('followers_count')} "
          f"media={r.get('media_count')}")
    q = get(f"{user_id()}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    print(f"Kuota posting: {q.get('quota_usage')}/{(q.get('config') or {}).get('quota_total')} per 24 jam")
    try:
        d = pt.http("GET", f"{API}/debug_token?" + urllib.parse.urlencode(
            {"input_token": token(), "access_token": token()}))["data"]
        exp = d.get("expires_at") or 0
        print("Token berlaku: " + ("tanpa batas" if not exp else
                                   dt.datetime.fromtimestamp(exp, antrian.WIB).strftime("%Y-%m-%d %H:%M WIB")))
        print("Izin: " + ", ".join(d.get("scopes") or []))
    except Exception as e:
        print(f"(masa berlaku token tidak bisa dicek: {e})")


def refresh() -> None:
    app, rahasia = os.environ.get("IG_APP_ID"), os.environ.get("IG_APP_SECRET")
    if not (app and rahasia):
        sys.exit("Isi IG_APP_ID dan IG_APP_SECRET (App settings → Basic) di ~/.openclaw/.env")
    r = pt.http("GET", f"{API}/oauth/access_token?" + urllib.parse.urlencode(
        {"grant_type": "fb_exchange_token", "client_id": app, "client_secret": rahasia, "fb_exchange_token": token()}))
    kunci = nama_env("IG_ACCESS_TOKEN")
    teks = pt.ENV_FILE.read_text() if pt.ENV_FILE.exists() else ""
    baris = [b for b in teks.splitlines() if not b.startswith(f"{kunci}=")] + [f"{kunci}={r['access_token']}"]
    pt.ENV_FILE.write_text("\n".join(baris) + "\n")
    hari = int(r.get("expires_in") or 0) // 86400
    print(f"Token Instagram akun {AKUN} diperbarui" + (f", berlaku ±{hari} hari." if hari else "."))


def nilai(item: dict) -> int:
    if "total_value" in item:
        return int(item["total_value"].get("value") or 0)
    v = item.get("values") or [{}]
    return int(v[-1].get("value") or 0)


def angka(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def laporan(akun: str, mulai: dt.datetime, akhir: dt.datetime, label: str) -> str:
    """Blok laporan mingguan Instagram satu akun (dipanggil laporan.py buat). Angka langsung dari API."""
    global AKUN
    AKUN = akun
    baris = []
    tgl = mulai.date()
    while tgl <= akhir.date():
        for slot, s in antrian.muat(tgl.isoformat())["slot"].items():
            ig = s.get("ig") or {}
            if ig.get("status") == "terposting" and ig.get("media_id") and antrian.akun_slot(s) == akun:
                o = s["opsi"][s["disetujui"] - 1]
                m = {"reach": 0, "likes": 0, "comments": 0, "saved": 0, "shares": 0}
                try:
                    for it in get(f"{ig['media_id']}/insights", metric=",".join(m)).get("data", []):
                        m[it["name"]] = nilai(it)
                except Exception:
                    pass  # postingan dihapus / insight belum tersedia
                baris.append((tgl.isoformat(), slot, o.get("topik") or o["posts"][0][:50], ig.get("tautan", ""), m))
        tgl += dt.timedelta(days=1)
    u = get(user_id(), fields="followers_count")
    handle = antrian.handle_akun(akun)
    out = [f"📸 Laporan Instagram {handle} — {label}", f"Follower: {angka(int(u.get('followers_count') or 0))}"]
    if not baris:
        out.append("Belum ada postingan minggu ini.")
        return "\n".join(out)
    tot = {k: sum(b[4][k] for b in baris) for k in ("reach", "likes", "comments", "saved", "shares")}
    out.append(f"{len(baris)} postingan · reach {angka(tot['reach'])} · suka {angka(tot['likes'])} · komentar "
               f"{angka(tot['comments'])} · disimpan {angka(tot['saved'])} · dibagikan {angka(tot['shares'])}")
    out.append("\nTeratas (reach):")
    for i, (t, slot, topik, link, m) in enumerate(sorted(baris, key=lambda b: -b[4]["reach"])[:3], 1):
        out.append(f"{i}. {topik} ({t}, {slot}) — reach {angka(m['reach'])}, disimpan {angka(m['saved'])}"
                   + (f"\n   {link}" if link else ""))
    return "\n".join(out)


def main():
    pt.muat_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dari", type=antrian.slot_type,
                    help="Slot sumber: slot IG saja (disetujui) atau slot Threads (sudah terposting)")
    ap.add_argument("--tanggal", default=antrian.hari_ini())
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cek", action="store_true")
    ap.add_argument("--refresh-token", action="store_true")
    ap.add_argument("--akun", type=antrian.akun_type, default=antrian.AKUN_IG or antrian.AKUN_UTAMA,
                    help="Akun untuk --cek / --refresh-token (--dari memakai akun slotnya)")
    a = ap.parse_args()
    global AKUN
    AKUN = a.akun
    try:
        if a.cek:
            cek()
        elif a.refresh_token:
            refresh()
        elif a.dari:
            jalankan(a.dari, a.tanggal, a.dry_run)
        else:
            ap.print_help()
    except RuntimeError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
