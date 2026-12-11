#!/usr/bin/env python3
"""Sapa pagi WhatsApp: kirim "[LANTIP] Selamat pagi, ada yang bisa dibantu" ke setiap nomor di allowlist.

  jalankan sapa                         kirim ke setiap nomor yang belum disapa hari ini
  jalankan sapa --dry-run               cetak penerima (disamarkan) + teks; tidak mengirim, tidak menulis log
  jalankan sapa --tanggal YYYY-MM-DD    (untuk uji) tanggal log; bawaan hari ini (WIB)

Penerima = isi `channels.whatsapp.allowFrom` di konfigurasi OpenClaw, dibaca setiap kali skrip jalan
(`openclaw config get channels.whatsapp.allowFrom --json`). Entri yang bukan nomor internasional (`*`, id grup
`…@g.us`, kosong) dilewati dan dihitung; nomor ganda dikirimi sekali. Antar-kiriman ada jeda minimal JEDA detik.
Nomor tidak pernah dicetak utuh: keluaran hanya memuat nomor tersamar (`+62*******1234`).

Kode keluar: 0 = selesai (termasuk "tidak ada nomor untuk disapa" dan "semua sudah disapa hari ini"),
             1 = allowlist tidak terbaca, atau semua kiriman gagal.

Log per hari di samping folder antrian ($KONTEN_DATA_DIR/../sapa/):
  YYYY-MM-DD.json     {"tanggal": …, "terkirim": {"+62…": "07:00:03"}}  (ditulis setelah tiap kiriman sukses)
  .YYYY-MM-DD.lock    kunci agar dua run di hari yang sama tidak menyapa nomor yang sama dua kali
Nomor telepon hanya ada di server (konfigurasi OpenClaw dan log ini), tidak pernah di repo.
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    WIB = ZoneInfo("Asia/Jakarta")
except Exception:  # pragma: no cover
    WIB = dt.timezone(dt.timedelta(hours=7))

TEKS = "[LANTIP] Selamat pagi, ada yang bisa dibantu"
JEDA = 2.0  # detik antar-kiriman

DIR = Path(os.path.expanduser(os.environ.get(
    "KONTEN_DATA_DIR", "~/.openclaw/workspace/konten-threads/antrian"))).parent / "sapa"

_POLA_NOMOR = re.compile(r"\+[0-9]{9,15}")
_BUANG = re.compile(r"[\s\-.()]")
# Deret angka (boleh diawali +) yang cukup panjang untuk menjadi nomor telepon, di dalam teks bebas.
_NOMOR_DI_TEKS = re.compile(r"\+?(?<![0-9])[0-9]{9,15}(?![0-9])")


def normalisasi(entri):
    """Entri allowlist -> nomor `+<9–15 angka>`, atau None bila bukan nomor telepon.

    Spasi, `-`, `.`, `(`, `)` dibuang; awalan `whatsapp:` dibuang; awalan `00` menjadi `+`.
    """
    if not isinstance(entri, str):
        return None
    s = entri.strip()
    if s[:9].lower() == "whatsapp:":
        s = s[9:]
    s = _BUANG.sub("", s)
    if s.startswith("00"):
        s = "+" + s[2:]
    return s if _POLA_NOMOR.fullmatch(s) else None


def penerima(daftar):
    """Daftar allowlist -> (nomor unik sesuai urutan pertama muncul, jumlah entri yang dilewati)."""
    if not isinstance(daftar, list):
        raise ValueError(f"allowFrom harus berupa daftar, bukan {type(daftar).__name__}")
    hasil, dilihat, dilewati = [], set(), 0
    for entri in daftar:
        nomor = normalisasi(entri)
        if nomor is None:
            dilewati += 1
        elif nomor not in dilihat:
            dilihat.add(nomor)
            hasil.append(nomor)
    return hasil, dilewati


def samarkan(nomor):
    """`+6281234561234` -> `+62*******1234`: semua angka kecuali 4 terakhir diganti `*`."""
    angka = re.sub(r"[^0-9]", "", str(nomor))
    return "+" + "*" * max(len(angka) - 4, 0) + angka[-4:]


def samarkan_teks(teks):
    """Ganti setiap deret angka mirip nomor telepon di teks bebas dengan bentuk tersamarnya."""
    return _NOMOR_DI_TEKS.sub(lambda m: samarkan(m.group(0)), str(teks))


def ringkasan(dikirim, sudah, dilewati, gagal):
    """Satu baris ringkasan. `gagal` = daftar (nomor, alasan); nomor dan alasan selalu disamarkan."""
    baris = (f"🌅 Sapa pagi: {dikirim} terkirim, {sudah} sudah hari ini, "
             f"{dilewati} entri dilewati, {len(gagal)} gagal")
    if gagal:
        rinci = "; ".join(f"{samarkan_teks(n)}: {samarkan_teks(a)}" for n, a in gagal)
        baris += f" ({rinci})"
    return baris


# ---------------------------------------------------------------- I/O OpenClaw

_KUNCI_ALLOWLIST = "channels.whatsapp.allowFrom"
_TIDAK_ADA = re.compile(r"not found|tidak ditemukan|not set|no value|does not exist|undefined", re.I)
_JSON_DITOLAK = re.compile(r"(unknown|unrecognized|unexpected|invalid)\b.*(option|argument|flag).*json"
                           r"|--json.*(unknown|unrecognized|not supported)", re.I | re.S)


def _baris_terakhir(*teks):
    """Baris tak-kosong terakhir dari teks pertama yang berisi; disamarkan."""
    for t in teks:
        baris = [b.strip() for b in (t or "").splitlines() if b.strip()]
        if baris:
            return samarkan_teks(baris[-1])
    return "tanpa keterangan"


def _jalankan_cli(argumen, batas):
    """subprocess.run dengan daftar argumen (tanpa shell). FileNotFoundError/timeout -> RuntimeError."""
    try:
        return subprocess.run(argumen, capture_output=True, text=True, timeout=batas)
    except FileNotFoundError:
        raise RuntimeError("perintah openclaw tidak ditemukan di PATH")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"openclaw tidak menjawab dalam {batas:g} detik")
    except OSError as e:
        raise RuntimeError(samarkan_teks(f"openclaw gagal dijalankan: {e}"))


def _urai_json(teks):
    """Ambil nilai JSON pertama dari keluaran yang mungkin diawali banner/log. Kosong/null -> None."""
    s = (teks or "").strip()
    if s in ("", "null", "undefined"):
        return None
    posisi = [i for i in (s.find("["), s.find("{")) if i >= 0]
    if not posisi:
        raise RuntimeError(f"keluaran bukan JSON: {_baris_terakhir(s)}")
    try:
        nilai, _ = json.JSONDecoder().raw_decode(s[min(posisi):])
    except ValueError:
        raise RuntimeError(f"keluaran bukan JSON: {_baris_terakhir(s)}")
    return nilai


def baca_allowlist():
    """Isi `channels.whatsapp.allowFrom` dari OpenClaw sebagai list. Tidak diset/kosong -> [].

    Kegagalan lain (openclaw tidak ada, konfigurasi rusak, keluaran tak terbaca) -> RuntimeError (tersamar).
    """
    hasil = _jalankan_cli(["openclaw", "config", "get", _KUNCI_ALLOWLIST, "--json"], 30)
    if hasil.returncode != 0 and _JSON_DITOLAK.search((hasil.stderr or "") + (hasil.stdout or "")):
        hasil = _jalankan_cli(["openclaw", "config", "get", _KUNCI_ALLOWLIST], 30)
    if hasil.returncode != 0:
        pesan = (hasil.stderr or "") + "\n" + (hasil.stdout or "")
        if _TIDAK_ADA.search(pesan):
            return []
        raise RuntimeError(_baris_terakhir(hasil.stderr, hasil.stdout))
    nilai = _urai_json(hasil.stdout)
    if isinstance(nilai, dict) and "value" in nilai:
        nilai = nilai["value"]
    if nilai is None:
        return []
    if isinstance(nilai, str):
        return [nilai]
    if not isinstance(nilai, list):
        raise RuntimeError(f"allowFrom bukan daftar ({type(nilai).__name__})")
    return nilai


def kirim(nomor, teks):
    """Kirim `teks` ke `nomor` lewat WhatsApp. Gagal (exit ≠ 0 / timeout) -> RuntimeError (tersamar)."""
    hasil = _jalankan_cli(["openclaw", "message", "send", "--channel", "whatsapp",
                           "--target", nomor, "--message", teks], 60)
    if hasil.returncode != 0:
        raise RuntimeError(_baris_terakhir(hasil.stderr, hasil.stdout))


# ---------------------------------------------------------------- log dan kunci

try:
    import fcntl
except ImportError:  # Windows (uji lokal): tanpa kunci antar-proses
    fcntl = None


def _dir():
    # DIR dibaca saat dipanggil agar uji bisa mengganti `sapa.DIR`.
    return Path(DIR)


@contextlib.contextmanager
def kunci_hari(tanggal):
    """Kunci eksklusif antar-proses untuk satu tanggal, dipegang selama seluruh run."""
    d = _dir()
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f".{tanggal}.lock", "a") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_UN)


def muat_log(tanggal):
    """Nomor yang sudah disapa pada tanggal itu -> jam kirim. File tidak ada -> {}."""
    p = _dir() / f"{tanggal}.json"
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    terkirim = data.get("terkirim") if isinstance(data, dict) else None
    return dict(terkirim) if isinstance(terkirim, dict) else {}


def tulis_log(tanggal, terkirim):
    """Tulis log tanggal itu secara atomik (file sementara + replace)."""
    d = _dir()
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{tanggal}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"tanggal": tanggal, "terkirim": dict(terkirim)},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


# ---------------------------------------------------------------- jalankan

def _jam_wib():
    return dt.datetime.now(WIB).strftime("%H:%M:%S")


def _hari_ini_wib():
    return dt.datetime.now(WIB).date().isoformat()


def jalankan(tanggal, dry=False):
    """Satu run sapa pagi untuk `tanggal` (YYYY-MM-DD). Mengembalikan kode keluar.

    `baca_allowlist`, `kirim` dan `time.sleep` dicari lewat modul saat dipanggil agar uji bisa menggantinya.
    """
    try:
        nomor, dilewati = penerima(baca_allowlist())
    except (RuntimeError, ValueError) as e:
        print(f"❌ Sapa pagi: allowlist tidak terbaca ({samarkan_teks(e)})")
        return 1
    if not nomor:
        print(f"Sapa pagi: tidak ada nomor untuk disapa ({dilewati} entri dilewati).")
        return 0
    if dry:
        print(f"Sapa pagi (dry-run): {len(nomor)} penerima, {dilewati} entri dilewati.")
        for n in nomor:
            print(f"  {samarkan(n)}")
        print(f"Teks: {TEKS}")
        return 0

    dikirim, sudah, gagal, dicoba = 0, 0, [], 0
    with kunci_hari(tanggal):
        terkirim = muat_log(tanggal)
        for n in nomor:
            if n in terkirim:
                sudah += 1
                continue
            if dicoba:
                time.sleep(JEDA)
            dicoba += 1
            try:
                kirim(n, TEKS)
            except RuntimeError as e:
                gagal.append((samarkan(n), samarkan_teks(e)))
                continue
            terkirim[n] = _jam_wib()
            tulis_log(tanggal, terkirim)
            dikirim += 1
    print(ringkasan(dikirim, sudah, dilewati, gagal))
    return 1 if dicoba and dikirim == 0 else 0


def _tanggal(teks):
    try:
        return dt.date.fromisoformat(teks).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", teks) else None
    except ValueError:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="cetak penerima + teks tanpa mengirim")
    ap.add_argument("--tanggal", help="tanggal log YYYY-MM-DD (bawaan hari ini WIB)")
    args = ap.parse_args(argv)
    tanggal = _hari_ini_wib()
    if args.tanggal is not None:
        tanggal = _tanggal(args.tanggal)
        if tanggal is None:
            ap.error(f"--tanggal harus berformat YYYY-MM-DD, bukan {args.tanggal!r}")
    sys.exit(jalankan(tanggal, args.dry_run))


if __name__ == "__main__":
    main()
