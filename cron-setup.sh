#!/usr/bin/env bash
# Mendaftarkan cron job konten Threads/Instagram di OpenClaw (zona waktu WIB). Semua konten dibuat dan
# diposting otomatis tanpa usulan: job "buat" sebelum jam tayang membuat & menyimpan konten (Mode 6; 60 menit
# sebelumnya untuk format panjang, 30 menit untuk pendek), job posting di jam tayangnya memposting dan
# mengirim tautannya ke Telegram.
#   Threads: NONAKTIF untuk kedua akun (antrian.NONAKTIF; utama dan bisnis dinonaktifkan permanen
#            oleh Threads) -> cron-tabel kosong -> 0 job "Threads buat/posting" dari jadwal Threads
#   Instagram @lantip.ai.id (antrian.JADWAL_IG), hanya ke Instagram, tidak ke Threads:
#     ig10 10.00 <- jam08 Deep Dive (panjang, carousel; dibuat 09.00)
#     ig19 19.00 <- jam16 Kisah Nyata (panjang, carousel; dibuat 18.00)
#     -> 2 job buat (Mode 6) + 2 job instagram (Mode 7)
#     hanya bila IG_ACCESS_TOKEN[_AKUN] dan IG_USER_ID[_AKUN] ada di ~/.openclaw/.env
#     (rubrik lain - Kisah Fiktif, Fun Fact, Kutipan Tokoh, Tips & Trik, Berita - tidak dipublikasikan)
#   laporan mingguan Minggu 21.00                                                 -> 1
#   sapa pagi 07.00 setiap hari: `jalankan sapa` mengirim "[LANTIP] Selamat pagi, ada yang bisa dibantu"
#     ke setiap nomor di channels.whatsapp.allowFrom (dibaca tiap pagi; sekali per nomor per hari) -> 1
# Total 6 job (2 per slot Threads aktif + 1 buat per slot khusus Instagram + 1 per slot Instagram + 1 + 1).
# Slot, jam, dan format dibaca dari antrian.py (`antrian.py cron-tabel` dan `antrian.py cron-ig`), satu sumber
# dengan antrian.JADWAL / JADWAL_IG / RUBRIK / jam_buat. Slot Instagram dari akun yang masih aktif di Threads
# tetap cross-post (tanpa job buat sendiri; jam buat "-" di cron-ig).
#
#   bash cron-setup.sh          daftarkan (jangan diulang: job akan dobel)
#   bash cron-setup.sh reset    hapus SEMUA job yang namanya diawali "Threads ", lalu daftarkan ulang
#                               (job bawaan OpenClaw seperti Heartbeat tidak disentuh)
set -euo pipefail
BAGIAN="${1:-}"
if [[ -n "$BAGIAN" && "$BAGIAN" != reset ]]; then
  echo "Pemakaian: bash cron-setup.sh [reset]" >&2
  exit 1
fi

# Semua hasil job (tautan posting, error, laporan mingguan) hanya ke Telegram: THREADS_TELEGRAM (chat id
# pemilik dengan bot OpenClaw) di ~/.openclaw/.env, tidak ditulis di repo. WhatsApp tetap untuk perintah pemilik.
ENV_FILE="$HOME/.openclaw/.env"
TELEGRAM="$( (grep -E '^THREADS_TELEGRAM=' "$ENV_FILE" 2>/dev/null || true) | tail -1 | cut -d= -f2- | tr -d '"'"'"' ')"
if ! [[ "$TELEGRAM" =~ ^-?[0-9]{5,20}$ ]]; then
  echo "THREADS_TELEGRAM belum diisi dengan benar di $ENV_FILE (chat id Telegram, mis. THREADS_TELEGRAM=123456789)" >&2
  exit 1
fi
TZ_ID="Asia/Jakarta"
SKRIP="~/.openclaw/workspace/skills/konten-threads/scripts/jalankan"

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
N_JOB=$((N_SLOT * 2 + N_IG_BUAT + N_IG + 2))

# ID semua job yang namanya diawali "Threads ". Format JSON `cron list` tidak didokumentasikan, jadi
# diterima larik langsung atau objek berisi larik (jobs/items/data/automations); teks lain sebelum
# JSON (spanduk CLI) dilewati. Format tak dikenal -> berhenti, agar tidak ada job dobel.
id_job_threads() {
  openclaw cron list --all --json | python3 -c '
import json, sys
teks = sys.stdin.read()
awal = min([i for i in (teks.find("["), teks.find("{")) if i >= 0], default=-1)
if awal < 0:
    sys.exit("cron list --json tidak berisi JSON")
d, _ = json.JSONDecoder().raw_decode(teks[awal:])
if isinstance(d, dict):
    d = next((d[k] for k in ("jobs", "items", "data", "automations") if isinstance(d.get(k), list)), None)
if not isinstance(d, list):
    sys.exit("format JSON cron list tidak dikenal")
for j in d:
    nama = str(j.get("name") or j.get("displayName") or "")
    jid = j.get("id") or j.get("jobId")
    if jid and nama.startswith("Threads "):
        print(jid)
'
}

if [[ "$BAGIAN" == reset ]]; then
  IDS="$(id_job_threads)"
  N=0
  for ID in $IDS; do
    openclaw cron remove "$ID"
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

openclaw config set cron.enabled true

# Per slot Threads aktif: "buat" (Mode 6, rubrik dibaca agen lewat `antrian rubrik`) lalu "posting" (Mode 3).
# Hari "*" = setiap hari; angka = slot mingguan (0 = Minggu … 6 = Sabtu).
while read -r AKUN SLOT MENIT JAM_BUAT MENIT_POST JAM HARI FORMAT; do
  [[ -z "${AKUN:-}" ]] && continue
  openclaw cron add --name "Threads buat $SLOT" --cron "$MENIT $JAM_BUAT * * $HARI" --tz "$TZ_ID" \
    --session isolated \
    --message "Jalankan skill konten-threads Mode 6: akun=$AKUN, slot=$SLOT ($FORMAT, posting $(printf %02d.%02d "$JAM" "$MENIT_POST") WIB). Baca rubriknya dulu: $SKRIP antrian rubrik --slot $SLOT . Tanpa usulan ke WhatsApp." \
    --announce --channel telegram --to "$TELEGRAM"
  openclaw cron add --name "Threads posting $SLOT" --cron "$MENIT_POST $JAM * * $HARI" --tz "$TZ_ID" \
    --session isolated --light-context \
    --message "Jalankan skill konten-threads Mode 3: $SKRIP post_threads --slot $SLOT . Laporkan hasilnya singkat (tautan postingan, atau alasan tidak diposting)." \
    --announce --channel telegram --to "$TELEGRAM"
done <<< "$TABEL"

# Per slot Instagram: "buat" untuk slot khusus Instagram (akun NONAKTIF di Threads; konten disimpan dengan
# nama slot sumbernya), lalu "instagram" (Mode 7) di jam tayang Instagram. Cross-post (jam buat "-")
# hanya mendapat job instagram: kontennya dari utas slot sumber yang sudah terposting di Threads.
while read -r AKUN SLOT DARI MENIT JAM MENIT_BUAT JAM_BUAT FORMAT; do
  [[ -z "${AKUN:-}" ]] && continue
  if [[ "$JAM_BUAT" != "-" ]]; then
    openclaw cron add --name "Threads buat $DARI" --cron "$MENIT_BUAT $JAM_BUAT * * *" --tz "$TZ_ID" \
      --session isolated \
      --message "Jalankan skill konten-threads Mode 6: akun=$AKUN, slot=$DARI ($FORMAT, tayang Instagram $(printf %02d.%02d "$JAM" "$MENIT") WIB, $SLOT; tidak ke Threads). Baca rubriknya dulu: $SKRIP antrian rubrik --slot $DARI . Tanpa usulan ke WhatsApp." \
      --announce --channel telegram --to "$TELEGRAM"
  fi
  openclaw cron add --name "Threads instagram $SLOT" --cron "$MENIT $JAM * * *" --tz "$TZ_ID" \
    --session isolated --light-context \
    --message "Jalankan skill konten-threads Mode 7: $SKRIP post_instagram --dari $DARI . Laporkan hasilnya singkat (tautan Instagram, atau alasan tidak diposting)." \
    --announce --channel telegram --to "$TELEGRAM"
done <<< "$TABEL_IG"

# ---- Laporan mingguan (Minggu 21.00 WIB, setelah posting terakhir) ----
openclaw cron add --name "Threads laporan mingguan" --cron "0 21 * * 0" --tz "$TZ_ID" \
  --session isolated \
  --message "Jalankan skill konten-threads Mode 5: laporan mingguan semua akun (Threads aktif dan Instagram), satu pesan Telegram per akun ke $TELEGRAM, lalu simpan sarannya bila ada bagian Threads." \
  --announce --channel telegram --to "$TELEGRAM"

# ---- Sapa pagi (07.00 WIB): skrip yang mengirim, agen hanya menjalankannya sekali ----
openclaw cron add --name "Threads sapa pagi" --cron "0 7 * * *" --tz "$TZ_ID" \
  --session isolated --light-context \
  --message "Jalankan perintah ini sekali: $SKRIP sapa . Jangan mengirim pesan WhatsApp sendiri dan jangan menjalankan mode konten apa pun. Balas hanya dengan baris ringkasan dari skrip." \
  --announce --channel telegram --to "$TELEGRAM"

openclaw cron list
UJI="$( (awk 'NF { print $2; exit }' <<< "$TABEL"; awk 'NF && $7 != "-" { print $3; exit }' <<< "$TABEL_IG") | head -1)"
echo "Selesai: $N_JOB job Threads. Uji: openclaw cron run <id \"Threads buat ${UJI:-jam08}\">, lalu jalankan antrian status."
