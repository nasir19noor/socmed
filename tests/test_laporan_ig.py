"""Uji laporan performa Instagram + rencana konten (laporan_ig.py). API Instagram diganti data palsu."""
import datetime as dt
import io
import json
import sys

import pytest

import antrian
import laporan
import laporan_ig
import post_instagram

WIB = antrian.WIB
KINI = dt.datetime(2026, 12, 20, 21, 0, tzinfo=WIB)  # Minggu 2026-W51, jam laporan mingguan
METRIK = {  # media_id -> insight
    "m1": {"reach": 1000, "likes": 50, "comments": 5, "saved": 30, "shares": 15},   # Sen jam08 Deep Dive
    "m2": {"reach": 400, "likes": 10, "comments": 1, "saved": 2, "shares": 1},      # Sen ai1 Berita AI
    "m3": {"reach": 2000, "likes": 120, "comments": 10, "saved": 60, "shares": 10},  # Rab jam16 Kisah Nyata
    "m0": {"reach": 700, "likes": 20, "comments": 2, "saved": 5, "shares": 3},      # minggu lalu
}


def taruh(tanggal, slot, mid, jam, kategori="teknologi", topik=None):
    d = antrian.muat(tanggal)
    d["slot"][slot] = {
        "status": "disetujui", "disetujui": 1, "akun": "bisnis",
        "opsi": [{"topik": topik or f"Topik {mid}", "kategori": kategori, "posts": ["a", "b", "c", "d"],
                  "format": "panjang", "sumber": ["https://contoh.com"]}],
        "ig": {"status": "terposting", "media_id": mid, "tautan": f"https://instagram.com/p/{mid}",
               "slide": 6, "diposting": f"{tanggal}T{jam}:05+07:00"}}
    antrian.tulis(d)


@pytest.fixture
def lap(data_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(laporan, "DIR", tmp_path / "laporan")
    monkeypatch.setattr(laporan, "DB", tmp_path / "laporan" / "laporan.db")
    monkeypatch.setattr(laporan, "sekarang", lambda: KINI)
    monkeypatch.setenv("IG_USER_ID_BISNIS", "17841")
    monkeypatch.setenv("IG_ACCESS_TOKEN_BISNIS", "EAAuji")
    follower = {"n": 500}

    def get(path, **param):
        if path.endswith("/insights"):
            mid = path.split("/")[0]
            if mid not in METRIK:
                raise RuntimeError("HTTP 400 media tidak ada")
            return {"data": [{"name": k, "values": [{"value": v}]} for k, v in METRIK[mid].items()]}
        return {"followers_count": follower["n"]}

    monkeypatch.setattr(post_instagram, "get", get)
    taruh("2026-12-14", "jam08", "m1", "10:00")
    taruh("2026-12-14", "ai1", "m2", "12:00", kategori="AI")
    taruh("2026-12-16", "jam16", "m3", "19:00", kategori="sejarah")
    taruh("2026-12-09", "jam08", "m0", "10:00")  # minggu lalu (W50)
    return {"con": laporan.db(), "follower": follower}


def test_laporan_minggu_ini(lap):
    pesan = laporan_ig.buat(lap["con"], "bisnis", KINI)
    assert "📸 Laporan performa Instagram @lantip.ai.id — 14–20 Des 2026" in pesan
    assert "3 postingan · reach 3.400" in pesan
    assert "interaksi 314 (9,2%)" in pesan                     # 100 + 14 + 200 dari reach 3.400
    assert "👀 Reach tertinggi: Topik m3 (Kisah Nyata, Rabu 19.00) — 2.000" in pesan
    assert "📉 Paling sepi: Topik m2 (Berita AI)" in pesan
    assert "Minggu lalu (angka final): 1 postingan · reach 700" in pesan
    assert "Pola 8 minggu (4 postingan" in pesan
    assert "- Rubrik: Kisah Nyata 2.000 (10,0%, 1) · Deep Dive 850 (" in pesan
    assert "- Hari: Rabu 1.350 (" in pesan and "- Jam: 19.00 2.000" in pesan  # Rabu = m3 + m0 (minggu lalu)
    assert "Follower: 500 (titik awal" in pesan
    assert "[untuk agen] Rencana minggu 2026-W52 (2026-12-21 s.d. 2026-12-27): belum ada" in pesan
    assert "jam08 Deep Dive 10:00, ai1 Berita AI 12:00, ai2 Berita AI 15:00, jam16 Kisah Nyata 19:00" in pesan
    # tersimpan
    j = json.loads((laporan.DIR / "bisnis" / "ig-2026-W51.json").read_text(encoding="utf-8"))
    assert j["statistik"]["reach"] == 3400 and j["postingan_8_minggu"] == 4


def test_follower_bertambah_dan_metrik_terbaru(lap):
    laporan_ig.buat(lap["con"], "bisnis", KINI)
    lap["follower"]["n"] = 530
    METRIK["m3"]["reach"] = 2500
    try:
        pesan = laporan_ig.buat(lap["con"], "bisnis", KINI + dt.timedelta(days=7))
    finally:
        METRIK["m3"]["reach"] = 2000
    assert "Follower: 500 → 530 (+30)" in pesan
    assert "Belum ada postingan Instagram minggu ini." in pesan
    assert "Minggu lalu (angka final): 3 postingan · reach 3.900" in pesan  # m3 diambil ulang


def test_postingan_tanpa_insight_dicatat(lap):
    taruh("2026-12-17", "ai2", "hilang", "15:00")
    pesan = laporan_ig.buat(lap["con"], "bisnis", KINI)
    assert "(1 postingan belum punya data insight, tidak dihitung.)" in pesan
    assert "3 postingan · reach 3.400" in pesan


# ---------------------------------------------------------------- rencana

def rencana(**ubah):
    data = {"fokus": "Perbanyak Kisah Nyata, reach-nya paling tinggi.",
            "slot": [{"tanggal": "2026-12-21", "slot": "jam16", "topik": "Sejarah ARPANET", "alasan": "Kisah Nyata ramai"},
                     {"tanggal": "2026-12-22", "slot": "ai1", "topik": "Pantau rilis model open-source"}],
            "catatan": ["Hook pertanyaan lebih ramai"]}
    data.update(ubah)
    return data


def test_validasi_rencana():
    assert laporan_ig.validasi_rencana(rencana(), "bisnis", "2026-W52") == []
    err = laporan_ig.validasi_rencana(rencana(slot=[
        {"tanggal": "2026-12-28", "slot": "jam08", "topik": "x"},
        {"tanggal": "2026-12-21", "slot": "jam12", "topik": "x"},
        {"tanggal": "2026-12-21", "slot": "jam16", "topik": ""},
        {"tanggal": "2026-12-21", "slot": "jam16", "topik": "y"}], fokus=""), "bisnis", "2026-W52")
    teks = "\n".join(err)
    assert "fokus kosong" in teks
    assert "2026-12-28 di luar minggu 2026-W52" in teks
    assert "slot jam12 bukan slot Instagram akun bisnis" in teks
    assert "slot 3: topik kosong" in teks
    assert "slot 4: 2026-12-21 jam16 sudah ada" in teks
    assert laporan_ig.validasi_rencana(rencana(), "bisnis", "W52") == ["minggu tidak sah: W52 (mis. 2026-W52)"]


def test_simpan_dan_lihat_rencana(lap, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(rencana())))
    monkeypatch.setattr(sys, "argv", ["laporan", "rencana-simpan", "--akun", "bisnis"])
    laporan.main()  # --minggu bawaan = minggu depan dari KINI = 2026-W52
    keluar = capsys.readouterr().out
    assert "🗓️ Rencana konten @lantip.ai.id minggu 2026-W52" in keluar
    assert "- Senin 12-21 19:00 jam16 (Kisah Nyata): Sejarah ARPANET — Kisah Nyata ramai" in keluar
    con = lap["con"]
    assert "Rencana jam16 2026-12-21 (minggu 2026-W52): Sejarah ARPANET" in laporan_ig.lihat_rencana(
        con, "bisnis", "2026-12-21", "jam16")
    assert "tidak punya entri untuk jam08 2026-12-21" in laporan_ig.lihat_rencana(con, "bisnis", "2026-12-21", "jam08")
    assert "Belum ada rencana konten bisnis untuk minggu 2026-W51" in laporan_ig.lihat_rencana(
        con, "bisnis", "2026-12-20", "jam08")
    assert (laporan.DIR / "bisnis" / "rencana-2026-W52.md").exists()


def test_rencana_tidak_sah_ditolak(lap, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(rencana(fokus=""))))
    monkeypatch.setattr(sys, "argv", ["laporan", "rencana-simpan", "--akun", "bisnis", "--minggu", "2026-W52"])
    with pytest.raises(SystemExit, match="fokus kosong"):
        laporan.main()


def test_pelajaran_memuat_instagram(lap):
    laporan_ig.buat(lap["con"], "bisnis", KINI)
    teks = laporan.teks_pelajaran(lap["con"])
    assert "## Instagram @lantip.ai.id (akun bisnis)" in teks
    assert "- 2026-W51: 3 postingan, reach 3.400" in teks
    assert "- Rubrik: Kisah Nyata" in teks
