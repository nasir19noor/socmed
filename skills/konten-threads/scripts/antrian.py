#!/usr/bin/env python3
"""Antrian usulan konten Threads per tanggal (WIB) dan slot (lihat JADWAL).

Perintah:
  simpan   --slot S [--akun A]      JSON {"opsi":[...]} dari stdin (menimpa usulan slot S hari ini)
  ganti    --slot S --opsi N        JSON satu opsi dari stdin (revisi opsi N)
  setujui  --slot S --opsi N        tandai opsi N disetujui
  skip     --slot S                 lewati slot hari ini
  status   [--tanggal YYYY-MM-DD]   ringkasan hari ini
  riwayat  [--hari 7] [--slot S]    topik yang sudah diposting/diusulkan N hari terakhir
  ambil    --slot S                 cetak opsi yang disetujui (JSON)
  slot-baru                         cetak nama slot manual berikutnya hari ini (manual1, manual2, ...)
  jadwal                            jadwal, tema, rubrik, dan jam pembuatan konten tiap akun
  rubrik   --slot S                 petunjuk isi slot terjadwal + topik slot itu yang sudah dipakai
  cron-tabel                        jam cron per slot Threads aktif (akun NONAKTIF dilewati; kosong bila
                                    semua akun nonaktif; dibaca cron-setup.sh)
  cron-ig                           jam cron Instagram per slot JADWAL_IG (termasuk sumber akun NONAKTIF):
                                    akun slot_ig sumber menit jam menit_buat jam_buat format; `- -` = tanpa
                                    job pembuat (cross-post dari akun aktif Threads; dibaca cron-setup.sh)
  ig-ulang --slot S                 izinkan cross-post Instagram slot S diulang (setelah status gagal/macet,
                                    pemilik sudah mengecek Instagram)

Slot terjadwal per akun (JADWAL), masing-masing dengan tema sendiri (TEMA) dan rubrik per slot (RUBRIK):
  bisnis (@lantip.ai.id): jam08, jam10, … jam20 — tiap 2 jam 08.00–20.00 WIB, tiap slot satu rubrik
  utama  (@nasir19noor):  harian u09, u1230, u15, u17, u1930; mingguan usen … umin (HARI, satu per hari)
Format (panjang/pendek) mengikuti RUBRIK. Slot mingguan hanya bisa disimpan pada harinya. Slot manualN = trigger manual dari WhatsApp.
Akun OTOMATIS (keduanya) tanpa usulan: konten dibuat sebelum jam posting (jam_buat: 60 menit untuk utas
panjang, 30 menit untuk pendek; cron-setup.sh membacanya), disimpan dengan tepat 1 opsi, langsung disetujui.
Akun: tiap slot mencatat akun Threads tujuannya; post_threads.py memakai akun itu. Slot terjadwal
selalu ke akun pemilik slotnya; slot manual: `--akun`, default `utama` (AKUN_MANUAL: akun aktif pertama
bila utama nonaktif). Akun di NONAKTIF tidak didaftarkan ke cron Threads dan tidak bisa disimpan/diposting
ke Threads, kecuali slot sumber JADWAL_IG-nya (slot IG saja): disimpan `disetujui`, diposting hanya ke Instagram.
Slot yang status Instagram-nya memposting/terposting/gagal tidak bisa ditimpa, direvisi, atau dilewati.

Lokasi data: $KONTEN_DATA_DIR atau ~/.hermes/konten-threads/antrian
"""
import argparse
import contextlib
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    WIB = ZoneInfo("Asia/Jakarta")
except Exception:  # pragma: no cover
    WIB = dt.timezone(dt.timedelta(hours=7))

# Jadwal posting otomatis per akun: slot -> jam (WIB).
JADWAL = {
    # @lantip.ai.id: 7 slot Threads (jam08…jam20) + slot khusus Instagram dengan tinjauan (TINJAU): 2 Berita AI
    # dan 1 Repurpose
    "bisnis": {**{f"jam{j:02d}": f"{j:02d}:00" for j in range(8, 21, 2)}, "ai1": "12:00", "ai2": "15:00",
               "rp1": "17:00"},
    # @nasir19noor: 5 slot harian + 1 slot mingguan per hari (HARI) — 6×/hari
    "utama": {"u09": "09:00", "u1230": "12:30", "u15": "15:00", "u17": "17:00", "u1930": "19:30",
              "usen": "10:30", "usel": "10:30", "urab": "10:30", "ukam": "10:20", "ujum": "09:40",
              "usab": "09:23", "umin": "09:47"},
}
# Slot mingguan: hanya berjalan pada hari ini (angka hari cron: 0 = Minggu, 1 = Senin, … 6 = Sabtu).
HARI = {"usen": 1, "usel": 2, "urab": 3, "ukam": 4, "ujum": 5, "usab": 6, "umin": 0}
NAMA_HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"]
# Tema konten tiap akun (riset & topik usulan terjadwal mengikuti ini).
TEMA = {
    "bisnis": "teknologi (AI, cloud, DevOps, keamanan, software); bisnis hanya sebagai sisi bisnis teknologi "
              "(startup, produk, industri teknologi), bukan bisnis umum",
    "utama": "personal & pengetahuan: berita teknologi dan dampaknya bagi Indonesia, kisah tokoh, humor, fun fact, "
             "penjelasan teknologi, budaya Jawa, kuliner, petuah sufi, wisata/geografi, psikologi/parenting",
}
# Rubrik tiap slot terjadwal. format: panjang = utas 4–7 postingan, pendek = 1 postingan.
# boleh_pendek: slot panjang boleh disimpan sebagai 1 postingan bila bahannya memang sedikit.
# visual: bebas = template atau desain bebas; foto = foto asli dari internet sebagai background
# (jalankan foto, cadangan template); foto-tokoh = foto tokoh yang dikutip; ilustrasi = desain bebas yang
# mengilustrasikan isi (atau foto relevan); tanpa = tanpa gambar.
# wajib: syarat yang dicek `simpan` — fiktif (postingan 1 menyebut "fiktif"), sumber (field sumber terisi),
# tautan (postingan 1 memuat URL berita), polling (field polling: 2–4 pilihan). ingat: hari ke belakang untuk
# cek topik berulang.
RUBRIK = {
    "jam08": {"nama": "Deep Dive", "format": "panjang", "visual": "bebas", "wajib": ["sumber"], "ingat": 30,
              "isi": "utas panjang teknologi: penjelasan mendalam satu konsep/teknologi (cara kerja, kapan dipakai, "
                     "jebakan umum); jangan tumpang tindih dengan rubrik lain hari itu"},
    "jam10": {"nama": "Kisah Fiktif", "format": "panjang", "visual": "bebas", "wajib": ["fiktif"], "ingat": 60,
              "isi": "kisah fiktif dunia teknologi yang memberi pelajaran nyata (mis. engineer membuka port 22 "
                     "dari 0.0.0.0/0 lalu server dibobol). Postingan 1 WAJIB mengakui ceritanya fiktif; orang "
                     "ketiga dengan nama karangan, tanpa perusahaan nyata; detail teknis harus benar; akhiri dengan "
                     "pelajaran & pencegahan, bukan langkah serangan"},
    "jam12": {"nama": "Fun Fact", "format": "pendek", "visual": "foto", "wajib": ["sumber"], "ingat": 90,
              "isi": "satu fun fact teknologi yang terverifikasi (bukan mitos populer), dengan sumber"},
    "jam14": {"nama": "Kutipan Tokoh", "format": "pendek", "visual": "foto-tokoh", "wajib": ["sumber"], "ingat": 30,
              "isi": "kutipan tokoh teknologi yang sumbernya jelas (Wikiquote bagian sourced, wawancara, atau buku), "
                     "plus satu-dua kalimat maknanya; jangan ulangi tokoh yang sama dalam 30 hari"},
    "jam16": {"nama": "Kisah Nyata", "format": "panjang", "visual": "foto", "wajib": ["sumber"], "ingat": 180,
              "isi": "utas panjang kisah nyata/sejarah teknologi (mis. lahirnya cloud, asal istilah bug) dengan "
                     "sumber, termasuk nuansa yang sering salah dikutip"},
    "jam18": {"nama": "Tips & Trik", "format": "pendek", "visual": "foto", "wajib": [], "ingat": 60,
              "isi": "satu tips/trik teknologi yang langsung bisa dicoba (perintah, shortcut, setting)"},
    "jam20": {"nama": "Berita", "format": "pendek", "visual": "tanpa", "wajib": ["tautan", "sumber"], "ingat": 7,
              "isi": "berita teknologi ≤ 24 jam terakhir dari media kredibel: ringkas, kenapa penting, lalu URL "
                     "berita yang benar-benar dibaca. Tanpa gambar"},
    # Berita AI (pipeline konten, TINJAU): dua draf berbeda tiap pagi, dikirim ke Telegram untuk disetujui.
    "ai1": {"nama": "Berita AI", "format": "panjang", "visual": "bebas", "wajib": ["sumber"], "ingat": 7,
            "isi": "carousel berita AI terbaru (≤ 24 jam) dari media kredibel atau rilis resmi (blog/makalah/"
                   "pengumuman produk): apa yang terjadi, kenapa penting, dampak/contoh pemakaian, dan apa yang "
                   "perlu diperhatikan. Berita yang berbeda dari ai2 hari ini; bukan rumor atau bocoran"},
    "ai2": {"nama": "Berita AI", "format": "panjang", "visual": "bebas", "wajib": ["sumber"], "ingat": 7,
            "isi": "carousel berita AI terbaru (≤ 24 jam), berita KEDUA hari ini — berbeda dari ai1 (perusahaan/"
                   "topik lain bila bisa): apa yang terjadi, kenapa penting, dampak/contoh pemakaian, dan apa yang "
                   "perlu diperhatikan; bukan rumor atau bocoran"},
    # Repurpose (Mode 10, atas permintaan pemilik): carousel dari satu artikel/video YouTube, ditinjau di Telegram.
    "rp1": {"nama": "Repurpose", "format": "panjang", "visual": "bebas", "wajib": ["sumber"], "ingat": 30,
            "isi": "carousel yang mengolah ulang satu artikel atau video YouTube yang diminta pemilik: inti gagasan, "
                   "poin penting, dan pelajarannya dengan kata-kata sendiri (bukan salinan), sumber disebut"},
    # @nasir19noor. boleh_pendek: utas panjang boleh jadi 1 postingan bila bahannya memang sedikit.
    "u09": {"nama": "Berita & Dampak", "format": "panjang", "boleh_pendek": True, "visual": "tanpa",
            "wajib": ["tautan", "sumber"], "ingat": 7,
            "isi": "berita teknologi terbaru (≤ 24 jam): apa yang terjadi, dampaknya, apakah berdampak bagi Indonesia, "
                   "dan bagaimana menghadapinya. Klaim soal Indonesia harus bersumber, sisanya tulis sebagai opini. "
                   "URL berita di postingan 1, tanpa gambar. Bukan berita yang sama dengan @lantip.ai.id 24 jam "
                   "terakhir"},
    "u1230": {"nama": "Kisah Tokoh", "format": "panjang", "boleh_pendek": True, "visual": "foto-tokoh",
              "wajib": ["sumber"], "ingat": 90,
              "isi": "kisah nyata tokoh teknologi/bisnis teknologi dengan POV personal = refleksi & opini pemilik "
                     "('yang saya pelajari…'), bukan pengalaman karangan. Akurat (mis. SpaceX nyaris bangkrut 2008, "
                     "tidak pernah bangkrut). Hindari sudut politik tokohnya"},
    "u15": {"nama": "Kutipan Lucu", "format": "pendek", "visual": "foto-tokoh", "wajib": ["sumber"], "ingat": 60,
            "isi": "kutipan lucu tokoh terkenal + terjemahan/makna singkat. Kutipan yang tidak terverifikasi ditulis "
                   "'sering dikaitkan dengan <tokoh>' (di postingan DAN di gambar). Tanpa humor yang merendahkan "
                   "fisik, kelompok, atau SARA"},
    "u17": {"nama": "Fun Fact", "format": "pendek", "visual": "foto", "wajib": ["sumber"], "ingat": 90,
            "isi": "fun fact umum (teknologi, bisnis, pengetahuan umum, sains, sejarah) yang terverifikasi; utamakan "
                   "non-teknologi agar tidak sama dengan Fun Fact @lantip.ai.id"},
    "u1930": {"nama": "Penjelasan Teknologi", "format": "panjang", "boleh_pendek": True, "visual": "foto",
              "wajib": ["sumber"], "ingat": 60,
              "isi": "penjelasan teknologi untuk orang awam dengan analogi (mis. cara kerja OSI layer, beda bare metal "
                     "dan VM). Foto benda nyata yang relevan (rak server, kabel, data center) dengan overlay; jika "
                     "tidak ada, desain bebas berisi diagram sederhana. Bukan topik Deep Dive @lantip.ai.id 30 hari"},
    "usen": {"nama": "Pepatah Jawa", "format": "pendek", "visual": "ilustrasi", "wajib": ["sumber"], "ingat": 180,
             "isi": "satu pepatah/paribasan Jawa: teks Jawa yang benar, arti harfiah, dan maknanya untuk hari ini. "
                    "Gambar = ilustrasi pepatah itu (desain bebas HTML/SVG) atau foto relevan dengan overlay"},
    "usel": {"nama": "Tips & Trik", "format": "panjang", "boleh_pendek": True, "visual": "foto", "wajib": [],
             "ingat": 60, "isi": "tips & trik teknologi untuk pengguna umum, langsung bisa dicoba; bukan tips yang "
                                 "sama dengan Tips & Trik @lantip.ai.id"},
    "urab": {"nama": "Kuliner", "format": "panjang", "boleh_pendek": True, "visual": "foto", "wajib": ["sumber"],
             "ingat": 90, "isi": "kuliner tidak melulu makanan jadi: sejarah bumbu, fungsi bumbu, kenapa bangsa "
                                 "tertentu suka makanan tertentu, dsb. Bersumber; hindari mitos populer"},
    "ukam": {"nama": "Polling", "format": "pendek", "visual": "tanpa", "wajib": ["polling"], "ingat": 60,
             "isi": "polling teknologi netral tanpa promosi (mis. LLM mana yang akan memimpin: Claude, OpenAI, "
                    "Gemini). Pertanyaan di postingan, 2–4 pilihan di field 'polling'"},
    "ujum": {"nama": "Petuah Islami", "format": "pendek", "visual": "foto", "wajib": ["sumber"], "ingat": 180,
             "isi": "petuah sufi atau tokoh Islam terkenal (mis. Ibnu 'Athaillah, al-Ghazali, Rumi, Hasan al-Bashri, "
                    "Imam Syafi'i, Ibnu Qayyim, Buya Hamka) dari sumber yang jelas (kitab/buku); jika sumbernya tidak "
                    "jelas, pilih petuah lain. DILARANG ayat Al-Qur'an dan hadis — termasuk 'keutamaan hari Jumat' "
                    "dari hadis; jangan mengutip sabda Nabi atau firman, dan jangan membuka dengan dalil (`simpan` "
                    "menolak penanda seperti HR., QS., Rasulullah, sabda, hadis, ayat). Gambar: kaligrafi atau foto "
                    "tempat (masjid, makam Mevlana, lanskap) dengan overlay — BUKAN gambar tokoh. Hindari isu "
                    "khilafiyah/sektarian"},
    "usab": {"nama": "Fun Fact Wisata", "format": "pendek", "visual": "foto", "wajib": ["sumber"], "ingat": 180,
             "isi": "fun fact wisata/geografi (negara terkecil, rekor dunia, keajaiban alam); rekor dicek dengan "
                    "sumber terbaru. Foto tempatnya dengan overlay"},
    "umin": {"nama": "Psikologi & Parenting", "format": "panjang", "boleh_pendek": True, "visual": "foto",
             "wajib": ["sumber"], "ingat": 90,
             "isi": "psikologi, parenting, atau relationship berbasis riset/buku; tanpa klaim diagnosis/terapi dan "
                    "tanpa cerita pribadi karangan. Foto relevan dengan overlay"},
}
SLOT = dict(sorted(((s, j) for slot in JADWAL.values() for s, j in slot.items()), key=lambda x: x[1]))
AKUN_SLOT = {s: a for a, slot in JADWAL.items() for s in slot}
# Slot yang formatnya utas panjang (4–7 postingan); slot lain 1 postingan pendek.
SLOT_PANJANG = {s for s, r in RUBRIK.items() if r["format"] == "panjang"}
# Akun yang slot terjadwalnya diposting otomatis tanpa usulan/persetujuan (1 opsi, langsung disetujui).
OTOMATIS = {"utama", "bisnis"}
# Akun nonaktif di Threads: slot Threads-nya tidak didaftarkan ke cron (cron-tabel), tidak tampil di status,
# dan tidak bisa diposting ke Threads. Slot sumber JADWAL_IG milik akun ini tetap dibuat, tetapi hanya untuk
# Instagram (slot_ig_saja). Jadwal & rubriknya tetap di sini agar mudah diaktifkan lagi (hapus dari set ini,
# lalu jalankan deploy dengan reset_cron). utama (@nasir19noor) dan bisnis (@lantip.ai.id): akun
# dinonaktifkan permanen oleh Threads.
NONAKTIF = {"utama", "bisnis"}
# Jadwal Instagram (post_instagram.py): slot IG -> slot sumber (rubriknya) + jam posting (WIB). Akun sumber
# nonaktif di Threads: konten dibuat khusus untuk Instagram (pendek = 1 gambar, panjang = carousel). Akun sumber
# aktif di Threads: cross-post utas yang sudah terposting. Akun Instagram = akun slot sumbernya (IG_*_<AKUN>).
# @lantip.ai.id: 2 postingan/hari. Rubrik lain (Kisah Fiktif, Fun Fact, Kutipan Tokoh, Tips & Trik, Berita)
# tidak dipublikasikan.
JADWAL_IG = {
    "ig10": {"dari": "jam08", "jam": "10:00"},  # Deep Dive     -> carousel
    "ig12": {"dari": "ai1", "jam": "12:00"},    # Berita AI 1   -> carousel, hanya bila disetujui di Telegram
    "ig15": {"dari": "ai2", "jam": "15:00"},    # Berita AI 2   -> carousel, hanya bila disetujui di Telegram
    "ig17": {"dari": "rp1", "jam": "17:00"},    # Repurpose     -> carousel, hanya bila disetujui di Telegram
    "ig19": {"dari": "jam16", "jam": "19:00"},  # Kisah Nyata   -> carousel
}
# Pipeline konten dengan tinjauan: slot khusus Instagram (tidak pernah ke Threads, walau akunnya aktif lagi) yang
# drafnya dibuat sekaligus oleh satu job pagi (JAM_TINJAU, Mode 9), dikirim ke Telegram dengan tombol
# Setuju / Revisi / Buang, dan baru diposting di jam JADWAL_IG-nya bila pemilik menyetujui. Bukan slot OTOMATIS.
BERITA_AI = ("ai1", "ai2")   # dibuat job pagi "Threads berita AI" (Mode 9) pada JAM_TINJAU
REPURPOSE = ("rp1",)         # dibuat atas permintaan pemilik (Mode 10, repurpose.py); tanpa job pembuat
TINJAU = BERITA_AI + REPURPOSE
JAM_TINJAU = "08:00"
# Tiap slot sumber hanya untuk satu slot IG (agar jam_tayang tidak ambigu) dan harus slot terjadwal.
_dari_ig = [j["dari"] for j in JADWAL_IG.values()]
if len(set(_dari_ig)) != len(_dari_ig) or not set(_dari_ig) <= set(SLOT):
    raise SystemExit(f"JADWAL_IG tidak sah: slot sumber harus unik dan ada di JADWAL ({_dari_ig})")
if not set(TINJAU) <= set(_dari_ig):
    raise SystemExit(f"TINJAU tidak sah: setiap slot tinjauan harus menjadi sumber JADWAL_IG ({TINJAU})")
del _dari_ig
# Akun slot manual bila pemilik tidak menyebut akun: utama, atau akun aktif pertama bila utama nonaktif.
# None: tidak ada akun Threads aktif (simpan slot manual ditolak).
AKUN_MANUAL = next((a for a in ("utama", *JADWAL) if a not in NONAKTIF), None)
# Akun Instagram bawaan post_instagram.py: akun slot sumber JADWAL_IG pertama.
AKUN_IG = next((AKUN_SLOT[j["dari"]] for j in JADWAL_IG.values()), None)


def ig_dari(slot: str):
    """Nama slot IG yang sumbernya `slot`, atau None."""
    return next((ig for ig, j in JADWAL_IG.items() if j["dari"] == slot), None)


def slot_ig_saja(slot: str) -> bool:
    """Slot terjadwal khusus Instagram: slot tinjauan (TINJAU), atau slot akun nonaktif di Threads yang tetap
    dibuat untuk Instagram."""
    return bool(slot in SLOT and ig_dari(slot) and (slot in TINJAU or AKUN_SLOT[slot] in NONAKTIF))


def jam_tayang(slot: str) -> str:
    """Jam posting slot terjadwal (HH:MM WIB): jam Instagram untuk slot IG saja, selain itu jam Threads."""
    return JADWAL_IG[ig_dari(slot)]["jam"] if slot_ig_saja(slot) else SLOT[slot]


def ig_terkunci(s: dict) -> bool:
    """Konten slot sudah/sedang ke Instagram (atau gagal di sana): tidak boleh diganti/dilewati/ditimpa."""
    return ((s or {}).get("ig") or {}).get("status") in ("memposting", "terposting", "gagal")


def jam_buat(slot: str) -> str:
    """Jam cron pembuat konten slot otomatis: 60 menit sebelum posting (jam_tayang) untuk utas panjang (riset
    lebih lama), 30 menit untuk pendek. Slot tinjauan: JAM_TINJAU (satu job untuk semua drafnya).
    cron-setup.sh membaca jam ini lewat `antrian cron-tabel`/`cron-ig`/`cron-tinjau`."""
    if slot in TINJAU:
        return JAM_TINJAU
    j, m = map(int, jam_tayang(slot).split(":"))
    t = j * 60 + m - (60 if slot in SLOT_PANJANG else 30)
    return f"{t // 60:02d}:{t % 60:02d}"


def slot_aktif(slot: str, tanggal: str) -> bool:
    """Slot terjadwal berjalan pada tanggal ini? (slot mingguan hanya pada harinya)."""
    if slot not in HARI:
        return True
    return HARI[slot] == (dt.date.fromisoformat(tanggal).weekday() + 1) % 7


def slot_type(s: str) -> str:
    """Validasi nama slot untuk argparse."""
    if s in SLOT or re.fullmatch(r"manual\d+", s):
        return s
    raise argparse.ArgumentTypeError(f"slot tidak dikenal: {s} ({', '.join(SLOT)} atau manualN)")


AKUN_UTAMA = "utama"


def akun_type(s: str) -> str:
    """Nama akun: huruf kecil dan angka, diawali huruf (jadi akhiran nama variabel env)."""
    s = s.strip().lstrip("@").lower()
    if re.fullmatch(r"[a-z][a-z0-9]{0,19}", s):
        return s
    raise argparse.ArgumentTypeError(f"nama akun tidak sah: {s} (huruf kecil/angka, diawali huruf)")


def akun_slot(s: dict) -> str:
    return (s or {}).get("akun") or AKUN_UTAMA


ENV_FILE = Path(os.path.expanduser("~/.hermes/.env"))


def muat_env() -> None:
    """Isi os.environ dari ~/.hermes/.env (yang sudah ada di environment menang)."""
    if ENV_FILE.exists():
        for baris in ENV_FILE.read_text().splitlines():
            baris = baris.strip()
            if baris and not baris.startswith("#") and "=" in baris:
                k, v = baris.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# Handle bawaan untuk watermark gambar bila THREADS_HANDLE[_AKUN] belum diisi di .env.
HANDLE_BAWAAN = {"utama": "@nasir19noor", "bisnis": "@lantip.ai.id"}


def handle_akun(akun: str) -> str:
    """Handle Threads akun (THREADS_HANDLE untuk utama, THREADS_HANDLE_<AKUN> untuk lainnya)."""
    muat_env()
    nama = "THREADS_HANDLE" if akun == AKUN_UTAMA else f"THREADS_HANDLE_{akun.upper()}"
    h = os.environ.get(nama, "").strip() or HANDLE_BAWAAN.get(akun, "")
    if not h:
        sys.exit(f"Handle akun {akun} tidak diketahui: isi {nama} di ~/.hermes/.env")
    return h if h.startswith("@") else "@" + h


def handle_watermark(akun: str = "", slot: str = "") -> str:
    """Handle untuk watermark gambar: dari --akun (nama akun atau @handle), atau dari akun pemilik slot."""
    if akun.startswith("@"):
        return akun
    if akun:
        return handle_akun(akun_type(akun))
    if slot in AKUN_SLOT:
        return handle_akun(AKUN_SLOT[slot])
    sys.exit("Sebutkan --akun <nama akun> atau --slot <slot terjadwal> agar watermark sesuai akun yang memposting.")


def berkas_watermark(gambar) -> Path:
    """File pendamping gambar yang mencatat handle watermark-nya (ditulis render_visual/render_html)."""
    return Path(os.path.expanduser(str(gambar)) + ".akun")


def jam_slot(slot: str, s: dict = None) -> str:
    if slot_ig_saja(slot):
        return f"{jam_tayang(slot)} WIB (Instagram {ig_dari(slot)})"
    if slot in SLOT:
        return SLOT[slot] + " WIB"
    return (s or {}).get("jadwal") or "menunggu instruksi"
BATAS = 500
BATAS_POLLING = 25  # panjang pilihan polling di aplikasi Threads
# Permintaan pemilik: konten terjadwal tanpa ayat Al-Qur'an dan hadis (penanda kutipan dalil).
DALIL = re.compile(
    r"\bH\.?\s?R\.?\s+(?:al-)?(?:Bukhari|Muslim|Abu|Tirmidzi|Tirmizi|Ahmad|Ibnu|Ibn|Nasa'?i|Thabrani|Baihaqi|"
    r"Hakim|Malik|Daruquthni|Darimi|Muttafaq)"                       # HR. Muslim, HR Bukhari
    r"|\bQ\.?\s?S\.?\s*(?:[A-Z][\w'-]*[\s.]*)*\(?\d+\)?\s*:\s*\d+"      # QS. Al-Baqarah 2:286, QS 2:286
    r"|\bQ\.?\s?S\.?\s+(?:A[dlnrstz]|Yasin|Yusuf|Maryam|Ibrahim|Luqman|Th?aha|Hud|Yunus|Muhammad)[\s-]"  # QS. Al-…
    r"|ﷺ|ﷻ|\bRasulullah\b|\bNabi\s+(?:Muhammad\s+)?(?:SAW|bersabda)\b|\bsabda\b|\bberfirman\b"
    r"|\bhadit?s\b|\bal-?qur'?an\b|\bsurah\b|\bayat\b", re.I)
DATA = Path(os.path.expanduser(os.environ.get(
    "KONTEN_DATA_DIR", "~/.hermes/konten-threads/antrian")))


def hari_ini() -> str:
    return dt.datetime.now(WIB).date().isoformat()


def panjang_threads(teks: str) -> int:
    """Perkiraan hitungan Threads: huruf biasa = 1, emoji/simbol = jumlah byte UTF-8."""
    n = 0
    for ch in teks:
        cat = unicodedata.category(ch)
        if ord(ch) > 0x2000 and (cat.startswith("S") or ord(ch) > 0xFFFF or cat == "Cf"):
            n += len(ch.encode("utf-8"))
        else:
            n += 1
    return n


def berkas(tanggal: str) -> Path:
    return DATA / f"{tanggal}.json"


def muat(tanggal: str) -> dict:
    p = berkas(tanggal)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"tanggal": tanggal, "slot": {}}


def tulis(data: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    p = berkas(data["tanggal"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


try:
    import fcntl
except ImportError:  # Windows (uji lokal): tanpa kunci antar-proses
    fcntl = None


@contextlib.contextmanager
def kunci(tanggal: str):
    """Kunci eksklusif antar-proses selama baca-ubah-tulis file antrian tanggal itu, agar dua proses
    (mis. dua job posting slot yang sama, atau posting + simpan) tidak saling menimpa."""
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA / f".{tanggal}.lock", "a") as f:
        if fcntl:
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_UN)


# Status `memposting` yang lebih tua dari ini dianggap macet (proses mati di tengah jalan): pemilik boleh
# `setujui`/`skip` lagi setelah mengecek Threads. post_threads sendiri tidak pernah mengulang otomatis.
MACET_MENIT = 15


def sedang_diposting(s: dict) -> bool:
    """Slot sedang diposting oleh proses lain (status memposting yang belum macet)?"""
    if (s or {}).get("status") != "memposting":
        return False
    try:
        mulai = dt.datetime.fromisoformat(s.get("mulai_posting", ""))
    except ValueError:
        return True
    return dt.datetime.now(WIB) - mulai < dt.timedelta(minutes=MACET_MENIT)


def validasi_opsi(o: dict, slot: str, idx: int) -> list:
    err = []
    posts = o.get("posts")
    if not isinstance(posts, list) or not posts:
        return [f"opsi {idx}: 'posts' wajib berupa array tidak kosong"]
    r = RUBRIK.get(slot, {})
    fmt = o.get("format") or ("pendek" if r.get("boleh_pendek") and len(posts) == 1 else
                              "panjang" if slot in SLOT_PANJANG else "pendek")
    if fmt not in ("panjang", "pendek"):
        return [f"opsi {idx}: format harus 'panjang' atau 'pendek'"]
    if r and fmt != r["format"] and not (r.get("boleh_pendek") and fmt == "pendek"):
        return [f"opsi {idx}: slot {slot} ({r['nama'] or 'terjadwal'}) formatnya {r['format']}"]
    err += validasi_rubrik(o, slot, idx)
    o["format"] = fmt
    if fmt == "panjang" and not (2 <= len(posts) <= 10):
        err.append(f"opsi {idx}: format panjang sebaiknya 4–7 postingan (sekarang {len(posts)})")
    if fmt == "pendek" and len(posts) != 1:
        err.append(f"opsi {idx}: format pendek harus 1 postingan (sekarang {len(posts)})")
    for j, t in enumerate(posts, 1):
        n = panjang_threads(t)
        if n > BATAS:
            err.append(f"opsi {idx} postingan {j}: {n} karakter (> {BATAS}), persingkat")
        if t.count("http") > 5:
            err.append(f"opsi {idx} postingan {j}: lebih dari 5 tautan")
    g = o.get("gambar")
    if g and not Path(os.path.expanduser(g)).exists():
        err.append(f"opsi {idx}: gambar tidak ditemukan: {g}")
    tag = (o.get("tag") or "").lstrip("#")
    if any(c in tag for c in ".&"):
        err.append(f"opsi {idx}: tag tidak boleh berisi '.' atau '&'")
    o["tag"] = tag
    return err


def validasi_rubrik(o: dict, slot: str, idx: int) -> list:
    """Syarat rubrik slot terjadwal (RUBRIK[slot]['wajib'] dan visual 'tanpa')."""
    r = RUBRIK.get(slot)
    if not r:
        return []
    err, nama, pertama = [], r["nama"] or slot, o["posts"][0]
    if "fiktif" in r["wajib"] and "fiktif" not in pertama.lower():
        err.append(f"opsi {idx}: rubrik {nama} — postingan 1 wajib menyatakan bahwa kisah ini fiktif")
    if "tautan" in r["wajib"] and not re.search(r"https?://\S+", pertama):
        err.append(f"opsi {idx}: rubrik {nama} — postingan 1 wajib memuat URL berita")
    if "sumber" in r["wajib"] and not [u for u in o.get("sumber") or [] if str(u).startswith("http")]:
        err.append(f"opsi {idx}: rubrik {nama} — isi 'sumber' dengan URL yang dibaca")
    dalil = next((m.group(0) for t in o["posts"] for m in [DALIL.search(t)] if m), None)
    if dalil:
        err.append(f"opsi {idx}: konten terjadwal tidak boleh memuat ayat Al-Qur'an atau hadis (ditemukan "
                   f"\"{dalil}\") — pakai petuah ulama/sufi/tokoh Islam, bukan dalil")
    if r["visual"] == "tanpa" and o.get("gambar"):
        err.append(f"opsi {idx}: rubrik {nama} tanpa gambar — hapus 'gambar'")
    if "polling" in r["wajib"]:
        p = o.get("polling")
        if not (isinstance(p, list) and 2 <= len(p) <= 4 and all(isinstance(x, str) and x.strip() for x in p)):
            err.append(f"opsi {idx}: rubrik {nama} — isi 'polling' dengan 2–4 pilihan teks")
        elif any(len(x) > BATAS_POLLING for x in p):
            err.append(f"opsi {idx}: pilihan polling maks {BATAS_POLLING} karakter")
    elif o.get("polling"):
        err.append(f"opsi {idx}: 'polling' hanya untuk rubrik Polling")
    return err


def baca_stdin() -> dict:
    raw = sys.stdin.read()
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        sys.exit(f"JSON tidak valid: {e}")


def cmd_simpan(a):
    masuk = baca_stdin()
    opsi = masuk.get("opsi", [])
    err = [e for i, o in enumerate(opsi, 1) for e in validasi_opsi(o, a.slot, i)]
    if not opsi:
        err.append("tidak ada opsi")
    if err:
        sys.exit("GAGAL VALIDASI:\n- " + "\n- ".join(err))
    if a.slot in SLOT and not slot_aktif(a.slot, a.tanggal):
        sys.exit(f"Slot {a.slot} hanya hari {NAMA_HARI[HARI[a.slot]]}, bukan {a.tanggal}.")
    if a.slot in SLOT:
        pemilik_slot = AKUN_SLOT[a.slot]
        if a.akun and a.akun != pemilik_slot:
            sys.exit(f"Slot {a.slot} terjadwal untuk akun {pemilik_slot}; "
                     f"slot akun {a.akun}: {', '.join(JADWAL.get(a.akun, {})) or 'tidak ada'} (atau slot manual).")
        a.akun = pemilik_slot
    else:
        a.akun = a.akun or AKUN_MANUAL
        if a.akun is None:
            sys.exit("Tidak ada akun Threads aktif (antrian.NONAKTIF): slot manual tidak bisa disimpan.")
    if a.akun in NONAKTIF and not slot_ig_saja(a.slot):
        sys.exit(f"Akun {a.akun} nonaktif (antrian.NONAKTIF): tidak bisa diposting. "
                 f"Akun aktif: {', '.join(x for x in JADWAL if x not in NONAKTIF)}.")
    tujuan = handle_akun(a.akun)
    salah = [f"opsi {i}: watermark gambar {h}, padahal posting ke {tujuan} — render ulang dengan --akun {a.akun}"
             for i, o in enumerate(opsi, 1) if o.get("gambar") and berkas_watermark(o["gambar"]).exists()
             for h in [berkas_watermark(o["gambar"]).read_text(encoding="utf-8").strip()] if h.lower() != tujuan.lower()]
    if salah:
        sys.exit("GAGAL VALIDASI:\n- " + "\n- ".join(salah))
    otomatis = slot_otomatis(a.slot)
    if otomatis and len(opsi) != 1:
        sys.exit(f"Slot {a.slot} otomatis (akun {a.akun}, tanpa usulan): simpan tepat 1 opsi, bukan {len(opsi)}.")
    if a.slot in TINJAU and len(opsi) != 1:
        sys.exit(f"Slot {a.slot} = satu draf untuk ditinjau di Telegram: simpan tepat 1 opsi, bukan {len(opsi)}.")
    with kunci(a.tanggal):
        d = muat(a.tanggal)
        lama = d["slot"].get(a.slot, {})
        if ig_terkunci(lama):
            sys.exit(pesan_ig_terkunci(a.slot, lama, "ditimpa"))
        if lama.get("status") == "terposting":
            sys.exit(f"Slot {a.slot} sudah terposting hari ini.")
        if lama.get("status") in ("memposting", "gagal"):
            sys.exit(f"Slot {a.slot} berstatus {lama['status']} (posting sudah dimulai) — cek Threads dulu; "
                     f"pemilik bisa `setujui` atau `skip` setelahnya.")
        d["slot"][a.slot] = {"status": "disetujui" if otomatis else "menunggu",
                             "disetujui": 1 if otomatis else None,
                             "opsi": opsi, "akun": a.akun, "jadwal": a.jadwal or None, "otomatis": otomatis,
                             "dibuat": dt.datetime.now(WIB).isoformat(timespec="seconds")}
        tulis(d)
    if otomatis:
        print(f"Tersimpan & disetujui otomatis: {a.tanggal} slot {a.slot} (akun {a.akun}), posting {jam_slot(a.slot)}.")
    elif a.slot in TINJAU:
        print(f"Draf tersimpan: {a.tanggal} slot {a.slot} (akun {a.akun}), menunggu persetujuan di Telegram; "
              f"tayang {jam_slot(a.slot)} bila disetujui.")
    else:
        print(f"Tersimpan: {a.tanggal} slot {a.slot} (akun {a.akun}), {len(opsi)} opsi.")


def pesan_ig_terkunci(slot: str, s: dict, aksi: str) -> str:
    ig = s.get("ig") or {}
    rinci = ig.get("tautan") or ig.get("galat") or (f"sejak {ig['mulai']}" if ig.get("mulai") else "")
    return (f"Slot {slot} berstatus Instagram {ig.get('status')}{f' ({rinci})' if rinci else ''}, "
            f"tidak bisa {aksi}. Cek Instagram dulu; pemilik bisa `antrian ig-ulang --slot {slot}`.")


def slot_otomatis(slot: str) -> bool:
    return slot in SLOT and AKUN_SLOT[slot] in OTOMATIS and slot not in TINJAU


def tayang_lewat(slot: str, tanggal: str, sekarang: dt.datetime = None) -> bool:
    """Jam tayang slot IG saja pada `tanggal` sudah lewat (job Instagram-nya sudah berjalan)."""
    if not slot_ig_saja(slot):
        return False
    sekarang = sekarang or dt.datetime.now(WIB)
    j, m = map(int, jam_tayang(slot).split(":"))
    jadwal = dt.datetime.combine(dt.date.fromisoformat(tanggal), dt.time(j, m), tzinfo=WIB)
    return sekarang >= jadwal


def ambil_slot(d, slot):
    s = d["slot"].get(slot)
    if not s:
        sys.exit(f"Belum ada usulan untuk slot {slot} tanggal {d['tanggal']}.")
    return s


def cmd_ganti(a):
    o = baca_stdin()
    err = validasi_opsi(o, a.slot, a.opsi)
    if err:
        sys.exit("GAGAL VALIDASI:\n- " + "\n- ".join(err))
    with kunci(a.tanggal):
        d = muat(a.tanggal)
        s = ambil_slot(d, a.slot)
        if ig_terkunci(s):
            sys.exit(pesan_ig_terkunci(a.slot, s, "direvisi"))
        if s["status"] in ("terposting", "memposting", "gagal"):
            sys.exit(f"Slot {a.slot} berstatus {s['status']}, tidak bisa direvisi.")
        if not 1 <= a.opsi <= len(s["opsi"]):
            sys.exit(f"Opsi {a.opsi} tidak ada (1–{len(s['opsi'])}).")
        s["opsi"][a.opsi - 1] = o
        if s.get("otomatis"):
            tulis(d)  # slot otomatis tetap disetujui
            print(f"Opsi {a.opsi} slot {a.slot} diperbarui, tetap diposting otomatis {jam_slot(a.slot)}.")
            return
        if s.get("disetujui") == a.opsi and s["status"] == "disetujui":
            s["status"] = "menunggu"  # revisi membatalkan persetujuan lama
            s["disetujui"] = None
        tulis(d)
    print(f"Opsi {a.opsi} slot {a.slot} diperbarui. Perlu persetujuan ulang.")


def cmd_setujui(a):
    with kunci(a.tanggal):
        d = muat(a.tanggal)
        s = ambil_slot(d, a.slot)
        if s["status"] == "terposting":
            sys.exit(f"Slot {a.slot} sudah terposting.")
        if ig_terkunci(s):
            sys.exit(pesan_ig_terkunci(a.slot, s, "disetujui ulang"))
        if sedang_diposting(s):
            sys.exit(f"Slot {a.slot} sedang diposting (sejak {s.get('mulai_posting')}).")
        if not 1 <= a.opsi <= len(s["opsi"]):
            sys.exit(f"Opsi {a.opsi} tidak ada (1–{len(s['opsi'])}).")
        # Dari `gagal`/`memposting` macet: pemilik sudah mengecek Threads dan mengizinkan posting ulang.
        s["status"], s["disetujui"] = "disetujui", a.opsi
        for k in ("mulai_posting", "galat", "media_ids"):
            s.pop(k, None)
        if a.jadwal:
            s["jadwal"] = a.jadwal
        tulis(d)
    print(f"Disetujui: slot {a.slot} opsi {a.opsi}, posting {jam_slot(a.slot, s)}.")
    if tayang_lewat(a.slot, a.tanggal):
        # Job Instagram slot ini sudah berjalan (dan melewatinya karena belum disetujui): posting sekarang.
        print(f"TAYANG_LEWAT: jam {jam_tayang(a.slot)} WIB sudah lewat — posting sekarang: "
              f"jalankan post_instagram --dari {a.slot} --tanggal {a.tanggal}")


def cmd_skip(a):
    with kunci(a.tanggal):
        d = muat(a.tanggal)
        s = d["slot"].setdefault(a.slot, {"opsi": []})
        if ig_terkunci(s):
            sys.exit(pesan_ig_terkunci(a.slot, s, "dilewati"))
        if s.get("status") == "terposting":
            sys.exit(f"Slot {a.slot} sudah terposting.")
        if sedang_diposting(s):
            sys.exit(f"Slot {a.slot} sedang diposting (sejak {s.get('mulai_posting')}), tidak bisa dilewati.")
        s["status"], s["disetujui"] = "dilewati", None
        tulis(d)
    print(f"Slot {a.slot} dilewati.")


def cmd_status(a):
    d = muat(a.tanggal)
    print(f"Status {d['tanggal']}:")
    # Slot terjadwal: aktif di Threads, slot IG saja, atau sudah ada di file; diurutkan menurut jam tayangnya
    # (jam Instagram untuk slot IG saja). Slot Threads akun NONAKTIF tanpa konten disembunyikan.
    semua = sorted((s for s in SLOT if (slot_aktif(s, d["tanggal"]) and (AKUN_SLOT[s] not in NONAKTIF
                                                                         or slot_ig_saja(s))) or s in d["slot"]),
                   key=lambda s: (jam_tayang(s), s))
    semua += sorted(k for k in d["slot"] if k not in SLOT)
    for sl in semua:
        s = d["slot"].get(sl)
        jam = (f"{jam_tayang(sl)} WIB, Instagram {ig_dari(sl)}" if slot_ig_saja(sl) else jam_slot(sl, s))
        if not s:
            print(f"- {sl} ({jam}): [{AKUN_SLOT[sl]}] belum ada "
                  f"{'draf' if sl in TINJAU else 'konten' if slot_ig_saja(sl) else 'usulan'}")
            continue
        info = f"[{akun_slot(s)}] " + s["status"]
        if sl in TINJAU and s["status"] == "menunggu":
            info += f" persetujuan Telegram ({s['opsi'][0].get('topik', '') if s.get('opsi') else ''})"
        if s.get("disetujui"):
            info += f" (opsi {s['disetujui']}: {s['opsi'][s['disetujui'] - 1].get('topik', '')})"
        if s.get("tautan"):
            info += f" → {s['tautan']}"
        if s.get("ig"):
            info += f" | Instagram {s['ig'].get('status')}" + (f" → {s['ig']['tautan']}" if s["ig"].get("tautan")
                                                              else "")
        if s["status"] in ("memposting", "gagal"):
            info += f" ({len(s.get('media_ids') or [])} postingan terbit" + (
                f"; {s['galat']})" if s.get("galat") else f", mulai {s.get('mulai_posting')})")
        print(f"- {sl} ({jam}): {info}")


def baris_riwayat(hari_ke_belakang: int, slot: str = ""):
    hari = dt.datetime.now(WIB).date()
    for i in range(hari_ke_belakang):
        t = (hari - dt.timedelta(days=i)).isoformat()
        if not berkas(t).exists():
            continue
        d = muat(t)
        for sl, s in d["slot"].items():
            if slot and sl != slot:
                continue
            for k, o in enumerate(s.get("opsi", []), 1):
                terbit = s.get("status") == "terposting" or (s.get("ig") or {}).get("status") == "terposting"
                tanda = "✔ diposting" if terbit and s.get("disetujui") == k else "usulan"
                yield f"{t} {sl} ({akun_slot(s)}) [{tanda}] {o.get('kategori', '')}: {o.get('topik', '')}"


def cmd_riwayat(a):
    for b in baris_riwayat(a.hari, a.slot):
        print(b)


def cmd_rubrik(a):
    """Petunjuk isi slot terjadwal + topik slot itu yang sudah dipakai (agar tidak berulang)."""
    r = RUBRIK[a.slot]
    if slot_ig_saja(a.slot):
        print(f"Slot {a.slot} (akun {AKUN_SLOT[a.slot]} {handle_akun(AKUN_SLOT[a.slot])})")
        print(f"Tayang: Instagram {jam_tayang(a.slot)} WIB ({ig_dari(a.slot)}), tidak ke Threads")
    else:
        print(f"Slot {a.slot} ({SLOT[a.slot]} WIB, akun {AKUN_SLOT[a.slot]} {handle_akun(AKUN_SLOT[a.slot])})")
    fmt = r["format"] + (" (boleh pendek 1 postingan bila bahannya sedikit)" if r.get("boleh_pendek") else "")
    print(f"Rubrik: {r['nama'] or '-'} | format {fmt} | visual {r['visual']} | "
          f"wajib: {', '.join(r['wajib']) or '-'}\nTema akun: {TEMA[AKUN_SLOT[a.slot]]}\nIsi: {r['isi']}")
    lama = list(baris_riwayat(r["ingat"], a.slot))
    print(f"\nTopik slot ini {r['ingat']} hari terakhir (jangan diulang):")
    print("\n".join(lama) if lama else "(belum ada)")
    print("\nSlot lain hari ini:")
    print("\n".join(b for b in baris_riwayat(1) if f" {a.slot} " not in b) or "(belum ada)")


def cmd_cron_tabel(a):
    """Untuk cron-setup.sh, satu slot per baris:
    akun slot menit_buat jam_buat menit_posting jam_posting hari(cron: * atau 0–6) format"""
    for sl, jam in SLOT.items():
        if AKUN_SLOT[sl] in NONAKTIF or sl in TINJAU:
            continue
        jb = jam_buat(sl)
        print(AKUN_SLOT[sl], sl, int(jb[3:]), int(jb[:2]), int(jam[3:]), int(jam[:2]), HARI.get(sl, "*"),
              RUBRIK[sl]["format"])


def cmd_cron_ig(a):
    """Untuk cron-setup.sh, satu slot Instagram (JADWAL_IG) per baris, termasuk sumber milik akun NONAKTIF:
    akun slot_ig slot_sumber menit jam menit_buat jam_buat format
    menit_buat jam_buat = jam job pembuat konten slot IG saja (akun sumber NONAKTIF di Threads); `- -` bila
    akun sumber aktif di Threads (cross-post: job pembuatnya sudah ada dari cron-tabel) atau slot tinjauan
    (drafnya dibuat job `cron-tinjau`)."""
    for ig, j in JADWAL_IG.items():
        dari = j["dari"]
        akun = AKUN_SLOT[dari]
        buat = ("-", "-")
        if akun in NONAKTIF and dari not in TINJAU:
            jb = jam_buat(dari)
            buat = (int(jb[3:]), int(jb[:2]))
        print(akun, ig, dari, int(j["jam"][3:]), int(j["jam"][:2]), *buat, RUBRIK[dari]["format"])


def cmd_cron_tinjau(a):
    """Untuk cron-setup.sh, satu baris job pembuat draf Berita AI (Mode 9), atau kosong bila BERITA_AI kosong:
    akun menit jam slot1,slot2,… (slot REPURPOSE tidak punya job pembuat: dibuat atas permintaan)"""
    if BERITA_AI:
        print(AKUN_SLOT[BERITA_AI[0]], int(JAM_TINJAU[3:]), int(JAM_TINJAU[:2]), ",".join(BERITA_AI))


def cmd_ig_ulang(a):
    with kunci(a.tanggal):
        d = muat(a.tanggal)
        s = ambil_slot(d, a.slot)
        ig = s.get("ig") or {}
        if ig.get("status") == "terposting":
            sys.exit(f"Instagram slot {a.slot} sudah terposting: {ig.get('tautan')}")
        s.pop("ig", None)
        tulis(d)
    print(f"Cross-post Instagram slot {a.slot} boleh dijalankan lagi.")


def cmd_ambil(a):
    d = muat(a.tanggal)
    s = ambil_slot(d, a.slot)
    if s["status"] != "disetujui":
        print(json.dumps({"status": s["status"]}))
        sys.exit(2)
    print(json.dumps(s["opsi"][s["disetujui"] - 1], ensure_ascii=False, indent=2))


def cmd_slot_baru(a):
    d = muat(a.tanggal)
    n = 1
    while f"manual{n}" in d["slot"]:
        n += 1
    print(f"manual{n}")


def baris_jadwal_ig(akun: str) -> list:
    """Baris jadwal Instagram akun ini (urut jam): slot IG, jam, slot sumber, rubrik, format, jam pembuatan."""
    hasil = []
    for ig, j in sorted(JADWAL_IG.items(), key=lambda x: x[1]["jam"]):
        dari = j["dari"]
        if AKUN_SLOT[dari] != akun:
            continue
        r = RUBRIK[dari]
        buat = ("draf atas permintaan (repurpose), tayang bila disetujui di Telegram" if dari in REPURPOSE else
                f"draf {jam_buat(dari)}, tayang bila disetujui di Telegram" if dari in TINJAU else
                f"dibuat {jam_buat(dari)}" if slot_ig_saja(dari) else "cross-post setelah terposting di Threads")
        hasil.append(f"  {ig} {j['jam']} ← {dari} {r['nama']} {r['format']}, {buat}")
    return hasil


def cmd_jadwal(a):
    for akun, slot in JADWAL.items():
        ig = baris_jadwal_ig(akun)
        if akun in NONAKTIF:
            print(f"{akun} ({handle_akun(akun)}): Threads NONAKTIF" + ("; Instagram:" if ig else ", tidak dijadwalkan"))
            if ig:
                print(f"  tema {TEMA[akun]}")
                print("\n".join(ig))
            continue
        cara = "otomatis tanpa usulan" if akun in OTOMATIS else "usulan + persetujuan"
        print(f"{akun} ({handle_akun(akun)}): tema {TEMA[akun]} ({cara})")
        if ig:
            print("  Instagram:\n" + "\n".join(ig))
        for s, j in slot.items():
            if s in TINJAU:
                continue  # khusus Instagram, sudah tercantum di baris Instagram
            r = RUBRIK[s]
            hari = NAMA_HARI[HARI[s]] if s in HARI else "setiap hari"
            fmt = r["format"] + ("/pendek" if r.get("boleh_pendek") else "")
            print(f"  {s:<6} {hari:<11} {j}  {r['nama'] or '-':<22} {fmt:<14} visual {r['visual']:<10} "
                  f"dibuat {jam_buat(s) if akun in OTOMATIS else '-'}")


def klaim_posting(tanggal: str, slot: str) -> dict:
    """Ubah status slot `disetujui` → `memposting` secara atomik (di bawah kunci), sebelum apa pun dikirim ke
    Threads. Proses kedua untuk slot yang sama (job cron dobel, agen menjalankan ulang perintah yang masih
    berjalan) melihat `memposting` dan berhenti — inilah pencegah posting ganda. Keluar dengan kode 2 bila slot
    tidak bisa diposting."""
    with kunci(tanggal):
        d = muat(tanggal)
        s = d["slot"].get(slot)
        if not s:
            print(f"Belum ada usulan slot {slot} ({tanggal})."); sys.exit(2)
        if s["status"] == "memposting":
            print(f"Slot {slot} sedang/sudah diposting oleh proses lain (mulai {s.get('mulai_posting')}). "
                  f"JANGAN dijalankan ulang — cek `antrian status` atau Threads."); sys.exit(2)
        if s["status"] == "gagal":
            print(f"Slot {slot} gagal di tengah posting ({len(s.get('media_ids') or [])} postingan sudah terbit). "
                  f"Tidak diulang otomatis; pemilik mengecek Threads lalu `setujui` bila ingin posting ulang.")
            sys.exit(2)
        if s["status"] != "disetujui":
            print(f"Slot {slot} berstatus '{s['status']}', tidak diposting."); sys.exit(2)
        s.update(status="memposting", mulai_posting=dt.datetime.now(WIB).isoformat(timespec="seconds"),
                 media_ids=[])
        tulis(d)
        return s


def _ubah_slot(tanggal: str, slot: str, **kolom) -> None:
    with kunci(tanggal):
        d = muat(tanggal)
        d["slot"][slot].update(**kolom)
        tulis(d)


def catat_media(tanggal, slot, ids):
    """Simpan media id yang sudah terbit (dipanggil setelah tiap postingan)."""
    _ubah_slot(tanggal, slot, media_ids=list(ids))


def batal_posting(tanggal, slot):
    """Gagal sebelum ada yang terbit: kembali `disetujui`, aman diulang."""
    _ubah_slot(tanggal, slot, status="disetujui", mulai_posting=None)


def gagal_posting(tanggal, slot, ids, galat):
    """Gagal setelah (mungkin) ada yang terbit: `gagal`, tidak boleh diulang otomatis."""
    _ubah_slot(tanggal, slot, status="gagal", media_ids=list(ids), galat=str(galat)[:500])


def tandai_terposting(tanggal, slot, tautan, ids):
    _ubah_slot(tanggal, slot, status="terposting", tautan=tautan, media_ids=list(ids),
               diposting=dt.datetime.now(WIB).isoformat(timespec="seconds"))


# ---- Cross-post Instagram: status di slot sumber, kunci "ig" (lihat post_instagram.py) ----

def klaim_ig(tanggal: str, slot: str) -> dict:
    """Seperti klaim_posting, untuk Instagram. Slot IG saja (slot_ig_saja): konten harus `disetujui`;
    cross-post: slot Threads harus sudah terposting. Status ig kosong → `memposting` secara atomik.
    Proses kedua (job dobel) berhenti dengan kode 2."""
    with kunci(tanggal):
        d = muat(tanggal)
        s = d["slot"].get(slot)
        status = (s or {}).get("status", "kosong")
        if slot_ig_saja(slot):
            if status != "disetujui":
                print(f"Slot {slot} ({tanggal}) belum punya konten disetujui (status {status}); "
                      f"Instagram dilewati."); sys.exit(2)
        elif status != "terposting":
            print(f"Slot {slot} ({tanggal}) belum terposting di Threads (status {status}); "
                  f"Instagram dilewati."); sys.exit(2)
        ig = s.get("ig") or {}
        if ig.get("status") == "terposting":
            print(f"Slot {slot} sudah di Instagram: {ig.get('tautan')}"); sys.exit(2)
        if ig.get("status") in ("memposting", "gagal"):
            print(f"Instagram slot {slot} berstatus {ig['status']} (sejak {ig.get('mulai')}). Tidak diulang "
                  f"otomatis — cek Instagram, lalu pemilik `antrian ig-ulang --slot {slot}`."); sys.exit(2)
        s["ig"] = {"status": "memposting", "mulai": dt.datetime.now(WIB).isoformat(timespec="seconds")}
        tulis(d)
        return s


def ubah_ig(tanggal: str, slot: str, **kolom) -> None:
    """Perbarui status Instagram slot; status=None menghapusnya (gagal sebelum terbit: aman diulang)."""
    with kunci(tanggal):
        d = muat(tanggal)
        s = d["slot"][slot]
        if kolom.get("status") is None:
            s.pop("ig", None)
        else:
            s.setdefault("ig", {}).update(**kolom)
        tulis(d)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nama, fn, opsi in [("simpan", cmd_simpan, False), ("ganti", cmd_ganti, True),
                           ("setujui", cmd_setujui, True), ("skip", cmd_skip, False),
                           ("ambil", cmd_ambil, False)]:
        p = sub.add_parser(nama)
        p.add_argument("--slot", required=True, type=slot_type)
        if opsi:
            p.add_argument("--opsi", required=True, type=int)
        if nama in ("simpan", "setujui"):
            p.add_argument("--jadwal", default="", help="Teks jadwal posting, mis. 'sekarang' atau '2026-11-20 15:30 WIB'")
        if nama == "simpan":
            p.add_argument("--akun", default=None, type=akun_type,
                           help="Akun Threads tujuan (slot terjadwal: akun pemilik slot; manual: default utama)")
        p.add_argument("--tanggal", default=hari_ini())
        p.set_defaults(fn=fn)
    p = sub.add_parser("status"); p.add_argument("--tanggal", default=hari_ini()); p.set_defaults(fn=cmd_status)
    p = sub.add_parser("slot-baru"); p.add_argument("--tanggal", default=hari_ini()); p.set_defaults(fn=cmd_slot_baru)
    p = sub.add_parser("jadwal"); p.set_defaults(fn=cmd_jadwal)
    p = sub.add_parser("riwayat"); p.add_argument("--hari", type=int, default=7)
    p.add_argument("--slot", default="", help="hanya slot ini"); p.set_defaults(fn=cmd_riwayat)
    p = sub.add_parser("rubrik"); p.add_argument("--slot", required=True, choices=list(SLOT))
    p.set_defaults(fn=cmd_rubrik)
    p = sub.add_parser("cron-tabel"); p.set_defaults(fn=cmd_cron_tabel)
    p = sub.add_parser("cron-ig"); p.set_defaults(fn=cmd_cron_ig)
    p = sub.add_parser("cron-tinjau"); p.set_defaults(fn=cmd_cron_tinjau)
    p = sub.add_parser("ig-ulang"); p.add_argument("--slot", required=True, type=slot_type)
    p.add_argument("--tanggal", default=hari_ini()); p.set_defaults(fn=cmd_ig_ulang)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
