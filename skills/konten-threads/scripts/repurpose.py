#!/usr/bin/env python3
"""Repurpose: satu artikel atau video YouTube → utas Threads, carousel Instagram, skrip Reels, dan newsletter.

  jalankan repurpose ambil <url>                      ambil teks sumber (artikel: HTML → teks; YouTube: subtitle
                                                      lewat yt-dlp), simpan, cetak id + teksnya
  jalankan repurpose ambil <url> --judul "…" < teks.txt
                                                      sumber dari stdin (halaman yang tidak bisa diambil skrip,
                                                      mis. butuh JavaScript; agen membacanya dengan alatnya sendiri)
  jalankan repurpose simpan <id> [--tanggal D] < hasil.json
                                                      validasi keempat keluaran, tulis berkasnya, simpan carousel ke
                                                      antrian slot rp1 (menunggu persetujuan di Telegram)
  jalankan repurpose kirim <id> [--dry-run]           kirim utas, skrip Reels, newsletter (berkas .md) ke Telegram,
                                                      lalu pratinjau carousel + tombol Setuju/Revisi/Buang
  jalankan repurpose daftar                           10 repurpose terakhir

hasil.json:
  {"utas":       {"posts": ["…", …]},                                 3–10 postingan, masing-masing ≤ 500 karakter
   "carousel":   {"topik", "kategori", "tag", "posts": [4–7], "sumber": [url], "gambar"?, "format": "panjang"},
   "reels":      {"judul", "durasi": 15–90 (detik), "adegan": [{"waktu": "0-3", "visual", "narasi",
                  "teks_layar"?}, …] (≥ 3), "caption"},
   "newsletter": {"subjek" (≤ 90), "pratinjau" (≤ 150), "isi" (Markdown, ≥ 300 karakter)}}
URL sumber wajib muncul di utas, di `sumber` carousel, di caption Reels, dan di isi newsletter.

Hanya carousel yang bisa tayang (Instagram slot rp1, 17.00 WIB, atau langsung bila disetujui setelah jam itu); utas
(Threads nonaktif), skrip Reels, dan newsletter dikirim sebagai teks/berkas siap pakai — tidak dipublikasikan.
Data: $KONTEN_DATA_DIR/../repurpose/<id>/ (sumber.json, hasil.json, utas.md, reels.md, newsletter.md).
Kode keluar: 0 berhasil, 1 error/validasi gagal, 2 tidak ada yang dikirim.
"""
import argparse
import contextlib
import html
import io
import ipaddress
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import antrian

DIR = antrian.DATA.parent / "repurpose"
SLOT = antrian.REPURPOSE[0]
UA = "Mozilla/5.0 (X11; Linux x86_64) konten-threads/1.26 (Hermes Agent skill; repurpose)"
MAKS_UNDUH = 5 * 1024 * 1024
MIN_TEKS = 400
MAKS_CETAK = 60000
POLA_YOUTUBE = re.compile(r"^https?://(www\.|m\.)?(youtube\.com/(watch\?|shorts/|live/)|youtu\.be/)", re.I)


# ---------------------------------------------------------------- mengambil sumber

def cek_url(url: str) -> str:
    """Hanya http(s) ke host publik (bukan localhost / jaringan privat)."""
    u = urllib.parse.urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"URL harus http(s): {url}")
    try:
        alamat = {i[4][0] for i in socket.getaddrinfo(u.hostname, None)}
    except socket.gaierror:
        raise ValueError(f"host tidak ditemukan: {u.hostname}")
    for a in alamat:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"host {u.hostname} mengarah ke alamat lokal/privat ({a}), ditolak")
    return url.strip()


def unduh(url: str) -> tuple:
    """(teks, content-type) dari URL, maks MAKS_UNDUH byte."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "id,en;q=0.8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(MAKS_UNDUH + 1)
            jenis = r.headers.get("Content-Type", "")
            charset = r.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} saat mengambil {url}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"gagal mengambil {url}: {e.reason}") from None
    if len(data) > MAKS_UNDUH:
        raise RuntimeError(f"halaman lebih dari {MAKS_UNDUH // 1024 // 1024} MB")
    return data.decode(charset, errors="replace"), jenis


class _Pengurai(HTMLParser):
    """Teks bacaan dari HTML: judul + paragraf/judul/daftar di <article>/<main> (atau <body>)."""
    LEWATI = {"script", "style", "noscript", "nav", "footer", "aside", "header", "form", "svg", "figure", "button"}
    BLOK = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.judul, self.og_judul, self._di_judul = "", "", False
        self.lewati = 0
        self.wadah = {"article": [], "main": [], "body": []}
        self._dalam = {"article": 0, "main": 0, "body": 0}
        self._blok, self._buf = None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("property") == "og:title":
            self.og_judul = a.get("content") or ""
        if tag == "title":
            self._di_judul = True
        if tag in self.LEWATI:
            self.lewati += 1
        if tag in self._dalam:
            self._dalam[tag] += 1
        if tag in self.BLOK and not self.lewati:
            self._tutup()
            self._blok = tag
        if tag == "br" and self._blok:
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._di_judul = False
        if tag in self.LEWATI and self.lewati:
            self.lewati -= 1
        if tag == self._blok:
            self._tutup()
        if tag in self._dalam and self._dalam[tag]:
            self._dalam[tag] -= 1

    def handle_data(self, data):
        if self._di_judul:
            self.judul += data
        elif self._blok and not self.lewati:
            self._buf.append(data)

    def _tutup(self):
        if self._blok:
            t = re.sub(r"[ \t\r\f\v]+", " ", "".join(self._buf)).strip()
            if len(t) > 1:
                if self._blok.startswith("h"):
                    t = "## " + t
                elif self._blok == "li":
                    t = "- " + t
                for w, n in self._dalam.items():
                    if n:
                        self.wadah[w].append(t)
        self._blok, self._buf = None, []


def teks_artikel(isi_html: str) -> tuple:
    """(judul, teks) dari HTML artikel."""
    p = _Pengurai()
    p.feed(isi_html)
    p.close()
    p._tutup()
    paragraf = next((p.wadah[w] for w in ("article", "main", "body") if sum(map(len, p.wadah[w])) >= MIN_TEKS),
                    p.wadah["body"])
    judul = html.unescape((p.og_judul or p.judul).strip())
    return judul, "\n\n".join(paragraf)


def teks_vtt(vtt: str) -> str:
    """Subtitle WebVTT → teks bersambung (cap waktu, tag, dan baris ganda auto-caption dibuang)."""
    hasil, terakhir = [], ""
    for baris in vtt.splitlines():
        b = baris.strip()
        if not b or b == "WEBVTT" or "-->" in b or b.isdigit() or b.startswith(("NOTE", "Kind:", "Language:")):
            continue
        b = html.unescape(re.sub(r"<[^>]+>", "", b)).strip()
        if b and b != terakhir:
            hasil.append(b)
            terakhir = b
    return " ".join(hasil)


def teks_youtube(url: str) -> tuple:
    """(judul, teks, info) dari subtitle video (manual dulu, lalu otomatis; id lalu en). Butuh yt-dlp di venv."""
    try:
        import yt_dlp
    except ImportError:
        raise RuntimeError("yt-dlp belum terpasang di venv (pip install yt-dlp). Atau kirim transkripnya lewat "
                           "stdin: repurpose ambil <url> --judul \"…\" < transkrip.txt") from None
    opsi = {"skip_download": True, "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opsi) as ydl:
        info = ydl.extract_info(url, download=False)
    for kumpulan in (info.get("subtitles") or {}, info.get("automatic_captions") or {}):
        for bahasa in ("id", "en", *kumpulan):
            pilihan = [f for f in kumpulan.get(bahasa) or [] if f.get("ext") == "vtt"]
            if pilihan:
                teks = teks_vtt(unduh(pilihan[0]["url"])[0])
                if teks:
                    return info.get("title") or "", teks, {"kanal": info.get("channel") or info.get("uploader"),
                                                          "durasi": info.get("duration"), "bahasa": bahasa}
    raise RuntimeError("video ini tidak punya subtitle/teks otomatis. Kirim transkripnya lewat stdin: "
                       "repurpose ambil <url> --judul \"…\" < transkrip.txt")


# ---------------------------------------------------------------- penyimpanan

def id_baru(tanggal: str) -> str:
    n = 1
    while (DIR / f"{tanggal}-{n:02d}").exists():
        n += 1
    return f"{tanggal}-{n:02d}"


def folder(rid: str) -> Path:
    f = DIR / rid
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}", rid) or not (f / "sumber.json").exists():
        sys.exit(f"Repurpose {rid} tidak ada (lihat `repurpose daftar`).")
    return f


def muat_sumber(rid: str) -> dict:
    return json.loads((folder(rid) / "sumber.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- validasi

def validasi(hasil, url: str) -> list:
    if not isinstance(hasil, dict):
        return ["hasil harus objek JSON"]
    err = []
    ada_url = lambda teks: url in str(teks)  # noqa: E731

    u = hasil.get("utas") or {}
    posts = u.get("posts") if isinstance(u, dict) else None
    if not isinstance(posts, list) or not 3 <= len(posts) <= 10 or not all(isinstance(p, str) and p.strip()
                                                                              for p in posts):
        err.append("utas.posts: 3–10 postingan teks")
    else:
        err += [f"utas postingan {i}: {n} karakter (> {antrian.BATAS})"
                for i, p in enumerate(posts, 1) for n in [antrian.panjang_threads(p)] if n > antrian.BATAS]
        if not any(ada_url(p) for p in posts):
            err.append("utas: URL sumber wajib disebut (biasanya di postingan terakhir)")

    c = hasil.get("carousel")
    if not isinstance(c, dict):
        err.append("carousel: wajib objek opsi (topik, kategori, tag, posts, sumber)")
    else:
        c.setdefault("format", "panjang")
        err += [e.replace("opsi 1", "carousel") for e in antrian.validasi_opsi(c, SLOT, 1)]
        if url not in [str(x) for x in c.get("sumber") or []]:
            err.append("carousel.sumber: wajib memuat URL sumber")
        if not str(c.get("topik") or "").strip():
            err.append("carousel.topik kosong")

    r = hasil.get("reels")
    if not isinstance(r, dict):
        err.append("reels: wajib objek (judul, durasi, adegan, caption)")
    else:
        if not str(r.get("judul") or "").strip():
            err.append("reels.judul kosong")
        d = r.get("durasi")
        if not isinstance(d, int) or not 15 <= d <= 90:
            err.append("reels.durasi: bilangan bulat 15–90 (detik)")
        adegan = r.get("adegan")
        if not isinstance(adegan, list) or len(adegan) < 3:
            err.append("reels.adegan: minimal 3 adegan")
        else:
            for i, a in enumerate(adegan, 1):
                if not isinstance(a, dict) or not all(str(a.get(k) or "").strip() for k in ("waktu", "visual",
                                                                                          "narasi")):
                    err.append(f"reels.adegan {i}: wajib waktu, visual, narasi")
        if not ada_url(r.get("caption")):
            err.append("reels.caption: wajib menyebut URL sumber")

    n = hasil.get("newsletter")
    if not isinstance(n, dict):
        err.append("newsletter: wajib objek (subjek, pratinjau, isi)")
    else:
        if not 1 <= len(str(n.get("subjek") or "").strip()) <= 90:
            err.append("newsletter.subjek: 1–90 karakter")
        if not 1 <= len(str(n.get("pratinjau") or "").strip()) <= 150:
            err.append("newsletter.pratinjau: 1–150 karakter")
        isi = str(n.get("isi") or "")
        if len(isi.strip()) < 300:
            err.append("newsletter.isi: minimal 300 karakter")
        if not ada_url(isi):
            err.append("newsletter.isi: wajib menyebut URL sumber")

    semua = json.dumps(hasil, ensure_ascii=False)
    dalil = antrian.DALIL.search(semua)
    if dalil:
        err.append(f"tidak boleh memuat ayat Al-Qur'an atau hadis (ditemukan \"{dalil.group(0)}\")")
    return err


# ---------------------------------------------------------------- berkas keluaran

def md_utas(sumber: dict, posts: list) -> str:
    out = [f"# Utas Threads — {sumber['judul']}", f"Sumber: {sumber['url']}", ""]
    for i, p in enumerate(posts, 1):
        out += [f"**{i}/{len(posts)}**", p.strip(), ""]
    return "\n".join(out)


def md_reels(sumber: dict, r: dict) -> str:
    out = [f"# Skrip Reels — {r['judul']}", f"Durasi: ±{r['durasi']} detik · Sumber: {sumber['url']}", ""]
    for i, a in enumerate(r["adegan"], 1):
        out.append(f"{i}. [{a['waktu']} dtk] Visual: {a['visual']}")
        out.append(f"   Narasi: {a['narasi']}")
        if str(a.get("teks_layar") or "").strip():
            out.append(f"   Teks di layar: {a['teks_layar']}")
    out += ["", "Caption:", r["caption"].strip()]
    return "\n".join(out)


def md_newsletter(n: dict) -> str:
    return f"Subjek: {n['subjek'].strip()}\nPratinjau: {n['pratinjau'].strip()}\n\n---\n\n{n['isi'].strip()}\n"


# ---------------------------------------------------------------- perintah

def cmd_ambil(a) -> int:
    tanggal = antrian.hari_ini()
    try:
        url = cek_url(a.url)
    except ValueError as e:
        sys.exit(f"❌ {e}")
    info = {}
    if a.judul is not None or a.stdin:
        teks, judul, jenis = sys.stdin.read().strip(), (a.judul or "").strip(), "teks-manual"
    elif POLA_YOUTUBE.match(url):
        judul, teks, info = teks_youtube(url)
        jenis = "youtube"
    else:
        isi, ctype = unduh(url)
        if "html" not in ctype and "<html" not in isi[:2000].lower():
            sys.exit(f"❌ {url} bukan halaman HTML ({ctype or 'jenis tidak diketahui'}).")
        judul, teks = teks_artikel(isi)
        jenis = "artikel"
    if len(teks) < MIN_TEKS:
        sys.exit(f"❌ Teks yang terambil terlalu pendek ({len(teks)} karakter; halaman mungkin butuh JavaScript, "
                 f"berbayar, atau bukan artikel). Baca halamannya dengan alatmu sendiri, lalu kirim teksnya: "
                 f"repurpose ambil {url} --judul \"…\" < teks.txt")
    rid = id_baru(tanggal)
    f = DIR / rid
    f.mkdir(parents=True, exist_ok=True)
    sumber = {"id": rid, "url": url, "judul": judul or url, "jenis": jenis, "teks": teks, "info": info,
              "diambil": antrian.dt.datetime.now(antrian.WIB).isoformat(timespec="seconds")}
    (f / "sumber.json").write_text(json.dumps(sumber, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"ID: {rid}\nJenis: {jenis}\nJudul: {sumber['judul']}\nURL: {url}\nPanjang teks: {len(teks)} karakter"
          + (f"\nKanal: {info.get('kanal')}" if info.get("kanal") else ""))
    print(f"--- teks sumber{' (dipotong; lengkapnya di ' + str(f / 'sumber.json') + ')' if len(teks) > MAKS_CETAK else ''}")
    print(teks[:MAKS_CETAK])
    return 0


def cmd_simpan(a) -> int:
    sumber = muat_sumber(a.id)
    try:
        hasil = json.loads(sys.stdin.read())
    except json.JSONDecodeError as e:
        sys.exit(f"JSON tidak valid: {e}")
    err = validasi(hasil, sumber["url"])
    if err:
        sys.exit("GAGAL VALIDASI:\n- " + "\n- ".join(err))
    # Carousel → antrian slot rp1 (menunggu persetujuan Telegram), lewat `antrian simpan` agar aturannya sama.
    hasil["carousel"]["repurpose"] = a.id
    keluar = simpan_carousel(hasil["carousel"], a.tanggal)
    f = folder(a.id)
    hasil["tanggal_carousel"] = a.tanggal
    (f / "hasil.json").write_text(json.dumps(hasil, ensure_ascii=False, indent=2), encoding="utf-8")
    (f / "utas.md").write_text(md_utas(sumber, hasil["utas"]["posts"]) + "\n", encoding="utf-8")
    (f / "reels.md").write_text(md_reels(sumber, hasil["reels"]) + "\n", encoding="utf-8")
    (f / "newsletter.md").write_text(md_newsletter(hasil["newsletter"]), encoding="utf-8")
    print(keluar)
    print(f"Tersimpan: repurpose {a.id} — utas {len(hasil['utas']['posts'])} postingan, carousel "
          f"{len(hasil['carousel']['posts'])} postingan (slot {SLOT} {a.tanggal}), Reels {hasil['reels']['durasi']} "
          f"detik, newsletter \"{hasil['newsletter']['subjek']}\". Berkas di {f}")
    return 0


def simpan_carousel(o: dict, tanggal: str) -> str:
    """`antrian simpan --slot rp1` di proses ini (stdin diganti). Gagal → keluar dengan pesan antrian."""
    lama_stdin, tangkap = sys.stdin, io.StringIO()
    sys.stdin = io.StringIO(json.dumps({"opsi": [o]}, ensure_ascii=False))
    try:
        with contextlib.redirect_stdout(tangkap):
            antrian.cmd_simpan(argparse.Namespace(slot=SLOT, tanggal=tanggal, akun=None, jadwal=""))
    except SystemExit as e:
        sys.exit(f"Carousel tidak tersimpan ke antrian: {e.code}")
    finally:
        sys.stdin = lama_stdin
    return tangkap.getvalue().strip()


def teks_utas(posts: list) -> str:
    return "🧵 Utas Threads (salin satu per satu)\n\n" + "\n\n".join(
        f"{i}/{len(posts)}\n{p.strip()}" for i, p in enumerate(posts, 1))


def cmd_kirim(a) -> int:
    import telegram
    sumber = muat_sumber(a.id)
    f = folder(a.id)
    if not (f / "hasil.json").exists():
        sys.exit(f"Repurpose {a.id} belum disimpan (`repurpose simpan {a.id}`).")
    hasil = json.loads((f / "hasil.json").read_text(encoding="utf-8"))
    tanggal = hasil.get("tanggal_carousel") or antrian.hari_ini()
    pesan = [f"♻️ Repurpose {a.id}: {sumber['judul']}\n{sumber['url']}\n\nIsi: utas Threads (teks siap pakai — Threads "
             f"nonaktif), skrip Reels, newsletter (berkas), dan carousel Instagram (perlu Setuju; tayang "
             f"{antrian.jam_tayang(SLOT)} WIB {tanggal}).",
             teks_utas(hasil["utas"]["posts"]),
             "🎬 " + md_reels(sumber, hasil["reels"]).lstrip("# ")]
    n = hasil["newsletter"]
    keterangan = f"📰 Newsletter — Subjek: {n['subjek']}\nPratinjau: {n['pratinjau']}"
    if a.dry_run:
        for p in pesan:
            print(f"[DRY-RUN] pesan ({len(telegram.pecah(p))} bagian):\n{p}\n")
        print(f"[DRY-RUN] dokumen {f / 'newsletter.md'} — {keterangan}")
    else:
        chat = telegram.env("THREADS_TELEGRAM")
        for p in pesan:
            telegram.kirim_teks(chat, p)
        telegram.kirim_dokumen(chat, f / "newsletter.md", keterangan)
        print(f"Terkirim: repurpose {a.id} (utas, Reels, newsletter).")
    s = antrian.muat(tanggal)["slot"].get(SLOT) or {}
    if s.get("status") == "menunggu" and (s.get("opsi") or [{}])[0].get("repurpose") == a.id:
        chat = "-" if a.dry_run else telegram.env("THREADS_TELEGRAM")
        telegram.kirim_draf(SLOT, tanggal, chat, a.dry_run)
        telegram.kirim_tombol(tanggal, chat, a.dry_run)
    else:
        print(f"Carousel {SLOT} {tanggal} bukan draf repurpose {a.id} yang menunggu (status "
              f"{s.get('status', 'kosong')}); pratinjau carousel tidak dikirim.")
    return 0


def cmd_daftar(a) -> int:
    ada = sorted((p for p in DIR.glob("*/sumber.json")), reverse=True)[:10] if DIR.exists() else []
    if not ada:
        print("Belum ada repurpose.")
        return 0
    for p in ada:
        s = json.loads(p.read_text(encoding="utf-8"))
        tanda = "tersimpan" if (p.parent / "hasil.json").exists() else "baru diambil"
        print(f"{s['id']} [{s['jenis']}, {tanda}] {s['judul']} — {s['url']}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ambil")
    p.add_argument("url")
    p.add_argument("--judul", default=None, help="judul sumber; dengan ini teks sumber dibaca dari stdin")
    p.add_argument("--stdin", action="store_true", help="baca teks sumber dari stdin (tanpa --judul)")
    p.set_defaults(fn=cmd_ambil)
    p = sub.add_parser("simpan")
    p.add_argument("id")
    p.add_argument("--tanggal", default=antrian.hari_ini(), help="tanggal tayang carousel (bawaan hari ini)")
    p.set_defaults(fn=cmd_simpan)
    p = sub.add_parser("kirim")
    p.add_argument("id")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_kirim)
    p = sub.add_parser("daftar")
    p.set_defaults(fn=cmd_daftar)
    a = ap.parse_args(argv)
    try:
        sys.exit(a.fn(a))
    except RuntimeError as e:
        sys.exit(f"❌ {e}")


if __name__ == "__main__":
    main()
