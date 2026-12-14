"""Uji repurpose.py: ambil sumber, validasi 4 keluaran, carousel ke slot rp1, kirim ke Telegram. Tanpa jaringan."""
import io
import json
import socket
import sys

import pytest

import antrian
import repurpose
import telegram

URL = "https://contoh.com/artikel/ai-agen"
PARAGRAF = "Agen AI kini bisa menjalankan tugas bertahap di komputer tanpa campur tangan manusia. " * 3

HTML = f"""<html><head><title>Judul tab</title><meta property="og:title" content="Agen AI &amp; masa depan kerja">
<script>var iklan = 1;</script></head><body>
<nav><p>Menu navigasi yang tidak penting dan panjang sekali untuk mengecoh pengurai teks artikel</p></nav>
<article><h1>Agen AI &amp; masa depan kerja</h1><p>{PARAGRAF}</p><ul><li>Poin satu</li><li>Poin dua</li></ul>
<p>{PARAGRAF}</p><aside><p>Baca juga: berita lain</p></aside></article>
<footer><p>Hak cipta contoh.com</p></footer></body></html>"""


@pytest.fixture
def rp(data_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(repurpose, "DIR", tmp_path / "repurpose")
    monkeypatch.setattr(repurpose, "cek_url", lambda url: url)
    monkeypatch.setattr(repurpose, "unduh", lambda url: (HTML, "text/html; charset=utf-8"))
    return tmp_path / "repurpose"


def jalan(monkeypatch, *argv, stdin=None):
    if stdin is not None:
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    with pytest.raises(SystemExit) as e:
        repurpose.main(list(argv))
    return e.value.code


def hasil(**ubah):
    h = {"utas": {"posts": ["Agen AI mulai bekerja sendiri. Apa artinya buat kita?", "Poin pertama.",
                            f"Sumber: {URL}"]},
         "carousel": {"topik": "Agen AI dan masa depan kerja", "kategori": "AI", "tag": "AI",
                      "posts": ["Agen AI kini bekerja sendiri.", "Cara kerjanya.", "Dampaknya.", "Yang perlu diwaspadai."],
                      "sumber": [URL], "format": "panjang"},
         "reels": {"judul": "Agen AI dalam 45 detik", "durasi": 45,
                   "adegan": [{"waktu": "0-3", "visual": "Layar laptop", "narasi": "Bayangkan AI yang bekerja sendiri."},
                              {"waktu": "3-30", "visual": "Diagram", "narasi": "Begini cara kerjanya."},
                              {"waktu": "30-45", "visual": "Wajah ke kamera", "narasi": "Simpan video ini.",
                               "teks_layar": "Simpan!"}],
                   "caption": f"Agen AI dijelaskan singkat. Sumber: {URL}"},
         "newsletter": {"subjek": "Agen AI: rekan kerja baru?", "pratinjau": "Apa yang berubah minggu ini",
                        "isi": "## Agen AI\n\n" + "Isi newsletter yang cukup panjang. " * 12 + f"\n\nSumber: {URL}"}}
    h.update(ubah)
    return h


# ---------------------------------------------------------------- mengambil sumber

def test_teks_artikel_mengambil_isi_article():
    judul, teks = repurpose.teks_artikel(HTML)
    assert judul == "Agen AI & masa depan kerja"
    assert teks.startswith("## Agen AI & masa depan kerja")
    assert "- Poin satu" in teks and PARAGRAF.strip() in teks
    assert "navigasi" not in teks and "Baca juga" not in teks and "Hak cipta" not in teks and "iklan" not in teks


def test_teks_vtt_membuang_cap_waktu_dan_duplikat():
    vtt = ("WEBVTT\nKind: captions\nLanguage: id\n\n00:00:00.000 --> 00:00:02.000\nHalo <c>semua</c>\n\n"
           "00:00:02.000 --> 00:00:04.000\nHalo semua\nhari ini kita bahas AI\n")
    assert repurpose.teks_vtt(vtt) == "Halo semua hari ini kita bahas AI"


@pytest.mark.parametrize("url, alamat", [("http://localhost/x", "127.0.0.1"), ("http://router.lan/", "192.168.1.1"),
                                         ("https://meta.internal/", "169.254.169.254")])
def test_cek_url_menolak_alamat_lokal(monkeypatch, url, alamat):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (alamat, 0))])
    with pytest.raises(ValueError, match="lokal/privat"):
        repurpose.cek_url(url)


def test_cek_url_menolak_bukan_http():
    with pytest.raises(ValueError, match="http"):
        repurpose.cek_url("file:///etc/passwd")


def test_ambil_artikel(rp, monkeypatch, capsys):
    assert jalan(monkeypatch, "ambil", URL) == 0
    keluar = capsys.readouterr().out
    rid = keluar.split("ID: ")[1].split()[0]
    assert rid == f"{antrian.hari_ini()}-01"
    s = json.loads((rp / rid / "sumber.json").read_text(encoding="utf-8"))
    assert s["jenis"] == "artikel" and s["url"] == URL and s["judul"] == "Agen AI & masa depan kerja"
    assert jalan(monkeypatch, "ambil", URL) == 0
    assert (rp / f"{antrian.hari_ini()}-02").exists()


def test_ambil_teks_pendek_ditolak(rp, monkeypatch):
    monkeypatch.setattr(repurpose, "unduh", lambda url: ("<html><body><p>Butuh JavaScript.</p></body></html>",
                                                         "text/html"))
    assert "terlalu pendek" in str(jalan(monkeypatch, "ambil", URL))


def test_ambil_dari_stdin(rp, monkeypatch, capsys):
    assert jalan(monkeypatch, "ambil", URL, "--judul", "Transkrip manual", stdin=PARAGRAF * 3) == 0
    assert "Jenis: teks-manual" in capsys.readouterr().out


def test_youtube_tanpa_ytdlp(rp, monkeypatch):
    monkeypatch.setitem(sys.modules, "yt_dlp", None)
    pesan = str(jalan(monkeypatch, "ambil", "https://www.youtube.com/watch?v=abc123"))
    assert "yt-dlp belum terpasang" in pesan


# ---------------------------------------------------------------- simpan

def ambil(monkeypatch, capsys):
    jalan(monkeypatch, "ambil", URL)
    return capsys.readouterr().out.split("ID: ")[1].split()[0]


def test_simpan_menulis_berkas_dan_antrian(rp, monkeypatch, capsys):
    rid = ambil(monkeypatch, capsys)
    assert jalan(monkeypatch, "simpan", rid, stdin=json.dumps(hasil())) == 0
    keluar = capsys.readouterr().out
    assert "menunggu persetujuan di Telegram" in keluar and "Tersimpan: repurpose" in keluar
    s = antrian.muat(antrian.hari_ini())["slot"]["rp1"]
    assert s["status"] == "menunggu" and s["opsi"][0]["repurpose"] == rid
    for nama in ("hasil.json", "utas.md", "reels.md", "newsletter.md"):
        assert (rp / rid / nama).exists()
    assert "Subjek: Agen AI: rekan kerja baru?" in (rp / rid / "newsletter.md").read_text(encoding="utf-8")


def test_simpan_validasi(rp, monkeypatch, capsys):
    rid = ambil(monkeypatch, capsys)
    buruk = hasil(utas={"posts": ["x" * 501, "b", "c"]},
                  reels={"judul": "", "durasi": 120, "adegan": [], "caption": "tanpa url"},
                  newsletter={"subjek": "S", "pratinjau": "P", "isi": "pendek"})
    buruk["carousel"]["sumber"] = ["https://lain.com"]
    pesan = str(jalan(monkeypatch, "simpan", rid, stdin=json.dumps(buruk)))
    for bagian in ("utas postingan 1: 501 karakter", "utas: URL sumber wajib", "carousel.sumber: wajib memuat URL",
                   "reels.judul kosong", "reels.durasi", "reels.adegan: minimal 3", "reels.caption",
                   "newsletter.isi: minimal 300", "newsletter.isi: wajib menyebut URL"):
        assert bagian in pesan
    assert "rp1" not in antrian.muat(antrian.hari_ini())["slot"]
    assert not (rp / rid / "hasil.json").exists()


def test_simpan_tolak_dalil(rp, monkeypatch, capsys):
    rid = ambil(monkeypatch, capsys)
    h = hasil()
    h["newsletter"]["isi"] += "\n\nSebagaimana sabda Rasulullah …"
    assert "ayat Al-Qur'an atau hadis" in str(jalan(monkeypatch, "simpan", rid, stdin=json.dumps(h)))


# ---------------------------------------------------------------- kirim

def test_kirim_ke_telegram(rp, monkeypatch, capsys, ig_api):
    rid = ambil(monkeypatch, capsys)
    jalan(monkeypatch, "simpan", rid, stdin=json.dumps(hasil()))
    panggilan = []
    monkeypatch.setattr(telegram, "api", lambda m, k, b=None: panggilan.append((m, k, sorted(b or {}))) or {})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:a")
    monkeypatch.setenv("THREADS_TELEGRAM", "555")
    assert jalan(monkeypatch, "kirim", rid) == 0
    metode = [m for m, _, _ in panggilan]
    assert metode == ["sendMessage", "sendMessage", "sendMessage", "sendDocument",
                      "sendMediaGroup", "sendMessage", "sendMessage"]
    assert "🧵 Utas Threads" in panggilan[1][1]["text"] and "3/3" in panggilan[1][1]["text"]
    assert panggilan[2][1]["text"].startswith("🎬 Skrip Reels")
    assert panggilan[3][2] == ["berkas"] and "Subjek: Agen AI" in panggilan[3][1]["caption"]
    assert [t["text"] for t in panggilan[-1][1]["reply_markup"]["keyboard"][0]] == [
        "✅ Setuju rp1", "✏️ Revisi rp1", "🗑 Buang rp1"]


def test_kirim_dry_run(rp, monkeypatch, capsys, ig_api):
    rid = ambil(monkeypatch, capsys)
    jalan(monkeypatch, "simpan", rid, stdin=json.dumps(hasil()))
    capsys.readouterr()
    monkeypatch.setattr(telegram, "api", lambda *a, **k: pytest.fail("dry-run tidak boleh mengirim"))
    assert jalan(monkeypatch, "kirim", rid, "--dry-run") == 0
    keluar = capsys.readouterr().out
    assert "[DRY-RUN] dokumen" in keluar and "[DRY-RUN] tombol" in keluar


def test_repurpose_tidak_ada(rp, monkeypatch):
    assert "tidak ada" in str(jalan(monkeypatch, "kirim", "2026-01-01-01"))


# ---------------------------------------------------------------- antrian & telegram

def test_rp1_slot_tinjauan_tanpa_job_pembuat(capsys):
    assert "rp1" in antrian.TINJAU and antrian.slot_ig_saja("rp1") and not antrian.slot_otomatis("rp1")
    antrian.cmd_cron_tinjau(None)
    assert capsys.readouterr().out.split()[-1] == "ai1,ai2"


def test_pecah_teks_panjang():
    teks = "\n\n".join(f"Paragraf {i} " + "x" * 900 for i in range(10))
    bagian = telegram.pecah(teks)
    assert all(len(b) <= telegram.BATAS_PESAN for b in bagian)
    assert "".join(b.replace("\n", "") for b in bagian) == teks.replace("\n", "")
