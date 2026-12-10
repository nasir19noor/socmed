"""Fixture bersama untuk uji skrip konten-threads.

- `skills/konten-threads/scripts` dimasukkan ke sys.path.
- KONTEN_DATA_DIR diarahkan ke folder sementara SEBELUM `antrian` diimpor, jadi uji tidak pernah menyentuh
  antrian di server/rumah pengguna. ~/.openclaw/.env juga tidak dibaca (ENV_FILE diarahkan ke berkas kosong).
- Fixture `threads_api` dan `ig_api` mengganti fungsi jaringan dengan stub yang mencatat panggilan.
- `queue_dir()` memberi folder antrian baru per contoh Hypothesis (tmp_path tidak direset antar contoh).
"""
import contextlib
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "konten-threads" / "scripts"
sys.path.insert(0, str(SCRIPTS))

_SESI = tempfile.TemporaryDirectory(prefix="konten-uji-")
os.environ["KONTEN_DATA_DIR"] = str(Path(_SESI.name) / "antrian")

import antrian  # noqa: E402
import post_threads  # noqa: E402
import post_instagram  # noqa: E402

# Jangan pernah memuat kredensial asli dari ~/.openclaw/.env saat uji.
_ENV_KOSONG = Path(_SESI.name) / "env-tidak-ada"
antrian.ENV_FILE = _ENV_KOSONG
post_threads.ENV_FILE = _ENV_KOSONG


class Perekam:
    """Stub yang mencatat setiap panggilan (args, kwargs) dan mengembalikan `balasan` (nilai atau fungsi)."""

    def __init__(self, balasan=None):
        self.balasan = balasan
        self.panggilan = []

    def __call__(self, *args, **kwargs):
        self.panggilan.append((args, kwargs))
        if callable(self.balasan):
            return self.balasan(*args, **kwargs)
        return self.balasan

    @property
    def jumlah(self) -> int:
        return len(self.panggilan)


@contextlib.contextmanager
def queue_dir():
    """Folder antrian baru (TemporaryDirectory) dan antrian.DATA menunjuk ke sana selama blok `with`."""
    lama = antrian.DATA
    with tempfile.TemporaryDirectory(prefix="antrian-") as d:
        antrian.DATA = Path(d)
        try:
            yield antrian.DATA
        finally:
            antrian.DATA = lama


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """antrian.DATA ke folder tmp_path per uji (untuk uji non-Hypothesis)."""
    d = tmp_path / "antrian"
    monkeypatch.setattr(antrian, "DATA", d)
    monkeypatch.setattr(post_instagram, "FOLDER", tmp_path / "instagram")
    return d


@pytest.fixture
def threads_api(monkeypatch):
    """Stub post_threads.http dan post_threads.unggah_gambar; tidak ada panggilan jaringan."""
    http = Perekam({"id": "1"})
    unggah = Perekam("https://i.ibb.co/uji.jpg")
    monkeypatch.setattr(post_threads, "http", http)
    monkeypatch.setattr(post_threads, "unggah_gambar", unggah)
    return {"http": http, "unggah_gambar": unggah}


@pytest.fixture
def ig_api(monkeypatch, threads_api, tmp_path):
    """Stub post_instagram.get/post/render (plus http & unggah_gambar dari threads_api)."""
    get = Perekam({})
    post = Perekam({"id": "1"})

    def _render(slide, handle, folder, kunci_palet):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        file = []
        for i, _ in enumerate(slide, 1):
            f = folder / f"{i:02d}.jpg"
            f.write_bytes(b"\xff\xd8\xff\xd9")
            file.append(f)
        return file

    render = Perekam(_render)
    monkeypatch.setattr(post_instagram, "get", get)
    monkeypatch.setattr(post_instagram, "post", post)
    monkeypatch.setattr(post_instagram, "render", render)
    return {"get": get, "post": post, "render": render, **threads_api}
