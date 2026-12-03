#!/usr/bin/env bash
# Mendaftarkan cron job konten Threads di OpenClaw (zona waktu WIB). Kedua akun posting otomatis
# tanpa usulan: job "buat" sebelum jam posting membuat & menyimpan konten (Mode 6; 60 menit sebelumnya
# untuk utas panjang, 30 menit untuk pendek), job "posting" di jam slotnya memposting dan mengirim
# tautannya ke Telegram (Mode 3).
#   akun bisnis (@lantip.ai.id): jam08 … jam20 (tiap 2 jam, satu rubrik per slot) -> 7 buat + 7 posting
#   akun utama (@nasir19noor):   NONAKTIF (antrian.NONAKTIF, akun dinonaktifkan permanen) -> 0
#   cross-post Instagram (antrian.JADWAL_IG: ig12 <- jam08, ig19 <- jam16)       -> 2
#     hanya bila IG_ACCESS_TOKEN[_AKUN] dan IG_USER_ID[_AKUN] ada di ~/.openclaw/.env
#   laporan mingguan Minggu 21.00                                                 -> 1
# Total 17 job (2 per slot Threads + 1 per cross-post Instagram + 1). Akun di antrian.NONAKTIF dilewati
# cron-tabel dan cron-ig. Slot, jam, dan format dibaca dari antrian.py (`antrian.py cron-tabel`), satu sumber
# dengan antrian.JADWAL / RUBRIK / jam_buat.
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
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TABEL="$(python3 "$DIR/skills/konten-threads/scripts/antrian.py" cron-tabel)"
N_SLOT="$(wc -l <<< "$TABEL")"
if [[ -z "$TABEL" ]] || awk 'NF != 8 { bad = 1 } END { exit !bad }' <<< "$TABEL"; then
  echo "cron-tabel tidak berisi baris 8 kolom yang sah:" >&2
  echo "$TABEL" >&2
  exit 1
fi
# Cross-post Instagram: hanya akun yang IG_*-nya sudah diisi (tanpa token, job hanya akan gagal tiap hari).
ada_env() { grep -qE "^$1=.+" "$ENV_FILE" 2>/dev/null; }
TABEL_IG=""
while read -r AKUN SLOT DARI MENIT JAM; do
  [[ -z "${AKUN:-}" ]] && continue
  AKHIRAN=""; [[ "$AKUN" != utama ]] && AKHIRAN="_${AKUN^^}"
  if ada_env "IG_ACCESS_TOKEN$AKHIRAN" && ada_env "IG_USER_ID$AKHIRAN"; then
    TABEL_IG+="$AKUN $SLOT $DARI $MENIT $JAM"$'\n'
  else
    echo "Instagram $SLOT ($AKUN) dilewati: IG_ACCESS_TOKEN$AKHIRAN / IG_USER_ID$AKHIRAN belum diisi di $ENV_FILE"
  fi
done <<< "$(python3 "$DIR/skills/konten-threads/scripts/antrian.py" cron-ig)"
N_IG="$(grep -c . <<< "$TABEL_IG" || true)"
N_JOB=$((N_SLOT * 2 + N_IG + 1))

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

# Per slot: "buat" (Mode 6, rubrik dibaca agen lewat `antrian rubrik`) lalu "posting" (Mode 3).
# Hari "*" = setiap hari; angka = slot mingguan (0 = Minggu … 6 = Sabtu).
while read -r AKUN SLOT MENIT JAM_BUAT MENIT_POST JAM HARI FORMAT; do
  openclaw cron add --name "Threads buat $SLOT" --cron "$MENIT $JAM_BUAT * * $HARI" --tz "$TZ_ID" \
    --session isolated \
    --message "Jalankan skill konten-threads Mode 6: akun=$AKUN, slot=$SLOT ($FORMAT, posting $(printf %02d.%02d "$JAM" "$MENIT_POST") WIB). Baca rubriknya dulu: $SKRIP antrian rubrik --slot $SLOT . Tanpa usulan ke WhatsApp." \
    --announce --channel telegram --to "$TELEGRAM"
  openclaw cron add --name "Threads posting $SLOT" --cron "$MENIT_POST $JAM * * $HARI" --tz "$TZ_ID" \
    --session isolated --light-context \
    --message "Jalankan skill konten-threads Mode 3: $SKRIP post_threads --slot $SLOT . Laporkan hasilnya singkat (tautan postingan, atau alasan tidak diposting)." \
    --announce --channel telegram --to "$TELEGRAM"
done <<< "$TABEL"

# Per cross-post Instagram: carousel dari utas slot sumber yang sudah terposting (Mode 7).
while read -r AKUN SLOT DARI MENIT JAM; do
  [[ -z "${AKUN:-}" ]] && continue
  openclaw cron add --name "Threads instagram $SLOT" --cron "$MENIT $JAM * * *" --tz "$TZ_ID" \
    --session isolated --light-context \
    --message "Jalankan skill konten-threads Mode 7: $SKRIP post_instagram --dari $DARI . Laporkan hasilnya singkat (tautan Instagram, atau alasan tidak diposting)." \
    --announce --channel telegram --to "$TELEGRAM"
done <<< "$TABEL_IG"

# ---- Laporan mingguan (Minggu 21.00 WIB, setelah posting terakhir) ----
openclaw cron add --name "Threads laporan mingguan" --cron "0 21 * * 0" --tz "$TZ_ID" \
  --session isolated \
  --message "Jalankan skill konten-threads Mode 5: laporan mingguan semua akun, satu pesan Telegram per akun ke $TELEGRAM, lalu simpan sarannya." \
  --announce --channel telegram --to "$TELEGRAM"

openclaw cron list
echo "Selesai: $N_JOB job Threads. Uji: openclaw cron run <id \"Threads buat jam10\">, lalu jalankan antrian status."
