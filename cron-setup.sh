#!/usr/bin/env bash
# Mendaftarkan cron job konten Threads/Instagram di Hermes Agent (zona waktu WIB). Semua konten dibuat dan
# diposting otomatis tanpa usulan: job "buat" sebelum jam tayang membuat & menyimpan konten (Mode 6; 60 menit
# sebelumnya untuk format panjang, 30 menit untuk pendek), job posting di jam tayangnya memposting dan
# mengirim tautannya ke Telegram.
#   Threads: NONAKTIF untuk kedua akun (antrian.NONAKTIF; utama dan bisnis dinonaktifkan permanen
#            oleh Threads) -> cron-tabel kosong -> 0 job "Threads buat/posting" dari jadwal Threads
#   Instagram @lantip.ai.id (antrian.JADWAL_IG), hanya ke Instagram, tidak ke Threads:
#     ig10 10.00 <- jam08 Deep Dive (panjang, carousel; dibuat 09.00, otomatis)
#     ig12 12.00 <- ai1 Berita AI (carousel; draf 08.00, tayang hanya bila disetujui di Telegram)
#     ig15 15.00 <- ai2 Berita AI (carousel; draf 08.00, tayang hanya bila disetujui di Telegram)
#     ig17 17.00 <- rp1 Repurpose (carousel; draf atas permintaan pemilik, tayang hanya bila disetujui)
#     ig19 19.00 <- jam16 Kisah Nyata (panjang, carousel; dibuat 18.00, otomatis)
#     -> 2 job buat (Mode 6) + 1 job berita AI (Mode 9, membuat kedua draf) + 5 job instagram (Mode 7)
#     hanya bila IG_ACCESS_TOKEN[_AKUN] dan IG_USER_ID[_AKUN] ada di ~/.hermes/.env
#     (rubrik lain - Kisah Fiktif, Fun Fact, Kutipan Tokoh, Tips & Trik, Berita - tidak dipublikasikan)
#   laporan performa mingguan + rencana konten minggu depan, Minggu 21.00         -> 1
#   sapa pagi 07.00 setiap hari: `jalankan sapa` mengirim "[LANTIP] Selamat pagi, ada yang bisa dibantu"
#     ke setiap nomor di WHATSAPP_ALLOWED_USERS (dibaca tiap pagi; sekali per nomor per hari) -> 1
# Total 10 job (2 per slot Threads aktif + 1 buat per slot khusus Instagram + 1 berita AI + 1 per slot Instagram
# + 1 + 1).
# Slot, jam, dan format dibaca dari antrian.py (`antrian.py cron-tabel` dan `antrian.py cron-ig`), satu sumber
# dengan antrian.JADWAL / JADWAL_IG / RUBRIK / jam_buat. Slot Instagram dari akun yang masih aktif di Threads
# tetap cross-post (tanpa job buat sendiri; jam buat "-" di cron-ig).
#
#   bash cron-setup.sh          daftarkan (jangan diulang: job akan dobel)
#   bash cron-setup.sh reset    hapus SEMUA job yang namanya diawali "Threads ", lalu daftarkan ulang
#                               (job Hermes lain yang namanya tidak diawali "Threads " tidak disentuh)
#
# Job cron Hermes dijalankan oleh gateway (`hermes gateway` harus hidup). Hasil setiap job dikirim ke
# Telegram lewat --deliver telegram:<chat id>.
set -euo pipefail
BAGIAN="${1:-}"
if [[ -n "$BAGIAN" && "$BAGIAN" != reset ]]; then
  echo "Pemakaian: bash cron-setup.sh [reset]" >&2
  exit 1
fi

# Semua hasil job (tautan posting, error, laporan mingguan) hanya ke Telegram: THREADS_TELEGRAM (chat id
# pemilik dengan bot Telegram Hermes) di ~/.hermes/.env, tidak ditulis di repo. WhatsApp tetap untuk perintah pemilik.
ENV_FILE="$HOME/.hermes/.env"
TELEGRAM="$( (grep -E '^THREADS_TELEGRAM=' "$ENV_FILE" 2>/dev/null || true) | tail -1 | cut -d= -f2- | tr -d '"'"'"' ')"
if ! [[ "$TELEGRAM" =~ ^-?[0-9]{5,20}$ ]]; then
  echo "THREADS_TELEGRAM belum diisi dengan benar di $ENV_FILE (chat id Telegram, mis. THREADS_TELEGRAM=123456789)" >&2
  exit 1
fi
TZ_ID="Asia/Jakarta"
SKRIP="~/.hermes/skills/konten-threads/scripts/jalankan"

# Slot, jam, dan format dari antrian.py — dibaca SEBELUM reset menghapus apa pun.
# cron-tabel boleh kosong (semua akun NONAKTIF di Threads); baris yang ada harus 8 kolom.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TABEL="$(python3 "$DIR/skills/konten-threads/scripts/antrian.py" cron-tabel)"
N_SLOT="$(grep -c . <<< "$TABEL" || true)"
if awk 'NF && NF != 8 { bad = 1 } END { exit !bad }' <<< "$TABEL"; then
  echo "cron-tabel berisi baris yang bukan 8 kolom:" >&2
  echo "$TABEL" >&2
  exit 1
fi
# Instagram: akun ig_slot dari menit jam menit_buat jam_buat format (jam buat "- -" = cross-post dari
# slot Threads aktif). Hanya akun yang IG_*-nya sudah diisi (tanpa token, job hanya akan gagal tiap hari).
TABEL_IG_SEMUA="$(python3 "$DIR/skills/konten-threads/scripts/antrian.py" cron-ig)"
if awk 'NF && NF != 8 { bad = 1 } END { exit !bad }' <<< "$TABEL_IG_SEMUA"; then
  echo "cron-ig berisi baris yang bukan 8 kolom:" >&2
  echo "$TABEL_IG_SEMUA" >&2
  exit 1
fi
ada_env() { grep -qE "^$1=.+" "$ENV_FILE" 2>/dev/null; }
TABEL_IG=""
N_IG_BUAT=0
while read -r AKUN SLOT DARI MENIT JAM MENIT_BUAT JAM_BUAT FORMAT; do
  [[ -z "${AKUN:-}" ]] && continue
  AKHIRAN=""; [[ "$AKUN" != utama ]] && AKHIRAN="_${AKUN^^}"
  if ada_env "IG_ACCESS_TOKEN$AKHIRAN" && ada_env "IG_USER_ID$AKHIRAN"; then
    TABEL_IG+="$AKUN $SLOT $DARI $MENIT $JAM $MENIT_BUAT $JAM_BUAT $FORMAT"$'\n'
    if [[ "$JAM_BUAT" != "-" ]]; then N_IG_BUAT=$((N_IG_BUAT + 1)); fi
  else
    echo "Instagram $SLOT <- $DARI ($AKUN) dilewati (job buat dan instagram): IG_ACCESS_TOKEN$AKHIRAN / IG_USER_ID$AKHIRAN belum diisi di $ENV_FILE"
  fi
done <<< "$TABEL_IG_SEMUA"
N_IG="$(grep -c . <<< "$TABEL_IG" || true)"
# Pipeline Berita AI (antrian.TINJAU): satu job pagi membuat semua draf lalu mengirimnya ke Telegram.
# Baris: akun menit jam slot1,slot2 (kosong = tidak ada slot tinjauan). Butuh IG_* akunnya, seperti slot IG lain.
TINJAU_BARIS="$(python3 "$DIR/skills/konten-threads/scripts/antrian.py" cron-tinjau)"
N_TINJAU=0
if [[ -n "$TINJAU_BARIS" ]]; then
  read -r T_AKUN T_MENIT T_JAM T_SLOT <<< "$TINJAU_BARIS"
  if [[ -z "${T_SLOT:-}" ]]; then
    echo "cron-tinjau bukan 4 kolom: $TINJAU_BARIS" >&2
    exit 1
  fi
  AKHIRAN=""; [[ "$T_AKUN" != utama ]] && AKHIRAN="_${T_AKUN^^}"
  if ada_env "IG_ACCESS_TOKEN$AKHIRAN" && ada_env "IG_USER_ID$AKHIRAN"; then
    N_TINJAU=1
  else
    echo "Berita AI ($T_SLOT) dilewati: IG_ACCESS_TOKEN$AKHIRAN / IG_USER_ID$AKHIRAN belum diisi di $ENV_FILE"
  fi
fi
N_JOB=$((N_SLOT * 2 + N_IG_BUAT + N_TINJAU + N_IG + 2))

# ID semua job yang namanya diawali "Threads ". `hermes cron list` tidak punya keluaran JSON, jadi dibaca
# langsung dari ~/.hermes/cron/jobs.json ({"jobs": [...]}; larik langsung juga diterima). File tidak ada =
# belum ada job. Format tak dikenal -> berhenti, agar tidak ada job dobel.
JOBS_FILE="${HERMES_HOME:-$HOME/.hermes}/cron/jobs.json"
id_job_threads() {
  python3 - "$JOBS_FILE" <<'PY'
import json, os, sys
p = sys.argv[1]
if not os.path.exists(p):
    sys.exit(0)
with open(p, encoding="utf-8") as f:
    teks = f.read().strip()
d = json.loads(teks) if teks else []
if isinstance(d, dict):
    d = d.get("jobs")
if not isinstance(d, list) or not all(isinstance(j, dict) for j in d):
    sys.exit(f"format {p} tidak dikenal")
for j in d:
    nama = str(j.get("name") or "")
    jid = j.get("id")
    if jid and nama.startswith("Threads "):
        print(jid)
PY
}

if [[ "$BAGIAN" == reset ]]; then
  IDS="$(id_job_threads)"
  N=0
  for ID in $IDS; do
    hermes cron remove "$ID"
    N=$((N + 1))
  done
  echo "Dihapus: $N job Threads."
  SISA="$(id_job_threads)"
  if [[ -n "$SISA" ]]; then
    echo "Masih ada job Threads yang belum terhapus:" >&2
    echo "$SISA" >&2
    exit 1
  fi
fi

# Per slot Threads aktif: "buat" (Mode 6, rubrik dibaca agen lewat `antrian rubrik`) lalu "posting" (Mode 3).
# Hari "*" = setiap hari; angka = slot mingguan (0 = Minggu … 6 = Sabtu).
while read -r AKUN SLOT MENIT JAM_BUAT MENIT_POST JAM HARI FORMAT; do
  [[ -z "${AKUN:-}" ]] && continue
  hermes cron create "$MENIT $JAM_BUAT * * $HARI" \
    "Jalankan skill konten-threads Mode 6: akun=$AKUN, slot=$SLOT ($FORMAT, posting $(printf %02d.%02d "$JAM" "$MENIT_POST") WIB). Baca rubriknya dulu: $SKRIP antrian rubrik --slot $SLOT . Tanpa usulan ke WhatsApp." \
    --name "Threads buat $SLOT" --timezone "$TZ_ID" --skill konten-threads \
    --deliver "telegram:$TELEGRAM"
  hermes cron create "$MENIT_POST $JAM * * $HARI" \
    "Jalankan skill konten-threads Mode 3: $SKRIP post_threads --slot $SLOT . Laporkan hasilnya singkat (tautan postingan, atau alasan tidak diposting)." \
    --name "Threads posting $SLOT" --timezone "$TZ_ID" --skill konten-threads \
    --deliver "telegram:$TELEGRAM"
done <<< "$TABEL"

# Per slot Instagram: "buat" untuk slot khusus Instagram (akun NONAKTIF di Threads; konten disimpan dengan
# nama slot sumbernya), lalu "instagram" (Mode 7) di jam tayang Instagram. Cross-post (jam buat "-")
# hanya mendapat job instagram: kontennya dari utas slot sumber yang sudah terposting di Threads.
while read -r AKUN SLOT DARI MENIT JAM MENIT_BUAT JAM_BUAT FORMAT; do
  [[ -z "${AKUN:-}" ]] && continue
  if [[ "$JAM_BUAT" != "-" ]]; then
    hermes cron create "$MENIT_BUAT $JAM_BUAT * * *" \
      "Jalankan skill konten-threads Mode 6: akun=$AKUN, slot=$DARI ($FORMAT, tayang Instagram $(printf %02d.%02d "$JAM" "$MENIT") WIB, $SLOT; tidak ke Threads). Baca rubriknya dulu: $SKRIP antrian rubrik --slot $DARI . Tanpa usulan ke WhatsApp." \
      --name "Threads buat $DARI" --timezone "$TZ_ID" --skill konten-threads \
      --deliver "telegram:$TELEGRAM"
  fi
  hermes cron create "$MENIT $JAM * * *" \
    "Jalankan skill konten-threads Mode 7: $SKRIP post_instagram --dari $DARI . Laporkan hasilnya singkat (tautan Instagram, atau alasan tidak diposting)." \
    --name "Threads instagram $SLOT" --timezone "$TZ_ID" --skill konten-threads \
    --deliver "telegram:$TELEGRAM"
done <<< "$TABEL_IG"

# ---- Berita AI (Mode 9): draf untuk semua slot tinjauan, dikirim ke Telegram dengan tombol Setuju/Revisi/Buang.
# Job instagram slot-slot itu (di atas) hanya memposting draf yang sudah disetujui.
if [[ "$N_TINJAU" == 1 ]]; then
  hermes cron create "$T_MENIT $T_JAM * * *" \
    "Jalankan skill konten-threads Mode 9 (Berita AI): akun=$T_AKUN, slot=$T_SLOT. Riset berita AI terbaru, buat satu draf carousel per slot (berita berbeda), simpan, lalu kirim pratinjaunya ke Telegram: $SKRIP telegram draf . Jangan menyetujui draf sendiri dan jangan memposting." \
    --name "Threads berita AI" --timezone "$TZ_ID" --skill konten-threads \
    --deliver "telegram:$TELEGRAM"
fi

# ---- Laporan mingguan (Minggu 21.00 WIB, setelah posting terakhir) ----
hermes cron create "0 21 * * 0" \
  "Jalankan skill konten-threads Mode 5: laporan performa mingguan semua akun (Threads aktif dan Instagram). Untuk tiap blok Instagram susun dan simpan rencana konten minggu depan (laporan rencana-simpan), lalu kirim satu pesan Telegram per akun ke $TELEGRAM berisi laporan + rencana; simpan saran bila ada bagian Threads." \
  --name "Threads laporan mingguan" --timezone "$TZ_ID" --skill konten-threads \
  --deliver "telegram:$TELEGRAM"

# ---- Sapa pagi (07.00 WIB): skrip yang mengirim, agen hanya menjalankannya sekali ----
hermes cron create "0 7 * * *" \
  "Jalankan perintah ini sekali: $SKRIP sapa . Jangan mengirim pesan WhatsApp sendiri dan jangan menjalankan mode konten apa pun. Balas hanya dengan baris ringkasan dari skrip." \
  --name "Threads sapa pagi" --timezone "$TZ_ID" \
  --deliver "telegram:$TELEGRAM"

hermes cron list
UJI="$( (awk 'NF { print $2; exit }' <<< "$TABEL"; awk 'NF && $7 != "-" { print $3; exit }' <<< "$TABEL_IG") | head -1)"
echo "Selesai: $N_JOB job Threads. Uji: hermes cron run \"Threads buat ${UJI:-jam08}\", lalu jalankan antrian status."
