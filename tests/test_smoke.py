"""Uji asap: scaffolding uji berjalan tanpa jaringan dan tanpa menyentuh data asli."""
import os
from pathlib import Path

import antrian
import post_instagram
import post_threads

from conftest import queue_dir


def test_data_dir_sementara():
    assert Path(os.environ["KONTEN_DATA_DIR"]) == antrian.DATA
    assert ".openclaw" not in str(antrian.DATA)


def test_queue_dir_mengganti_dan_memulihkan_data():
    lama = antrian.DATA
    with queue_dir() as d:
        assert antrian.DATA == d and d.exists()
        antrian.tulis({"tanggal": "2026-01-01"})
        assert (d / "2026-01-01.json").exists()
    assert antrian.DATA == lama


def test_stub_mencatat_panggilan(ig_api):
    assert post_threads.http("GET", "https://contoh") == {"id": "1"}
    assert post_instagram.post("me/media", caption="x") == {"id": "1"}
    assert ig_api["http"].jumlah == 1
    assert ig_api["post"].panggilan == [(("me/media",), {"caption": "x"})]
