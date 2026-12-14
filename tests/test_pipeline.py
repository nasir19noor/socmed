"""Uji pipeline Berita AI (antrian.TINJAU): draf menunggu, persetujuan, tombol Telegram. Tanpa jaringan."""
import datetime as dt
import io
import json
import subprocess
import sys

import pytest

import antrian
import post_instagram
import post_threads
import telegram

TANGGAL = "2026-12-14"


def opsi(topik="OpenAI rilis model baru", n_post=4):
    return {"topik": topik, "kategori": "teknologi", "tag": "AI",
            "posts": [f"Postingan {i} tentang {topik}." for i in range(1, n_post + 1)],
            "sumber": ["https://contoh.com/berita"], "format": "panjang"}


def simpan(monkeypatch, slot, data):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    monkeypatch.setattr(sys, "argv", ["antrian", "simpan", "--slot", slot, "--tanggal", TANGGAL])
    antrian.main()


def perintah(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["antrian", *argv, "--tanggal", TANGGAL])
    antrian.main()


def status(slot):
    return antrian.muat(TANGGAL)["slot"][slot]["status"]


# ---------------------------------------------------------------- jadwal & cron

def test_slot_tinjauan_khusus_instagram():
    for s in antrian.TINJAU:
        assert antrian.slot_ig_saja(s)
        assert not antrian.slot_otomatis(s)
        assert antrian.jam_buat(s) == antrian.JAM_TINJAU


def test_cron_tabel_dan_ig(monkeypatch, capsys):
    # Walau bisnis aktif lagi di Threads, slot tinjauan tidak pernah jadi slot Threads.
    monkeypatch.setattr(antrian, "NONAKTIF", set())
    antrian.cmd_cron_tabel(None)
    assert not any(b.split()[1] in antrian.TINJAU for b in capsys.readouterr().out.splitlines())
    monkeypatch.setattr(antrian, "NONAKTIF", {"utama", "bisnis"})
    antrian.cmd_cron_ig(None)
    baris = {b.split()[2]: b.split() for b in capsys.readouterr().out.splitlines()}
    assert baris["ai1"][5:7] == ["-", "-"] and baris["ai2"][5:7] == ["-", "-"]
    assert baris["jam08"][5:7] == ["0", "9"]
    antrian.cmd_cron_tinjau(None)
    assert capsys.readouterr().out.split() == ["bisnis", "0", "8", "ai1,ai2"]


# ---------------------------------------------------------------- simpan & setujui

def test_draf_menunggu_lalu_disetujui(data_dir, monkeypatch, capsys):
    simpan(monkeypatch, "ai1", {"opsi": [opsi()]})
    assert status("ai1") == "menunggu"
    assert "menunggu persetujuan di Telegram" in capsys.readouterr().out
    monkeypatch.setattr(antrian, "tayang_lewat", lambda *a: False)
    perintah(monkeypatch, "setujui", "--slot", "ai1", "--opsi", "1")
    assert status("ai1") == "disetujui"
    assert "TAYANG_LEWAT" not in capsys.readouterr().out


def test_draf_harus_satu_opsi(data_dir, monkeypatch):
    with pytest.raises(SystemExit, match="tepat 1 opsi"):
        simpan(monkeypatch, "ai1", {"opsi": [opsi("A"), opsi("B")]})


def test_setujui_setelah_jam_tayang(data_dir, monkeypatch, capsys):
    simpan(monkeypatch, "ai2", {"opsi": [opsi()]})
    monkeypatch.setattr(antrian, "tayang_lewat", lambda *a: True)
    capsys.readouterr()
    perintah(monkeypatch, "setujui", "--slot", "ai2", "--opsi", "1")
    keluar = capsys.readouterr().out
    assert "TAYANG_LEWAT" in keluar and f"post_instagram --dari ai2 --tanggal {TANGGAL}" in keluar


def test_tayang_lewat():
    pagi = dt.datetime(2026, 12, 14, 11, 59, tzinfo=antrian.WIB)
    siang = dt.datetime(2026, 12, 14, 12, 0, tzinfo=antrian.WIB)
    assert not antrian.tayang_lewat("ai1", TANGGAL, pagi)
    assert antrian.tayang_lewat("ai1", TANGGAL, siang)
    assert not antrian.tayang_lewat("u09", TANGGAL, siang)  # bukan slot IG saja


def test_buang_dan_instagram_dilewati(data_dir, monkeypatch, ig_api):
    simpan(monkeypatch, "ai1", {"opsi": [opsi()]})
    perintah(monkeypatch, "skip", "--slot", "ai1")
    assert status("ai1") == "dilewati"
    with pytest.raises(SystemExit) as e:
        post_instagram.jalankan("ai1", TANGGAL, dry=False)
    assert e.value.code == 2
    assert ig_api["post"].jumlah == 0


def test_draf_belum_disetujui_tidak_diposting(data_dir, monkeypatch, ig_api):
    simpan(monkeypatch, "ai2", {"opsi": [opsi()]})
    with pytest.raises(SystemExit) as e:
        post_instagram.jalankan("ai2", TANGGAL, dry=False)
    assert e.value.code == 2 and ig_api["post"].jumlah == 0


def test_revisi_draf_tetap_menunggu(data_dir, monkeypatch):
    simpan(monkeypatch, "ai1", {"opsi": [opsi()]})
    perintah(monkeypatch, "setujui", "--slot", "ai1", "--opsi", "1")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(opsi("Topik revisi"))))
    perintah(monkeypatch, "ganti", "--slot", "ai1", "--opsi", "1")
    assert status("ai1") == "menunggu"  # revisi membatalkan persetujuan: perlu Setuju lagi


def test_post_threads_menolak_slot_tinjauan(data_dir, monkeypatch, threads_api):
    monkeypatch.setattr(antrian, "NONAKTIF", set())
    with pytest.raises(SystemExit) as e:
        post_threads.tolak_nonaktif("ai1", None)
    assert e.value.code == 2 and threads_api["http"].jumlah == 0


# ---------------------------------------------------------------- telegram.py

@pytest.fixture
def bot(monkeypatch):
    panggilan = []
    monkeypatch.setattr(telegram, "api", lambda metode, kolom, berkas=None: panggilan.append(
        (metode, kolom, sorted(berkas or {}))) or {})
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("THREADS_TELEGRAM", "555")
    return panggilan


def test_papan_tombol():
    p = telegram.papan_tombol(["ai1", "ai2"])
    assert [[t["text"] for t in baris] for baris in p["keyboard"]] == [
        ["✅ Setuju ai1", "✏️ Revisi ai1", "🗑 Buang ai1"], ["✅ Setuju ai2", "✏️ Revisi ai2", "🗑 Buang ai2"]]


def test_draf_dikirim_dengan_tombol(data_dir, monkeypatch, ig_api, bot, capsys):
    simpan(monkeypatch, "ai1", {"opsi": [opsi("Berita satu")]})
    simpan(monkeypatch, "ai2", {"opsi": [opsi("Berita dua")]})
    with pytest.raises(SystemExit) as e:
        telegram.main(["draf", "--tanggal", TANGGAL])
    assert e.value.code == 0
    metode = [m for m, _, _ in bot]
    assert metode == ["sendMediaGroup", "sendMessage", "sendMediaGroup", "sendMessage", "sendMessage"]
    assert all(k["chat_id"] == "555" for _, k, _ in bot)
    assert "Berita satu" in bot[1][1]["text"] and "12:00" in bot[1][1]["text"]
    assert [t["text"] for t in bot[-1][1]["reply_markup"]["keyboard"][1]][0] == "✅ Setuju ai2"
    # Slide pratinjau = slide yang akan diposting (sampul + 4 isi tanpa gambar → 4 teks + penutup).
    assert len(bot[0][2]) == 5


def test_draf_tanpa_yang_menunggu(data_dir, bot):
    with pytest.raises(SystemExit) as e:
        telegram.main(["draf", "--tanggal", TANGGAL])
    assert e.value.code == 2 and bot == []


def test_tombol_dihapus_bila_semua_ditinjau(data_dir, monkeypatch, bot):
    simpan(monkeypatch, "ai1", {"opsi": [opsi()]})
    perintah(monkeypatch, "skip", "--slot", "ai1")
    with pytest.raises(SystemExit):
        telegram.main(["tombol", "--tanggal", TANGGAL])
    assert bot[-1][1]["reply_markup"] == {"remove_keyboard": True}


def test_multipart_memuat_berkas(tmp_path):
    f = tmp_path / "slide-01.jpg"
    f.write_bytes(b"\xff\xd8JPEG\xff\xd9")
    body, jenis = telegram.multipart({"chat_id": "1"}, {"f0": f})
    batas = jenis.split("boundary=")[1]
    assert body.startswith(f"--{batas}".encode()) and body.rstrip().endswith(f"--{batas}--".encode())
    assert b'name="f0"; filename="slide-01.jpg"' in body and b"\xff\xd8JPEG\xff\xd9" in body
