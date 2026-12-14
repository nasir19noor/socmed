#!/usr/bin/env python3
"""Posting opsi yang sudah disetujui ke Threads (utas berantai + gambar di postingan pertama).

  python3 post_threads.py --slot jam08           # posting slot 08.00 hari ini (ke akun slot itu)
  python3 post_threads.py --slot jam08 --dry-run # simulasi tanpa memanggil API
  python3 post_threads.py --refresh-token [--akun A]  # perpanjang long-lived token (60 hari)
  python3 post_threads.py --cek [--akun A]       # cek token & akun
  python3 post_threads.py --daftar-akun          # akun yang disiapkan (tanpa menampilkan token)

Beberapa akun: akun `utama` memakai THREADS_USER_ID / THREADS_ACCESS_TOKEN / THREADS_HANDLE;
akun lain, mis. `bisnis`, memakai nama yang sama berakhiran _BISNIS. Slot di antrian mencatat
akunnya, jadi --slot selalu memposting ke akun yang benar. Slot terjadwal milik akun
tertentu (antrian.JADWAL: jam08 … jam20 = bisnis, u… = utama).
Postingan pertama tanpa gambar: `polling` di opsi → poll_attachment; URL di teks → link_attachment.

Env: THREADS_USER_ID[_AKUN], THREADS_ACCESS_TOKEN[_AKUN], IMGBB_API_KEY (untuk hosting gambar)
Kode keluar: 0 sukses, 2 belum disetujui/sudah diposting/sedang diposting/dilewati/gagal sebelumnya/akun
nonaktif di Threads (antrian.NONAKTIF, juga untuk slot terjadwal yang belum tersimpan dan --dry-run), 1 error.

Anti posting ganda: sebelum memanggil API, slot diubah `disetujui` → `memposting` secara atomik (antrian.
klaim_posting), jadi menjalankan perintah ini dua kali untuk slot yang sama tidak pernah memposting dua kali.
Gagal sebelum ada yang terbit → kembali `disetujui`; gagal setelahnya → `gagal` (tidak diulang otomatis).
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import antrian  # noqa: E402

API = "https://graph.threads.net/v1.0"
ENV_FILE = Path(os.path.expanduser("~/.hermes/.env"))

# Akun yang sedang dipakai; diganti oleh --akun atau oleh akun slot yang diposting.
AKUN = antrian.AKUN_UTAMA


def nama_env(dasar: str, akun: str = None) -> str:
    """THREADS_ACCESS_TOKEN untuk akun utama, THREADS_ACCESS_TOKEN_BISNIS untuk akun bisnis."""
    akun = akun or AKUN
    return dasar if akun == antrian.AKUN_UTAMA else f"{dasar}_{akun.upper()}"


def muat_env():
    antrian.muat_env()


def http(method, url, data=None, timeout=60):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {e.code} {url.split('?')[0]}: {detail}") from None


def token():
    t = os.environ.get(nama_env("THREADS_ACCESS_TOKEN"))
    if not t:
        sys.exit(f"Akun {AKUN}: {nama_env('THREADS_ACCESS_TOKEN')} belum diisi di ~/.hermes/.env")
    return t


def user_id():
    u = os.environ.get(nama_env("THREADS_USER_ID"))
    if not u:
        sys.exit(f"Akun {AKUN}: {nama_env('THREADS_USER_ID')} belum diisi di ~/.hermes/.env")
    return u


def handle(akun: str = None) -> str:
    return os.environ.get(nama_env("THREADS_HANDLE", akun)) or f"akun {akun or AKUN}"


def daftar_akun() -> list:
    """Akun aktif yang punya token di env: utama, lalu yang lain menurut abjad (antrian.NONAKTIF dilewati)."""
    akun = []
    if os.environ.get("THREADS_ACCESS_TOKEN"):
        akun.append(antrian.AKUN_UTAMA)
    awalan = "THREADS_ACCESS_TOKEN_"
    akun += sorted(k[len(awalan):].lower() for k, v in os.environ.items() if k.startswith(awalan) and v)
    return [x for x in akun if x not in antrian.NONAKTIF]


def unggah_gambar(path: str) -> str:
    key = os.environ.get("IMGBB_API_KEY")
    if not key:
        raise RuntimeError("IMGBB_API_KEY belum diisi (dibutuhkan agar Threads bisa mengambil gambar)")
    b64 = base64.b64encode(Path(os.path.expanduser(path)).read_bytes()).decode()
    r = http("POST", f"https://api.imgbb.com/1/upload?key={key}", {"image": b64})
    return r["data"]["url"]


def tunggu_siap(cid: str, maks=60):
    for _ in range(maks // 3):
        r = http("GET", f"{API}/{cid}?fields=status,error_message&access_token={token()}")
        st = r.get("status")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Container {cid} {st}: {r.get('error_message')}")
        time.sleep(3)
    raise RuntimeError(f"Container {cid} belum siap setelah {maks} detik")


def posting(teks, gambar_url=None, reply_to=None, tag=None, tautan=None, polling=None, jejak=None):
    data = {"text": teks, "access_token": token()}
    if gambar_url:
        data.update(media_type="IMAGE", image_url=gambar_url)
    else:
        data["media_type"] = "TEXT"
        if polling:  # 2–4 pilihan → option_a … option_d (hanya untuk postingan teks)
            data["poll_attachment"] = json.dumps(
                {f"option_{'abcd'[i]}": p for i, p in enumerate(polling)}, ensure_ascii=False)
        elif tautan:
            data["link_attachment"] = tautan  # kartu pratinjau tautan (hanya untuk postingan teks)
    if reply_to:
        data["reply_to_id"] = reply_to
    if tag:
        data["topic_tag"] = tag
    cid = http("POST", f"{API}/{user_id()}/threads", data)["id"]
    tunggu_siap(cid)
    if jejak is not None:
        jejak["terbit"] = True  # sejak permintaan publish dikirim, postingan mungkin sudah tayang
    pid = http("POST", f"{API}/{user_id()}/threads_publish",
               {"creation_id": cid, "access_token": token()})["id"]
    return pid


def permalink(pid):
    try:
        return http("GET", f"{API}/{pid}?fields=permalink&access_token={token()}").get("permalink", "")
    except Exception:
        return ""


def tolak_nonaktif(slot, pra):
    """Kode 2 bila slot milik akun yang nonaktif di Threads (antrian.NONAKTIF), tersimpan atau belum.

    Dipanggil sebelum klaim_posting dan sebelum API apa pun, jadi tidak ada panggilan Threads dan berkas
    antrian tidak berubah."""
    akun = antrian.akun_slot(pra) if pra else antrian.AKUN_SLOT.get(slot)
    if akun in antrian.NONAKTIF:
        print(f"Slot {slot} untuk akun {akun} yang nonaktif di Threads (antrian.NONAKTIF), tidak diposting.")
        sys.exit(2)
    if slot in antrian.TINJAU:
        print(f"Slot {slot} khusus Instagram (antrian.TINJAU), tidak diposting ke Threads.")
        sys.exit(2)


def jalankan(slot, tanggal, dry):
    global AKUN
    pra = antrian.muat(tanggal)["slot"].get(slot)
    tolak_nonaktif(slot, pra)
    if dry:
        s = pra
        if not s:
            print(f"Belum ada usulan slot {slot} ({tanggal})."); sys.exit(2)
        if s["status"] != "disetujui":
            print(f"Slot {slot} berstatus '{s['status']}', tidak diposting."); sys.exit(2)
    else:
        # disetujui → memposting secara atomik; proses kedua untuk slot ini berhenti di sini (kode 2).
        s = antrian.klaim_posting(tanggal, slot)
    AKUN = antrian.akun_slot(s)
    o = s["opsi"][s["disetujui"] - 1]
    posts, tag, gbr = o["posts"], o.get("tag") or None, o.get("gambar")

    if dry:
        print(f"[DRY-RUN] slot {slot} → {handle()} ({AKUN}), opsi {s['disetujui']}, tag={tag}, gambar={gbr}"
              + (f", polling={o['polling']}" if o.get("polling") else ""))
        for i, t in enumerate(posts, 1):
            print(f"--- [{i}/{len(posts)}] ({antrian.panjang_threads(t)} karakter)\n{t}")
        return

    ids, induk, jejak = [], None, {"terbit": False}
    try:
        url_gbr = unggah_gambar(gbr) if gbr else None
        for i, t in enumerate(posts):
            url_teks = re.search(r"https?://[^\s)\]>\"']+", t) if i == 0 and not url_gbr else None
            pid = posting(t, gambar_url=url_gbr if i == 0 else None,
                          reply_to=induk, tag=tag if i == 0 else None,
                          tautan=url_teks.group(0).rstrip(".,;:!?") if url_teks else None,
                          polling=o.get("polling") if i == 0 else None, jejak=jejak)
            ids.append(pid)
            antrian.catat_media(tanggal, slot, ids)
            induk = pid  # balasan berantai: tiap postingan membalas postingan sebelumnya
            if i < len(posts) - 1:
                time.sleep(4)
    except BaseException as e:  # termasuk sys.exit dari token() dan Ctrl+C
        if not jejak["terbit"]:
            antrian.batal_posting(tanggal, slot)  # belum ada yang tayang: aman diulang
            raise
        antrian.gagal_posting(tanggal, slot, ids, e)
        raise RuntimeError(
            f"Posting slot {slot} terhenti setelah {len(ids)}/{len(posts)} postingan terbit ({e}). Status 'gagal': "
            f"JANGAN dijalankan ulang — cek {handle()} di Threads; bila perlu hapus di aplikasi, lalu pemilik "
            f"`antrian setujui --slot {slot} --opsi {s['disetujui']}` dan posting lagi.") from None
    link = permalink(ids[0])
    antrian.tandai_terposting(tanggal, slot, link, ids)
    print(f"✅ Terposting slot {slot} di {handle()} ({len(ids)} postingan): {link or ids[0]}")


def refresh():
    r = http("GET", "https://graph.threads.net/refresh_access_token?"
             + urllib.parse.urlencode({"grant_type": "th_refresh_token", "access_token": token()}))
    baru = r["access_token"]
    hari = int(r.get("expires_in", 0)) // 86400
    kunci = nama_env("THREADS_ACCESS_TOKEN")
    teks = ENV_FILE.read_text() if ENV_FILE.exists() else ""
    baris = [b for b in teks.splitlines() if not b.startswith(f"{kunci}=")]
    baris.append(f"{kunci}={baru}")
    ENV_FILE.write_text("\n".join(baris) + "\n")
    print(f"Token akun {AKUN} diperbarui, berlaku ±{hari} hari. Restart gateway: hermes gateway restart")


def cek():
    r = http("GET", f"{API}/me?fields=id,username&access_token={token()}")
    print(f"Token OK. Akun {AKUN}: @{r.get('username')} id={r.get('id')}")
    if r.get("id") != os.environ.get(nama_env("THREADS_USER_ID")):
        print(f"⚠️ {nama_env('THREADS_USER_ID')} di .env berbeda; seharusnya {r.get('id')}")


def main():
    muat_env()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slot", type=antrian.slot_type)
    ap.add_argument("--tanggal", default=antrian.hari_ini())
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh-token", action="store_true")
    ap.add_argument("--cek", action="store_true")
    ap.add_argument("--akun", type=antrian.akun_type, default=antrian.AKUN_UTAMA,
                    help="Akun untuk --cek / --refresh-token (--slot memakai akun slotnya)")
    ap.add_argument("--daftar-akun", action="store_true")
    a = ap.parse_args()
    global AKUN
    AKUN = a.akun
    try:
        if a.daftar_akun:
            akun = daftar_akun()
            if not akun:
                print("Belum ada akun: isi THREADS_ACCESS_TOKEN di ~/.hermes/.env")
            for nama in akun:
                jam = ", ".join(sorted(set(antrian.JADWAL.get(nama, {}).values())))
                print(f"{nama}\t{handle(nama)}" + (f"\t(terjadwal {jam})" if jam else ""))
            for nama in antrian.JADWAL:
                if nama in antrian.NONAKTIF:
                    print(f"{nama}	nonaktif (antrian.NONAKTIF), tidak dijadwalkan")
                elif nama not in akun:
                    print(f"⚠️ Akun {nama} punya jadwal posting, tetapi belum punya token di .env")
        elif a.refresh_token:
            refresh()
        elif a.cek:
            cek()
        elif a.slot:
            jalankan(a.slot, a.tanggal, a.dry_run)
        else:
            ap.print_help()
    except RuntimeError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
