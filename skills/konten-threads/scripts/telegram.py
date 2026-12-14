#!/usr/bin/env python3
"""Pratinjau draf tinjauan (antrian.TINJAU: Berita AI ai1/ai2, Repurpose rp1) ke Telegram dengan tombol
Setuju / Revisi / Buang; juga dipakai repurpose.py untuk mengirim teks panjang dan berkas.

  jalankan telegram draf [--slot ai1 …] [--tanggal YYYY-MM-DD] [--dry-run]
      Render slide carousel tiap draf yang masih `menunggu`, kirim slide + caption-nya ke Telegram, lalu satu
      pesan berisi tombol untuk semua draf yang masih menunggu. --dry-run: render + cetak, tanpa mengirim.
  jalankan telegram tombol [--tanggal …] [--dry-run]
      Kirim ulang tombol untuk draf yang masih menunggu, atau hapus papan tombol bila semuanya sudah ditinjau.

Tombolnya papan tombol balasan Telegram (ReplyKeyboardMarkup), bukan tombol inline: menekan "✅ Setuju ai1"
mengirim teks itu sebagai pesan biasa dari pemilik ke bot, sehingga diterima gateway Hermes dan ditangani agen
(skill konten-threads Mode 9 langkah B). Skrip ini hanya MENGIRIM lewat Bot API (sendMediaGroup/sendMessage); ia tidak
membaca pembaruan, jadi tidak berebut getUpdates dengan gateway Hermes.

Env (~/.hermes/.env): TELEGRAM_BOT_TOKEN (bot Telegram Hermes), THREADS_TELEGRAM (chat id pemilik).
Kode keluar: 0 terkirim, 2 tidak ada draf yang menunggu (draf) / tidak ada yang perlu dikirim, 1 error.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import mimetypes
import uuid
from pathlib import Path

import antrian
import post_instagram

API = "https://api.telegram.org"
BATAS_PESAN = 4096
BATAS_CAPTION = 1024
AKSI = (("✅", "Setuju"), ("✏️", "Revisi"), ("🗑", "Buang"))


def env(nama: str) -> str:
    antrian.muat_env()
    nilai = (os.environ.get(nama) or "").strip().strip('"').strip("'")
    if not nilai:
        sys.exit(f"{nama} belum diisi di ~/.hermes/.env")
    return nilai


def jenis_berkas(p) -> str:
    return mimetypes.guess_type(str(p))[0] or "application/octet-stream"


def multipart(kolom: dict, berkas: dict) -> tuple:
    """(body, content-type) multipart/form-data. kolom: nama -> teks; berkas: nama -> Path."""
    batas = uuid.uuid4().hex
    bagian = []
    for k, v in kolom.items():
        bagian.append(f'--{batas}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    for k, p in berkas.items():
        bagian.append(f'--{batas}\r\nContent-Disposition: form-data; name="{k}"; filename="{Path(p).name}"\r\n'
                      f'Content-Type: {jenis_berkas(p)}\r\n\r\n'.encode() + Path(p).read_bytes() + b"\r\n")
    bagian.append(f"--{batas}--\r\n".encode())
    return b"".join(bagian), f"multipart/form-data; boundary={batas}"


def api(metode: str, kolom: dict, berkas: dict = None) -> dict:
    """Panggil Bot API. Token tidak pernah muncul di pesan galat."""
    kolom = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v))
             for k, v in kolom.items()}
    body, jenis = multipart(kolom, berkas or {})
    req = urllib.request.Request(f"{API}/bot{env('TELEGRAM_BOT_TOKEN')}/{metode}", data=body, method="POST",
                                 headers={"Content-Type": jenis})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            hasil = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            ket = json.loads(e.read().decode()).get("description", "")
        except ValueError:
            ket = ""
        raise RuntimeError(f"Telegram {metode}: HTTP {e.code} {ket}".strip()) from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Telegram {metode}: {e.reason}") from None
    if not hasil.get("ok"):
        raise RuntimeError(f"Telegram {metode}: {hasil.get('description', 'gagal')}")
    return hasil.get("result") or {}


def potong(teks: str, batas: int) -> str:
    return teks if len(teks) <= batas else teks[:batas - 1].rstrip() + "…"


def pecah(teks: str, batas: int = BATAS_PESAN) -> list:
    """Teks panjang → potongan ≤ batas, dipotong di batas paragraf/baris bila bisa."""
    hasil, sisa = [], teks.strip()
    while len(sisa) > batas:
        potong_di = max(sisa.rfind("\n\n", 0, batas), sisa.rfind("\n", 0, batas))
        if potong_di < batas // 2:
            potong_di = batas
        hasil.append(sisa[:potong_di].rstrip())
        sisa = sisa[potong_di:].lstrip()
    return hasil + ([sisa] if sisa else [])


def kirim_teks(chat: str, teks: str) -> int:
    """Kirim teks (dipecah bila > 4096 karakter). Mengembalikan jumlah pesan."""
    bagian = pecah(teks)
    for b in bagian:
        api("sendMessage", {"chat_id": chat, "text": b, "link_preview_options": {"is_disabled": True}})
    return len(bagian)


def kirim_dokumen(chat: str, path, caption: str = "") -> None:
    api("sendDocument", {"chat_id": chat, "document": "attach://berkas", "caption": potong(caption, BATAS_CAPTION)},
        {"berkas": Path(path)})


def papan_tombol(slot: list) -> dict:
    """ReplyKeyboardMarkup: satu baris per draf (Setuju / Revisi / Buang)."""
    return {"keyboard": [[{"text": f"{ikon} {kata} {s}"} for ikon, kata in AKSI] for s in slot],
            "resize_keyboard": True, "is_persistent": True,
            "input_field_placeholder": "Setuju / Revisi / Buang draf"}


def menunggu(tanggal: str) -> list:
    """Slot tinjauan tanggal itu yang drafnya masih `menunggu`, urut TINJAU."""
    d = antrian.muat(tanggal)["slot"]
    return [s for s in antrian.TINJAU if (d.get(s) or {}).get("status") == "menunggu" and d[s].get("opsi")]


def teks_draf(slot: str, o: dict, teks_caption: str, n_slide: int) -> str:
    kepala = (f"📝 Draf {slot} ({antrian.RUBRIK[slot]['nama']}) — {o.get('topik', '')}\n"
              f"Tayang Instagram {antrian.jam_tayang(slot)} WIB ({antrian.ig_dari(slot)}) bila disetujui · "
              f"carousel {n_slide} slide\n\nCaption:\n")
    return kepala + potong(teks_caption, BATAS_PESAN - len(kepala))


def siapkan(slot: str, tanggal: str) -> tuple:
    """Render slide draf (sama dengan yang akan diposting) → (opsi, daftar file, caption)."""
    s = antrian.muat(tanggal)["slot"][slot]
    akun = antrian.akun_slot(s)
    post_instagram.AKUN = akun
    o = s["opsi"][0]
    handle = antrian.handle_akun(akun)
    threads_aktif = False  # slot tinjauan tidak pernah ke Threads
    slide = post_instagram.susun_slide(o, slot, handle, threads_aktif)
    teks = post_instagram.caption(o, len(slide) > 1, threads_aktif)
    file = post_instagram.render(slide, handle, post_instagram.FOLDER / f"{tanggal}_{slot}", f"{tanggal}{slot}")
    return o, file, teks


def kirim_draf(slot: str, tanggal: str, chat: str, dry: bool) -> None:
    o, file, teks = siapkan(slot, tanggal)
    pesan = teks_draf(slot, o, teks, len(file))
    if dry:
        print(f"[DRY-RUN] {slot}: {len(file)} slide ({', '.join(f.name for f in file)})\n{pesan}\n")
        return
    media = [{"type": "photo", "media": f"attach://f{i}"} for i in range(len(file))]
    media[0]["caption"] = potong(f"Draf {slot} — {o.get('topik', '')}", BATAS_CAPTION)
    if len(file) == 1:
        api("sendPhoto", {"chat_id": chat, "photo": "attach://f0", "caption": media[0]["caption"]},
            {"f0": file[0]})
    else:
        api("sendMediaGroup", {"chat_id": chat, "media": media}, {f"f{i}": f for i, f in enumerate(file)})
    api("sendMessage", {"chat_id": chat, "text": pesan})
    print(f"Terkirim: draf {slot} ({len(file)} slide) — {o.get('topik', '')}")


def kirim_tombol(tanggal: str, chat: str, dry: bool) -> int:
    sisa = menunggu(tanggal)
    if sisa:
        teks = ("Tinjau draf hari ini: tekan Setuju, Revisi, atau Buang untuk "
                + ", ".join(sisa) + ". Draf yang tidak disetujui sampai jam tayangnya tidak diposting.")
        markup = papan_tombol(sisa)
    else:
        teks, markup = "Semua draf hari ini sudah ditinjau.", {"remove_keyboard": True}
    if dry:
        print(f"[DRY-RUN] tombol: {json.dumps(markup, ensure_ascii=False)}\n{teks}")
    else:
        api("sendMessage", {"chat_id": chat, "text": teks, "reply_markup": markup})
        print(f"Tombol terkirim untuk: {', '.join(sisa) or '(tidak ada; papan tombol dihapus)'}.")
    return 0


def cmd_draf(a) -> int:
    pilih = a.slot or list(antrian.TINJAU)
    salah = [s for s in pilih if s not in antrian.TINJAU]
    if salah:
        sys.exit(f"Bukan slot tinjauan: {', '.join(salah)} (antrian.TINJAU: {', '.join(antrian.TINJAU)})")
    sisa = [s for s in menunggu(a.tanggal) if s in pilih]
    if not sisa:
        print(f"Tidak ada draf yang menunggu persetujuan ({', '.join(pilih)}, {a.tanggal}).")
        return 2
    chat = "-" if a.dry_run else env("THREADS_TELEGRAM")
    for s in sisa:
        kirim_draf(s, a.tanggal, chat, a.dry_run)
    return kirim_tombol(a.tanggal, chat, a.dry_run)


def cmd_tombol(a) -> int:
    return kirim_tombol(a.tanggal, "-" if a.dry_run else env("THREADS_TELEGRAM"), a.dry_run)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("draf")
    p.add_argument("--slot", action="append", help="slot tinjauan (boleh berulang); bawaan semua TINJAU")
    p.set_defaults(fn=cmd_draf)
    p = sub.add_parser("tombol")
    p.set_defaults(fn=cmd_tombol)
    for p in sub.choices.values():
        p.add_argument("--tanggal", default=antrian.hari_ini())
        p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        sys.exit(a.fn(a))
    except RuntimeError as e:
        sys.exit(f"❌ {e}")


if __name__ == "__main__":
    main()
