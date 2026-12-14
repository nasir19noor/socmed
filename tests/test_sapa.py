"""Uji sapa.py: allowlist dari WHATSAPP_ALLOWED_USERS (Hermes) dan perintah `hermes send`. Tanpa jaringan."""
import subprocess

import pytest

import sapa


@pytest.fixture(autouse=True)
def tanpa_env_asli(monkeypatch, tmp_path):
    """Jangan pernah membaca ~/.hermes/.env atau WHATSAPP_ALLOWED_USERS milik mesin uji."""
    monkeypatch.delenv("WHATSAPP_ALLOWED_USERS", raising=False)
    monkeypatch.setattr(sapa, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(sapa, "DIR", tmp_path / "sapa")


@pytest.mark.parametrize("entri, hasil", [
    ("6281234561234", "+6281234561234"),          # bentuk WHATSAPP_ALLOWED_USERS (tanpa +)
    ("+62 812-3456-1234", "+6281234561234"),
    ("006281234561234", "+6281234561234"),
    ("whatsapp:6281234561234@s.whatsapp.net", "+6281234561234"),
    ("081234561234", None),                       # nomor lokal tanpa kode negara
    ("*", None),
    ("12036302@g.us", None),
    ("", None),
])
def test_normalisasi(entri, hasil):
    assert sapa.normalisasi(entri) == hasil


def test_allowlist_dari_env_file(tmp_path):
    (tmp_path / ".env").write_text(
        "# komentar\nWHATSAPP_ALLOWED_USERS=\"6281234561234, 6289876543210,*\"\nLAIN=1\n", encoding="utf-8")
    daftar = sapa.baca_allowlist()
    assert daftar == ["6281234561234", "6289876543210", "*"]
    assert sapa.penerima(daftar) == (["+6281234561234", "+6289876543210"], 1)


def test_allowlist_environment_menang(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("WHATSAPP_ALLOWED_USERS=6281234561234\n", encoding="utf-8")
    monkeypatch.setenv("WHATSAPP_ALLOWED_USERS", "6289876543210")
    assert sapa.baca_allowlist() == ["6289876543210"]


def test_allowlist_kosong():
    assert sapa.baca_allowlist() == []


def test_kirim_memakai_hermes_send(monkeypatch):
    panggilan = []

    def palsu(argumen, batas):
        panggilan.append(argumen)
        return subprocess.CompletedProcess(argumen, 0, "", "")

    monkeypatch.setattr(sapa, "_jalankan_cli", palsu)
    sapa.kirim("+6281234561234", sapa.TEKS)
    assert panggilan == [["hermes", "send", "--to", "whatsapp:6281234561234@s.whatsapp.net", sapa.TEKS]]


def test_kirim_gagal_tersamar(monkeypatch):
    monkeypatch.setattr(sapa, "_jalankan_cli", lambda a, b: subprocess.CompletedProcess(
        a, 1, "", "gagal kirim ke 6281234561234@s.whatsapp.net"))
    with pytest.raises(RuntimeError) as e:
        sapa.kirim("+6281234561234", sapa.TEKS)
    assert "6281234561234" not in str(e.value)


def test_jalankan_sekali_per_nomor(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("WHATSAPP_ALLOWED_USERS=6281234561234,6281234561234\n", encoding="utf-8")
    terkirim = []
    monkeypatch.setattr(sapa, "kirim", lambda n, t: terkirim.append(n))
    monkeypatch.setattr(sapa.time, "sleep", lambda s: None)
    assert sapa.jalankan("2026-12-14") == 0
    assert sapa.jalankan("2026-12-14") == 0
    assert terkirim == ["+6281234561234"]
