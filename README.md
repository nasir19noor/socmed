# Konten Threads Otomatis — Hermes Agent + Claude

> ⚠️ **Pindah dari OpenClaw ke Hermes Agent — lakukan sekali, berurutan:**
> 1. **Matikan OpenClaw dulu** agar tidak ada posting/sapa ganda: hapus job lama
>    (`openclaw cron list`, lalu `openclaw cron remove <id>` untuk setiap job "Threads …"), lalu
>    hentikan gateway OpenClaw (`openclaw gateway stop`). Satu nomor WhatsApp hanya bisa ditautkan ke satu gateway.
> 2. Pasang Hermes Agent, tautkan WhatsApp (`hermes whatsapp`) dan Telegram (lihat *Telegram*), pilih model Claude.
> 3. Pindahkan variabel dari `~/.openclaw/.env` ke `~/.hermes/.env` (lihat `env.example`), dan isi
>    `WHATSAPP_ALLOWED_USERS` dengan nomor yang dulu ada di `channels.whatsapp.allowFrom` (tanpa `+`, dipisah koma).
> 4. Pindahkan data: `~/.openclaw/workspace/konten-threads/` → `~/.hermes/konten-threads/` (antrian, laporan, log
>    sapa) dan `~/.openclaw/workspace/skills/konten-threads/referensi/contoh-postingan.md` →
>    `~/.hermes/skills/konten-threads/referensi/contoh-postingan.md` (contoh gaya pemilik, hanya ada di server).
> 5. Daftarkan self-hosted runner dengan label **`contabo-2-hermes`** (lihat *Deploy otomatis*), lalu jalankan
>    **Actions → Deploy konten-threads → Run workflow** dengan **reset_cron** dicentang.
> 6. Cek: `hermes skills list | grep konten-threads`, `hermes cron list` (10 job "Threads …"),
>    `jalankan sapa --dry-run`, `jalankan post_instagram --dari jam08 --dry-run`.

> ⚠️ **Setelah merge "Repurpose" ke `main`:** pasang `yt-dlp` di venv (untuk video YouTube, lihat langkah 2), lalu
> Run workflow dengan **reset_cron** sekali (job baru "Threads instagram ig17"). Setelah reset ada **10 job**. Lihat
> *Repurpose*.
>
> ⚠️ **Setelah merge "Laporan performa + rencana konten" ke `main`:** Run workflow dengan **reset_cron** sekali agar
> job laporan mingguan memakai prompt baru (menyusun dan menyimpan rencana minggu depan).
>
> ⚠️ **Setelah merge "Berita AI dengan tinjauan Telegram" ke `main`:** isi `TELEGRAM_BOT_TOKEN` di `~/.hermes/.env`
> (token bot Telegram yang sama dengan yang dipakai Hermes), lalu Run workflow dengan **reset_cron**. Setelah reset ada
> **9 job**. Lihat *Berita AI — draf harian dengan tinjauan di Telegram*.
>
> ⚠️ **Setelah merge perubahan "Instagram saja" ke `main`, lakukan sekali:** GitHub → **Actions → Deploy
> konten-threads → Run workflow**, centang **reset_cron**, lalu Run. Push biasa tidak menyentuh cron, jadi tanpa
> langkah ini server masih menjalankan 17 job lama (termasuk "Threads posting" untuk @lantip.ai.id yang sudah
> dinonaktifkan Threads). Setelah reset ada **6 job** (2 buat + 2 instagram + 1 laporan mingguan + 1 sapa pagi).
> Cek di server: `jalankan antrian jadwal`, `jalankan post_instagram --dari jam08 --dry-run`, `jalankan sapa --dry-run`,
> dan `hermes cron list`.
>
> ⚠️ **Setelah merge "Sapa pagi WhatsApp" ke `main`, lakukan sekali hal yang sama** (Run workflow dengan
> **reset_cron**). Tanpa reset, job "Threads sapa pagi" belum terdaftar dan sapa pagi tidak pernah terkirim. Lihat
> *Sapa pagi WhatsApp*.

Alur:

```
Threads NONAKTIF untuk kedua akun (antrian.NONAKTIF; @nasir19noor dan @lantip.ai.id dinonaktifkan
permanen oleh Threads). Konten tetap dibuat OTOMATIS, tanpa usulan, tetapi hanya untuk Instagram @lantip.ai.id:
  10.00 Deep Dive (carousel) · 19.00 Kisah Nyata (carousel)
  (Kisah Fiktif, Fun Fact, Kutipan Tokoh, Tips & Trik, dan Berita tidak dipublikasikan di mana pun)

07.00 WIB setiap hari     cron "sapa pagi" → "[LANTIP] Selamat pagi, ada yang bisa dibantu" ke setiap nomor allowlist WA
60 mnt sebelum jam IG     cron "buat"      → baca rubrik → riset → 1 konten + visual → langsung disetujui (tanpa WA)
jam Instagram             cron "instagram" → diposting ke Instagram @lantip.ai.id → tautan ke Telegram
Sebelum tayang Anda bisa "skip 08" / "revisi 08 1: ..." / "ganti topik 16" (dari nomor pemilik)
08.00 WIB setiap hari     cron "berita AI" → 2 draf Berita AI → Telegram dengan tombol Setuju/Revisi/Buang
kapan saja                "repurpose <url>" → utas + carousel (tombol, tayang 17.00) + skrip Reels + newsletter → Telegram
Minggu 21.00 WIB          cron "laporan"   → laporan performa Instagram (pola 8 minggu) + rencana konten minggu depan → Telegram
Trigger manual "threads" saat ini tidak bisa memposting ke Threads (tidak ada akun Threads aktif); bot
menawarkan Instagram untuk konten hari ini. Chat bebas ("analisa tren buku minggu ini") tetap bisa.
```

**Bot** = nomor WhatsApp yang ditautkan ke Hermes. **Pemilik** = satu-satunya nomor yang boleh menyetujui dan memicu konten.
**Laporan hanya di Telegram:** tautan setiap posting (Threads & Instagram), error, dan laporan mingguan dikirim ke chat
Telegram pemilik dengan bot Telegram Hermes (`THREADS_TELEGRAM`). WhatsApp tetap dipakai untuk memberi perintah ke Hermes
(`threads`, `skip`, `revisi`, `OK`, chat bebas) dan menerima balasan singkatnya. Lihat *Telegram* di bawah.
Nomor pemilik tidak ditulis di repo: isi `THREADS_PEMILIK` di `~/.hermes/.env`, lalu `pasang.sh` memasukkannya ke skill.

## Isi paket

```
skills/konten-threads/
  SKILL.md                  instruksi agen (riset, gaya, alur persetujuan)
  referensi/sumber-tren.md  daftar sumber riset
  referensi/gaya-bahasa.md  suara akun & pola hook/utas
  referensi/contoh-postingan.md  postingan asli Anda sebagai acuan gaya
  scripts/contoh.py         tambah/daftar/hapus contoh gaya
  templates/visual.html     template visual 1080×1350, 7 tata letak
  scripts/render_visual.py  template standar → PNG
  scripts/render_html.py    desain bebas buatan Claude (HTML/SVG) → PNG
  scripts/foto.py           cari & unduh foto asli berlisensi bebas (Wikimedia Commons, Openverse)
  referensi/desain-bebas.md aturan & arah desain bebas
  scripts/ragam.py          ingatan gaya visual agar gambar tidak seragam
  scripts/antrian.py        antrian konten per slot, jadwal & tema tiap akun
  scripts/post_threads.py   posting ke Threads API (utas berantai + gambar)
  scripts/laporan.py        laporan mingguan (Threads Insights + Instagram) → SQLite + JSON/MD + pesan Telegram
  scripts/laporan_ig.py     laporan performa Instagram: pola 8 minggu + rencana konten minggu depan
  scripts/post_instagram.py posting ke Instagram: 1 gambar (rubrik pendek) atau carousel (panjang) (lihat "Instagram")
  templates/carousel.html   slide Instagram 1080×1350
  scripts/sapa.py           sapa pagi WhatsApp ke setiap nomor di allowlist (lihat "Sapa pagi WhatsApp")
  scripts/telegram.py       pratinjau draf (Berita AI, Repurpose) ke Telegram + tombol Setuju/Revisi/Buang
  scripts/repurpose.py      artikel/video YouTube → utas, carousel, skrip Reels, newsletter (lihat "Repurpose")
pasang.sh                   memasang skill + mengisi nomor pemilik dari ~/.hermes/.env
cron-setup.sh               mendaftarkan 9 cron job (2 buat + 1 berita AI + 4 instagram @lantip.ai.id, 1 laporan, 1 sapa pagi); `reset` = hapus job Threads lalu daftarkan ulang
.github/workflows/deploy.yml  deploy otomatis ke server Hermes (self-hosted runner)
.github/workflows/hapus-gambar.yml  hapus semua gambar di server setiap hari 23.00 WIB
AGENTS-tambahan.md          aturan pemicu kata "threads" (pasang.sh menambahkannya ke ~/.hermes/SOUL.md)
env.example                 variabel yang perlu diisi
```

## Langkah pemasangan

### 1. Isi nomor pemilik, lalu pasang skill
Tambahkan ke `~/.hermes/.env` (lihat `env.example`):
```bash
THREADS_PEMILIK=+62812xxxxxxx
```
Lalu dari folder repo ini:
```bash
bash pasang.sh
hermes skills list | grep konten-threads
```
`pasang.sh` menyalin skill ke `~/.hermes/skills/konten-threads`, mengisi nomor pemilik ke
`SKILL.md`, dan menambahkan aturan pemicu "threads" ke `~/.hermes/SOUL.md` (sekali saja; bagian itu ditandai
dan diperbarui setiap kali `pasang.sh` dijalankan, sisa `SOUL.md` tidak disentuh). Contoh gaya yang sudah
tersimpan di server (`contoh-postingan.md`) **tidak ditimpa**. Jalankan ulang setiap kali repo diperbarui.

### 2. Pasang perender gambar di virtual environment
Semua skrip dijalankan lewat `scripts/jalankan`, yang otomatis memakai Python dari venv
`~/projects/threads/venv` milik user yang menjalankan Hermes (yaitu `~/projects/threads/venv/bin/python`).
Jika venv Anda pindah, set `KONTEN_VENV=/lokasi/baru` di `~/.hermes/.env`.

```bash
source ~/projects/threads/venv/bin/activate
pip install playwright yt-dlp   # yt-dlp: subtitle video YouTube untuk repurpose
python -m playwright install chromium
sudo $(which python) -m playwright install-deps chromium  # sekali saja, pustaka sistem untuk Chromium di Linux
deactivate
```
(Jika sudah ada Google Chrome/Chromium di server, skrip otomatis memakainya sebagai cadangan.)
Skrip lain hanya memakai pustaka bawaan Python, jadi tidak perlu paket tambahan.

Uji:
```bash
~/.hermes/skills/konten-threads/scripts/jalankan render_visual \
  --kategori lokal --judul "Mendoan *naik kelas*" --isi "Uji visual" --out ~/uji.png
```

### 3. Siapkan akses Threads API
1. Buka developers.facebook.com → **Create App** → pilih use case **Access the Threads API**.
2. Tambahkan izin `threads_basic`, `threads_content_publish`, dan `threads_manage_insights` (untuk laporan mingguan).
3. Di **App roles → Roles**, tambahkan akun Threads Anda sebagai *Threads Tester*, lalu terima undangannya di aplikasi Threads (Settings → Account → Website permissions).
4. Pakai **User Token Generator** di dashboard aplikasi untuk membuat token, lalu tukar ke **long-lived token** (berlaku 60 hari dan bisa diperpanjang).
5. Isi `~/.hermes/.env` sesuai `env.example`, lalu cek:
   ```bash
   ~/.hermes/skills/konten-threads/scripts/jalankan post_threads --cek
   ```
   Perintah ini juga menampilkan `THREADS_USER_ID` yang benar.
6. Daftar gratis di api.imgbb.com untuk `IMGBB_API_KEY` (tempat gambar di-hosting agar bisa diambil Threads).

### 4. Pastikan agen boleh menjalankan perintah
Skill ini menjalankan `scripts/jalankan` (Python dari venv) dan `hermes send`. Pastikan toolset **terminal** aktif
untuk agen (lihat `hermes tools`) dan perintah itu tidak menunggu persetujuan manual, karena job cron berjalan tanpa
orang yang bisa menyetujui. Model utama sebaiknya Claude: pilih lewat `hermes model` (gunakan model Claude terbaru
yang tersedia di akun Anda).

### 4b. Telegram — penerima semua laporan

1. Buat bot lewat **@BotFather** di Telegram (`/newbot`), simpan token bot-nya.
2. Hubungkan ke Hermes: isi `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_ALLOWED_USERS` (user id Telegram Anda) di
   `~/.hermes/.env` (lihat dokumentasi Hermes "Messaging → Telegram"), lalu `hermes gateway restart`.
3. Kirim pesan apa saja ke bot dari akun Telegram Anda; bila Hermes meminta *pairing*, setujui.
4. Cari **chat id** Anda: buka `https://api.telegram.org/bot<TOKEN>/getUpdates` setelah mengirim pesan ke bot
   (angka di `"chat":{"id":…}`), atau lihat log gateway Hermes (`~/.hermes/logs/`).
5. Isi `~/.hermes/.env`: `THREADS_TELEGRAM=<chat id>`, lalu uji:
   `hermes send --to telegram:<chat id> "tes laporan"`.
6. `pasang.sh` dan `cron-setup.sh` menolak berjalan bila `THREADS_TELEGRAM` belum diisi. Setelah diisi, deploy lalu
   reset cron agar semua job melapor ke Telegram.

### 5. WhatsApp — sudah sesuai
Tautkan nomor bot dengan `hermes whatsapp` (QR). Pastikan `WHATSAPP_ALLOWED_USERS` di `~/.hermes/.env` memuat nomor
pemilik (`THREADS_PEMILIK`, ditulis tanpa `+`, mis. `62812xxxxxxx`; beberapa nomor dipisah koma). Skill hanya menerima
perintah konten dari nomor pemilik; nomor lain di allowlist tetap bisa chat biasa.
Setiap nomor di `WHATSAPP_ALLOWED_USERS` (termasuk pemilik) juga menerima sapa pagi pukul 07.00 (lihat *Sapa pagi WhatsApp*).

### 5b. Trigger manual "threads"
Sudah dipasang oleh `pasang.sh` (langkah 1): isi `AGENTS-tambahan.md`, dengan nomor pemilik terisi, ditambahkan ke
akhir `~/.hermes/SOUL.md` sehingga agen selalu memakai skill ini setiap kali menerima kata "threads".

### 6. Daftarkan cron
```bash
bash cron-setup.sh
hermes gateway restart
```
Job cron Hermes dijalankan oleh gateway, jadi gateway harus selalu hidup (`hermes gateway install` memasangnya
sebagai layanan). Setiap job memuat skill `konten-threads` dan mengirim balasan akhirnya ke Telegram
(`--deliver telegram:<THREADS_TELEGRAM>`).

### 7. Uji coba
```bash
hermes cron list
hermes cron run "Threads buat jam08"     # konten jam08 dibuat & disetujui, tanpa pesan WA (pada tick berikutnya)
~/.hermes/skills/konten-threads/scripts/jalankan antrian status
```
Uji posting Instagram tanpa benar-benar memposting (perlu konten `jam08` yang sudah disetujui):
```bash
~/.hermes/skills/konten-threads/scripts/jalankan post_instagram --dari jam08 --dry-run
```
(`post_threads --slot jam08` kini selalu keluar dengan kode 2, "nonaktif di Threads".)

Cek penerima sapa pagi tanpa mengirim apa pun:
```bash
~/.hermes/skills/konten-threads/scripts/jalankan sapa --dry-run
```

## Perintah via WhatsApp (dari nomor pemilik)

### Trigger manual
> **Saat ini tidak ada akun Threads aktif**, jadi slot manual tidak bisa disimpan (`antrian simpan` menolak dengan
> "Tidak ada akun Threads aktif"). Bot membalas begitu dan menawarkan posting ke Instagram untuk konten hari ini
> (`jalankan post_instagram --dari <slot>`). Alur di bawah berlaku lagi bila salah satu akun diaktifkan kembali.

Kirim **`threads`** ke nomor bot. Bot akan bertanya dalam satu pesan:
1. Topik: tren hari ini, teknologi, bisnis, parenting, kuliner, lokal Purwokerto, atau tema sendiri
2. Format: pendek atau panjang (utas)
3. Gambar: kartu judul, daftar poin, kutipan besar, foto sendiri, tanpa gambar, atau **desain bebas** (Claude mendesain HTML/SVG khusus)
4. Waktu posting: langsung setelah OK, atau jam tertentu

**Foto asli:** bila topiknya subjek nyata (kuliner tertentu, tokoh publik, tempat), Claude berusaha memakai foto
aslinya, dicari lewat `jalankan foto cari "<subjek>"` lalu `jalankan foto ambil <id>`. Sumbernya hanya Wikimedia
Commons dan Openverse dengan lisensi bebas (CC0, domain publik, CC BY, CC BY-SA), dan lisensinya diperiksa skrip.
Foto dipakai dalam desain bebas dengan baris kredit kecil di gambar (mis. *Foto: Hersy ardianty a / Wikimedia
Commons, CC BY-SA 4.0*). Desain tanpa kredit ditolak `render_html`. Tokoh: hanya tokoh publik dalam konteks netral,
tanpa anak-anak. Foto dari situs berita, Instagram, atau Google Images tidak dipakai karena berhak cipta. Jika tidak
ada foto yang cocok, visual dibuat tanpa foto seperti biasa.

Cukup jawab singkat, misalnya `1c 2a 3c 4a`. Bisa juga langsung lengkap dalam satu pesan, misalnya
`threads parenting panjang daftar poin jam 15.30`. Kirim `threads cepat` untuk memakai pilihan default.
Bot lalu mengirim 2 opsi. Balas `OK 1` untuk menyetujui, dan konten akan diposting langsung atau sesuai jam yang dipilih.

### Perintah lain

| Ketik | Hasil |
|---|---|
| `skip 08` | slot itu dilewati hari ini (sebelum diposting ke Instagram) |
| `revisi 08 1: lebih santai` | konten otomatis slot itu ditulis ulang sebelum tayang |
| `ganti topik 16` | konten slot `jam16` dibuat ulang dengan topik lain |
| `OK 1` / `OK 2` | hanya untuk usulan manual (`threads …` atau "buatkan konten"; saat ini tidak ada akun Threads aktif) |
| `status` | ringkasan hari ini: slot Instagram dengan jam IG dan status Instagram-nya |
| `contoh: <teks postingan Anda>` | disimpan sebagai acuan gaya bahasa |
| `daftar contoh` / `hapus contoh 3` | kelola contoh gaya |
| `buatkan konten tema parenting gen alpha` | usulan manual bertema (2 opsi, perlu `OK`) |
| `analisa tren teknologi minggu ini` | ringkasan + ide konten |
| `threads laporan` / `threads laporan @bisnis` | laporan performa + rencana minggu depan sekarang (saat ini Instagram saja) |
| `rencana minggu ini?` / `ganti rencana Rabu jam16 jadi …` | lihat / ubah rencana konten (hasilnya di Telegram) |
| `repurpose <url artikel / video YouTube>` | utas + carousel + skrip Reels + newsletter (hasilnya di Telegram; juga bisa diminta dari Telegram) |
| `sapa pagi sekarang` | `jalankan sapa` sekali; ringkasannya dikirim ke Telegram (nomor yang sudah disapa hari ini dilewati) |

Draf **Berita AI** (`ai1`, `ai2`) ditinjau di **Telegram**, bukan WhatsApp: tombol `✅ Setuju ai1`, `✏️ Revisi ai1`,
`🗑 Buang ai1` (atau ketik `setuju ai1`, `revisi ai2: <apa yang diubah>`, `buang ai1`). Lihat *Berita AI*.

Kode slot memakai **slot sumber**, bukan jam Instagram: `08` = `jam08` (Deep Dive, tayang IG 10.00), `16` = `jam16`
(Kisah Nyata, IG 19.00). `ig10`/"yang jam 10" = `jam08`, `ig19` = `jam16`. Slot lain tidak berisi konten. Setelah konten
sedang/sudah diposting ke Instagram (atau gagal di sana), `skip`, `revisi`/`ganti`, dan `simpan` ditolak.

## Tema & jadwal per akun (otomatis; rubrik @lantip.ai.id sejak skill 1.15.0)

| Akun | Tema | Threads | Instagram |
|---|---|---|---|
| @lantip.ai.id (`bisnis`) | teknologi (AI, cloud, DevOps, keamanan, software); bisnis hanya sebagai sisi bisnis teknologi | **nonaktif** (dinonaktifkan permanen oleh Threads) | 2× sehari otomatis (10.00 Deep Dive, 19.00 Kisah Nyata) + hingga 2 Berita AI (12.00, 15.00) bila disetujui di Telegram; konten khusus Instagram (tabel *Jadwal Instagram*) |
| @nasir19noor (`utama`) | personal & pengetahuan (rubrik di bawah) | **nonaktif** (dinonaktifkan permanen oleh Threads); dulu 6×: 5 slot harian + 1 slot mingguan | tidak ada |

> **Threads nonaktif untuk kedua akun.** `antrian.NONAKTIF = {"utama", "bisnis"}`: tidak ada job "Threads posting",
> `post_threads` menolak semua slot terjadwal (kode 2, "nonaktif di Threads"), slot Threads tanpa konten tidak tampil
> di `status`, dan slot manual tidak bisa disimpan (`antrian.AKUN_MANUAL` = `None`). Slot sumber Instagram
> @lantip.ai.id tetap dibuat dan disimpan `disetujui`, tetapi hanya diposting ke Instagram. Jadwal & rubrik Threads
> di bawah tetap disimpan di `antrian.py`. **Mengaktifkan lagi:** hapus akunnya dari `NONAKTIF`, merge, lalu
> **Actions → Deploy konten-threads → Run workflow** dengan **reset_cron**. Untuk `bisnis`, slot sumber JADWAL_IG-nya
> kembali menjadi cross-post (Instagram memposting ulang utas yang sudah terposting di Threads).

### Jadwal Instagram @lantip.ai.id (WIB, yang berjalan saat ini)

`antrian.JADWAL_IG`. Rubrik @lantip.ai.id dibuat setiap hari khusus untuk Instagram, di jam Instagram.
Konten disimpan dengan nama **slot sumbernya** (`jam08`, `jam16`, `ai1`, `ai2`), jadi rubrik, validasi, riwayat
topik, dan perintah tetap memakai nama itu. `ai1`/`ai2` (Berita AI, `antrian.TINJAU`) hanya tayang bila pemilik
menyetujui drafnya di Telegram; dua lainnya otomatis. Kisah Fiktif (`jam10`), Fun Fact (`jam12`), Kutipan Tokoh (`jam14`), Tips & Trik
(`jam18`), dan Berita (`jam20`) tidak dibuat dan tidak dipublikasikan.

| Slot IG | Jam IG | Slot sumber | Rubrik | Bentuk di Instagram | Konten dibuat |
|---|---|---|---|---|---|
| `ig10` | 10.00 | `jam08` | Deep Dive | carousel (panjang) | 09.00 |
| `ig12` | 12.00 | `ai1` | Berita AI (perlu Setuju di Telegram) | carousel (panjang) | draf 08.00 |
| `ig15` | 15.00 | `ai2` | Berita AI (perlu Setuju di Telegram) | carousel (panjang) | draf 08.00 |
| `ig17` | 17.00 | `rp1` | Repurpose (perlu Setuju di Telegram) | carousel (panjang) | saat diminta |
| `ig19` | 19.00 | `jam16` | Kisah Nyata | carousel (panjang) | 18.00 |

Jam pembuatan = jam IG dikurangi 60 menit (panjang) atau 30 menit (pendek), dari `antrian.jam_buat`; draf Berita AI
dibuat bersama oleh satu job pada `antrian.JAM_TINJAU` (08.00). Cek di server
dengan `jalankan antrian jadwal`. Mengubah `JADWAL_IG` perlu reset cron.

### Jadwal Threads gabungan kedua akun (WIB, urut jam) — tidak berjalan

Tidak ada kolom yang berjalan saat ini (kedua akun ada di `NONAKTIF`); tabel ini untuk acuan bila akun diaktifkan
lagi. Saat itu: 7 posting @lantip.ai.id + 6 posting @nasir19noor = 13 sehari.
Format: **utas** = utas panjang 4–7 postingan (@nasir19noor: boleh jadi pendek bila bahannya sedikit), **pendek** =
1 postingan. Jam di kurung = jam konten dibuat (cron "Threads buat") bila slotnya aktif di Threads.

| Jam posting | Hari | @lantip.ai.id (`bisnis`) | @nasir19noor (`utama`) |
|---|---|---|---|
| 08.00 | setiap hari | `jam08` Deep Dive · utas (07.00) | |
| 09.00 | setiap hari | | `u09` Berita & Dampak · utas · tanpa gambar, URL (08.00) |
| 09.23 | Sabtu | | `usab` Fun Fact Wisata · pendek (08.53) |
| 09.40 | Jumat | | `ujum` Petuah Islami · pendek (09.10) |
| 09.47 | Minggu | | `umin` Psikologi & Parenting · utas (08.47) |
| 10.00 | setiap hari | `jam10` Kisah Fiktif · utas (09.00) | |
| 10.20 | Kamis | | `ukam` Polling · pendek · tanpa gambar (09.50) |
| 10.30 | Senin | | `usen` Pepatah Jawa · pendek (10.00) |
| 10.30 | Selasa | | `usel` Tips & Trik · utas (09.30) |
| 10.30 | Rabu | | `urab` Kuliner · utas (09.30) |
| 12.00 | setiap hari | `jam12` Fun Fact · pendek (11.30) | |
| 12.30 | setiap hari | | `u1230` Kisah Tokoh · utas (11.30) |
| 14.00 | setiap hari | `jam14` Kutipan Tokoh · pendek (13.30) | |
| 15.00 | setiap hari | | `u15` Kutipan Lucu · pendek (14.30) |
| 16.00 | setiap hari | `jam16` Kisah Nyata · utas (15.00) | |
| 17.00 | setiap hari | | `u17` Fun Fact · pendek (16.30) |
| 18.00 | setiap hari | `jam18` Tips & Trik · pendek (17.30) | |
| 19.30 | setiap hari | | `u1930` Penjelasan Teknologi · utas (18.30) |
| 20.00 | setiap hari | `jam20` Berita · pendek · tanpa gambar, URL (19.30) | |
| 21.00 | Minggu | laporan mingguan (Telegram) | laporan mingguan (Telegram) |
| 23.00 | setiap hari | hapus gambar di server (GitHub Actions) | hapus gambar di server (GitHub Actions) |

Sumber kebenaran jadwal adalah `antrian.py` (`JADWAL`, `HARI`, `RUBRIK`); cek versi terkini di server dengan
`jalankan antrian jadwal`. Jika jadwal di kode berubah, perbarui tabel ini juga.

Rubrik @lantip.ai.id (`antrian.RUBRIK`; lihat dengan `jalankan antrian jadwal`):

| Jam | Slot | Rubrik | Format | Gambar |
|---|---|---|---|---|
| 08.00 | `jam08` | Deep Dive: penjelasan mendalam satu teknologi | utas panjang | template/desain bebas |
| 10.00 | `jam10` | Kisah Fiktif dengan pelajaran nyata, **diakui fiktif** di postingan pertama | utas panjang | template/desain bebas |
| 12.00 | `jam12` | Fun Fact teknologi (terverifikasi, bersumber) | pendek | foto asli sebagai background |
| 14.00 | `jam14` | Kutipan Tokoh teknologi (bersumber) | pendek | foto tokoh sebagai background |
| 16.00 | `jam16` | Kisah Nyata/sejarah teknologi | utas panjang | foto asli |
| 18.00 | `jam18` | Tips & Trik | pendek | foto asli bila relevan, selain itu template |
| 20.00 | `jam20` | Berita teknologi ≤ 24 jam + URL berita | pendek | tanpa gambar (kartu pratinjau tautan) |

`antrian simpan` menolak konten yang melanggar syarat rubrik: Kisah Fiktif tanpa kata "fiktif" di postingan 1,
Berita tanpa URL atau dengan gambar, Fun Fact/Kutipan/Kisah Nyata/Deep Dive tanpa `sumber`, atau format yang salah.
Agar topik tidak berulang, `jalankan antrian rubrik --slot <slot>` menampilkan topik slot itu dalam rentang
tertentu (Fun Fact 90 hari, Kisah Nyata 180 hari, Kutipan Tokoh 30 hari, dst.). Foto background dibuat dengan
`render_visual --foto <path dari jalankan foto ambil>`: foto penuh, gradasi gelap, kredit foto otomatis.
Postingan teks yang memuat URL (rubrik Berita) dikirim dengan `link_attachment`, sehingga Threads menampilkan kartu
pratinjau tautan. **Mengubah format atau jam slot perlu reset cron** (jam pembuatan ikut bergeser).

Rubrik @nasir19noor (sejak skill 1.16.0). *Panjang\** = utas panjang, tetapi bila bahannya memang sedikit, Claude
membuat 1 postingan pendek. Menit ganjil disengaja.

| Hari | Jam | Slot | Rubrik | Format | Gambar |
|---|---|---|---|---|---|
| setiap hari | 09.00 | `u09` | Berita & Dampak: berita tech terbaru, dampaknya, dampak bagi Indonesia, cara menghadapinya | panjang\* | tanpa gambar, URL berita |
| setiap hari | 12.30 | `u1230` | Kisah Tokoh dengan POV personal (refleksi, bukan pengalaman karangan) | panjang\* | foto tokoh + overlay |
| setiap hari | 15.00 | `u15` | Kutipan Lucu (yang tidak terverifikasi ditulis "sering dikaitkan dengan …") | pendek | foto tokoh + overlay |
| setiap hari | 17.00 | `u17` | Fun Fact umum | pendek | foto + overlay |
| setiap hari | 19.30 | `u1930` | Penjelasan Teknologi untuk awam | panjang\* | foto + overlay, atau diagram |
| Senin | 10.30 | `usen` | Pepatah Jawa | pendek | ilustrasi pepatah (desain HTML/SVG) |
| Selasa | 10.30 | `usel` | Tips & Trik teknologi | panjang\* | foto + overlay |
| Rabu | 10.30 | `urab` | Kuliner (sejarah/fungsi bumbu, dsb.) | panjang\* | foto + overlay |
| Kamis | 10.20 | `ukam` | Polling teknologi (2–4 pilihan) | pendek | tanpa gambar |
| Jumat | 09.40 | `ujum` | Petuah Islami dari sufi/tokoh Islam (bukan ayat/hadis, sumber kitab jelas) | pendek | kaligrafi/foto tempat + overlay, bukan tokoh |
| Sabtu | 09.23 | `usab` | Fun Fact Wisata/Geografi | pendek | foto tempat + overlay |
| Minggu | 09.47 | `umin` | Psikologi, Parenting & Relationship | panjang\* | foto + overlay |

Rubrik Polling dikirim sebagai polling Threads (`poll_attachment`, field `polling` di antrian). Slot mingguan hanya
bisa disimpan dan tampil di `status` pada harinya. Kode slot untuk perintah WA memakai nama slotnya (`skip u1230`,
`revisi ujum 1: …`).

**Tanpa usulan.** Untuk tiap slot Instagram ada dua cron job: **"Threads buat <slot sumber>"** 60 menit (panjang) atau
30 menit (pendek) sebelum jam Instagram membuat satu konten sesuai tema akun dan rubrik slotnya (riset, tulisan,
gambar) dan menyimpannya sebagai sudah disetujui, tanpa pesan WA; **"Threads instagram <slot IG>"** di jam Instagram
memposting dan mengirim tautannya ke Telegram, jadi Anda bisa memeriksa dan menghapusnya di aplikasi Instagram bila
perlu. (Bila akun aktif di Threads, job keduanya adalah **"Threads posting <slot>"** di jam Threads.) Sebelum tayang
Anda masih bisa `skip 14`, `revisi 14 1: …`, `ganti topik 14`, atau `status`. Karena tidak diperiksa dulu, konten otomatis
menghindari topik sensitif (duka, politik, SARA, kesehatan berisiko, isu hukum, saran investasi) dan memilih topik
evergreen bila kabar terbaru belum pasti. Konten juga **tidak mengarang pengalaman pribadi** (mis. "sore ini saya
beli mendoan…", "anak saya tadi…"); sudutnya fakta, tips, opini, atau pertanyaan ke pembaca. Cerita pribadi hanya
dipakai bila Anda sendiri yang menceritakannya. Satu-satunya fiksi: rubrik Kisah Fiktif @lantip.ai.id, yang
selalu diakui fiktif, memakai orang ketiga dengan nama karangan, dan tidak menyebut orang/perusahaan nyata.

Jadwal, tema, dan rubrik ada di `antrian.py` (`JADWAL`, `HARI`, `TEMA`, `RUBRIK`, `OTOMATIS`, `jam_buat`; cek dengan
`jalankan antrian jadwal`); jadwal Instagram di `JADWAL_IG`. `cron-setup.sh` membacanya lewat `antrian.py cron-tabel`
(slot Threads aktif; saat ini kosong) dan `antrian.py cron-ig` (8 kolom: `akun slot_ig slot_sumber menit jam
menit_buat jam_buat format`, mis. `bisnis ig10 jam08 0 10 0 9 panjang`; `- -` = cross-post tanpa job buat). Slot akun utama: harian `u09`,
`u1230`, `u15`, `u17`, `u1930`; mingguan `usen`, `usel`, `urab`, `ukam`, `ujum`, `usab`, `umin`.
`THREADS_AKUN_JADWAL` di `.env` tidak dipakai lagi (boleh dihapus).

### Hapus semua cron job Threads dan daftarkan ulang

Dipakai saat pindah versi, atau bila daftar job di server tidak lagi cocok dengan repo (mis. job buatan tangan).
Job yang namanya diawali **"Threads "** dihapus semua (termasuk job dari versi lama, mis. "Threads posting jam08"),
lalu **10 job** didaftarkan ulang:

| Job | Jumlah | Jam (WIB) |
|---|---|---|
| `Threads sapa pagi` | 1 | setiap hari 07.00 |
| `Threads berita AI` | 1 | 08.00 (draf `ai1` + `ai2` → Telegram) |
| `Threads buat jam08` / `jam16` | 2 | 09.00 / 18.00 |
| `Threads instagram ig10` / `ig12` / `ig15` / `ig17` / `ig19` | 5 | 10.00 / 12.00 / 15.00 / 17.00 / 19.00 |
| `Threads laporan mingguan` | 1 | Minggu 21.00 |

Nama job tetap diawali "Threads " agar `reset` bisa menghapusnya (termasuk "Threads sapa pagi", walau isinya
WhatsApp). Job buat dan instagram sebuah slot hanya didaftarkan
bila `IG_ACCESS_TOKEN_BISNIS` dan `IG_USER_ID_BISNIS` ada di `~/.hermes/.env`; bila tidak, keduanya dilewati dan
nama variabel yang kurang dicetak (tanpa IG: 2 job, laporan dan sapa pagi; job berita AI juga dilewati). Sebelumnya 9 job
(tanpa Repurpose), 6 job (tanpa Berita AI), sebelum itu 5 job (tanpa sapa pagi), sebelum itu
11 job (5 buat + 5 instagram + 1), dan sebelum itu lagi
17 job (bisnis 7 buat + 7 posting, Instagram 2, laporan 1). Bila akun diaktifkan lagi di Threads: hanya `bisnis` =
22 job (7 buat + 7 posting + 2 instagram cross-post + berita AI + 3 instagram tinjauan + laporan + sapa pagi),
kedua akun = 46 (`ai1`/`ai2`/`rp1` tetap khusus Instagram). Job cron Hermes lain (yang namanya tidak diawali "Threads ") tidak disentuh.

- **Dari GitHub:** **Actions → Deploy konten-threads → Run workflow**, centang **reset_cron**, lalu Run. Skill
  dipasang dulu, kemudian cron di-reset; ringkasannya tampil di halaman run.
- **Dari server:** `bash cron-setup.sh reset` (di folder repo).

Cek hasilnya dengan `hermes cron list`. (`reset` membaca id job dari `~/.hermes/cron/jobs.json`, karena
`hermes cron list` tidak punya keluaran JSON, lalu menghapusnya dengan `hermes cron remove <id>`.) `bash cron-setup.sh` tanpa `reset` hanya menambah job, jadi jangan dijalankan
di server yang sudah punya job Threads (job akan dobel).

## Laporan performa mingguan + rencana konten

Setiap **Minggu 21.00 WIB** (job "Threads laporan mingguan", Mode 5) bot mengirim ke Telegram, per akun Instagram:

1. **Laporan performa** (`jalankan laporan buat`, angka dari Instagram API, disimpan di SQLite): follower dan
   penambahannya, ringkasan minggu ini (postingan, reach, interaksi = suka + komentar + disimpan + dibagikan, dan
   rasionya terhadap reach), postingan dengan reach / interaksi tertinggi dan yang paling sepi, angka final minggu
   lalu, tautan 3 teratas, dan **pola 8 minggu**: per rubrik, kategori, jam tayang, hari, dan jenis visual —
   rata-rata reach ("paling ramai") dan rasio interaksi/reach. Satu minggu hanya 2–4 postingan, jadi pola dihitung
   dari 8 minggu; selama datanya < 6 postingan, laporan menulis bahwa pola belum bisa disimpulkan.
2. **Rencana konten minggu depan** yang disusun Claude dari pola itu: fokus minggu depan, lalu per hari dan slot
   (`jam08` Deep Dive, `jam16` Kisah Nyata: topik konkret; `ai1`/`ai2` Berita AI: arah/tema), masing-masing dengan
   alasannya, plus catatan untuk Anda (mis. usulan jam tayang — jadwal tidak diubah otomatis). Rencana divalidasi dan
   disimpan (`jalankan laporan rencana-simpan`); job pembuat konten (Mode 6) dan Berita AI (Mode 9) membaca entri
   hari itu (`jalankan laporan rencana --tanggal … --slot …`) dan mengikutinya bila topiknya lolos aturan konten.
   Minta perubahan kapan saja ("ganti rencana Rabu jam16 jadi sejarah Linux"); lihat dengan "rencana minggu ini?".

Data Instagram disimpan di `laporan.db` (tabel `ig_postingan`, `ig_metrik` per pengambilan, `ig_follower`,
`ig_laporan`, `ig_rencana`), plus `bisnis/ig-<YYYY-Www>.json|.md` dan `bisnis/rencana-<YYYY-Www>.md`; ringkasannya
ikut di `pelajaran.md` / `jalankan laporan ringkas`. Sumber daftar postingan = antrian (slot dengan Instagram
`terposting`), jadi postingan yang dibuat manual di aplikasi Instagram tidak dihitung. Penambahan follower tampil
mulai laporan kedua (laporan pertama = titik awal). Akun Instagram = akun di `antrian.JADWAL` yang punya `IG_*` di
`.env` (atau `--akun`). Kode keluar 1 hanya bila semua akun yang dicoba (Threads dan Instagram) gagal; tanpa akun
apa pun: "Tidak ada yang dilaporkan…", kode 0. Perubahan prompt job ini perlu **reset_cron** sekali.

### Bagian Threads (nonaktif; berlaku lagi bila akun diaktifkan kembali)

Kedua akun nonaktif di Threads, jadi `laporan buat` tidak memanggil API Threads. Bila aktif lagi: setiap **Minggu 21.00 WIB** bot mengirim **satu pesan Telegram per akun** (@nasir19noor = `utama`,
@lantip.ai.id = `bisnis`): jumlah utas, views, interaksi dan rasionya, **penambahan follower**, utas dengan
interaksi / reply / views terbanyak dan yang paling sepi, pola per kategori, waktu, format, dan jenis visual,
angka final minggu lalu, tautan 3 utas teratas, lalu 3 saran minggu depan dari Claude. Pola waktu dibandingkan
per jam posting (dibulatkan ke jam terdekat), jadi terlihat slot mana yang paling ramai.

- **Rentang:** Senin 00.00 WIB s.d. saat laporan dibuat; postingan yang dibuat manual di aplikasi Threads ikut dihitung.
  Interaksi = like + reply + repost + quote + share; metrik sebuah utas diambil dari postingan pertamanya.
- **Follower:** API hanya memberi jumlah saat ini, jadi laporan pertama mencatat titik awal; penambahan tampil mulai
  laporan berikutnya. Catat titik awal lebih cepat: `jalankan laporan snapshot`.
- **Disimpan** di `~/.hermes/konten-threads/laporan/`: `laporan.db` (SQLite: postingan, metrik per
  pengambilan, follower, laporan + saran), `<akun>/<YYYY-Www>.json` dan `.md`, serta `pelajaran.md`
  (4 laporan terakhir + tren 8 minggu per akun). Agen membacanya (`jalankan laporan ringkas --akun …`) sebelum
  membuat konten.
- **Syarat:** token setiap akun punya izin `threads_manage_insights`. Token lama belum punya: tambahkan izinnya di
  aplikasi Meta, buat token baru untuk tiap akun, isi `~/.hermes/.env`, lalu `hermes gateway restart`.
- **Job laporan belum ada di server?** Jalankan reset cron (lihat *Hapus semua cron job Threads dan daftarkan
  ulang*); job laporan ikut didaftarkan.

## Sapa pagi WhatsApp

Setiap hari pukul **07.00 WIB** job **"Threads sapa pagi"** (tanpa skill konten) menjalankan `jalankan sapa`
sekali. Skrip itu mengirim teks persis ini ke setiap nomor di allowlist WhatsApp Hermes:

```
[LANTIP] Selamat pagi, ada yang bisa dibantu
```

Satu baris ringkasan dikirim ke Telegram (`THREADS_TELEGRAM`), mis.
`🌅 Sapa pagi: 3 terkirim, 0 sudah hari ini, 1 entri dilewati, 1 gagal (+62*******5678: <alasan>)`.

- **Penerima** = `WHATSAPP_ALLOWED_USERS` (dipisah koma), dibaca ulang setiap pagi dari environment atau
  `~/.hermes/.env`. Entri `*`, id grup (`…@g.us`), entri kosong, dan yang bukan nomor internasional (9–15 angka
  berkode negara, dengan atau tanpa `+`; spasi, `-`, `.`, `()`, awalan `whatsapp:`, akhiran `@s.whatsapp.net` dan
  awalan `00` dirapikan) dilewati; nomor ganda dikirimi sekali. Pengiriman lewat
  `hermes send --to whatsapp:<nomor>@s.whatsapp.net`, dengan jeda 2 detik antar-nomor; bridge WhatsApp gateway
  harus hidup.
- **Mengubah penerima:** ubah `WHATSAPP_ALLOWED_USERS` di `~/.hermes/.env`, lalu `hermes gateway restart`. Berlaku
  mulai pagi berikutnya; **tidak perlu reset cron**. Ingat bahwa daftar ini juga menentukan siapa yang boleh chat
  dengan bot.
- **Tidak ada sapa ganda:** nomor yang terkirim dicatat di
  `~/.hermes/konten-threads/sapa/YYYY-MM-DD.json` setelah tiap kiriman, di bawah kunci file per hari.
  Run kedua di hari yang sama (job dobel, jalankan ulang manual) hanya mengirim ke nomor yang belum tercatat,
  jadi menjalankan ulang setelah sebagian gagal hanya mengulang nomor yang gagal. Log ini hanya ada di server.
- **Nomor disamarkan:** keluaran skrip (termasuk pesan galat) hanya menampilkan 4 angka terakhir, mis.
  `+62*******1234`.
- **Kode keluar:** 0 = selesai (termasuk tidak ada nomor untuk disapa, atau semua sudah disapa hari ini); 1 =
  allowlist tidak terbaca, atau semua kiriman gagal (mis. WhatsApp terputus).
- **Cek tanpa mengirim:** `jalankan sapa --dry-run` mencetak penerima (tersamar) dan teksnya, tanpa mengirim dan tanpa
  menulis log. `--tanggal YYYY-MM-DD` hanya untuk uji (tanggal log).
- **Balasan dari nomor yang disapa** adalah chat biasa. Perintah konten (`threads`, `OK`, `skip`, `revisi`, …) tetap
  hanya dari nomor pemilik. Pemilik bisa meminta `sapa pagi sekarang` untuk menjalankannya sekali di luar jadwal.

> ⚠️ **Risiko spam/blokir WhatsApp.** Pesan harian yang tidak diminta bisa dilaporkan sebagai spam, dan WhatsApp bisa
> membatasi atau memblokir nomor bot (yang juga dipakai untuk perintah ke Hermes). Jaga daftar tetap kecil, isi hanya
> nomor orang yang sudah setuju menerima sapa ini, dan hapus nomor yang tidak lagi ingin menerimanya.

**Setelah merge**, jalankan sekali **Actions → Deploy konten-threads → Run workflow** dengan **reset_cron**, lalu
cek di server: `jalankan sapa --dry-run` dan `hermes cron list | grep -c "Threads sapa pagi"` (harus 1). Uji kirim
sungguhan sekali bila perlu: `hermes cron run "Threads sapa pagi"`.

## Instagram @lantip.ai.id (satu-satunya kanal yang berjalan)

Karena @lantip.ai.id dinonaktifkan Threads, Instagram kini kanal mandiri: dua rubrik dibuat setiap hari khusus untuk
Instagram dan diposting otomatis tanpa persetujuan, di jam Instagram (tabel *Jadwal Instagram @lantip.ai.id* di
atas: `ig10` 10.00 ← `jam08` Deep Dive, `ig19` 19.00 ← `jam16` Kisah Nyata, keduanya carousel), ditambah hingga dua
Berita AI (`ig12`, `ig15`) yang hanya tayang setelah disetujui di Telegram (lihat *Berita AI*). Rubrik lain tidak
dipublikasikan.

- **Slot khusus Instagram** (slot sumber milik akun di `NONAKTIF`): job "Threads buat <slot sumber>" menyimpan konten
  `disetujui` (`antrian rubrik` menampilkan `Tayang: Instagram 10:00 WIB (ig10), tidak ke Threads`), lalu
  `post_instagram --dari <slot sumber>` memposting konten yang disetujui itu. Status slot tidak pernah menjadi
  `terposting` (artinya "tayang di Threads"); status Instagram ada di `ig.status`: kosong → `memposting` →
  `terposting` atau `gagal`.
- **Cross-post** (bila akun sumber aktif lagi di Threads): seperti dulu, hanya utas yang sudah `terposting` di Threads
  yang diposting ulang, dan slot itu tidak punya job buat sendiri.
- **Bentuk (JPEG 1080×1350):** rubrik **pendek** (saat ini tidak dijadwalkan; dukungannya tetap ada untuk nanti) =
  **tepat 1 gambar**: gambar rubrik, atau satu kartu teks bila tidak ada gambar; teks lengkapnya di caption. Rubrik
  **panjang** (Deep Dive, Kisah Nyata) = **carousel** maks 10 slide: gambar sebagai sampul (bila tidak ada, postingan 1 jadi sampul teks),
  satu slide per postingan, slide penutup "Follow @lantip.ai.id untuk konten teknologi setiap hari." (label
  "Instagram"; selama akun aktif di Threads: "untuk utas teknologi…", label "Threads · Instagram").
- **Caption** (maks 2200 karakter): postingan 1 + "Geser untuk baca selengkapnya" (carousel saja) + sumber + 3–5
  hashtag (tag topik + `IG_HASHTAG_BISNIS`, default `#teknologi #techindonesia #lantipai`). Ajakan "Utas lengkapnya
  juga di Threads" hanya ditulis bila akunnya aktif di Threads. Tautan di caption Instagram tidak bisa diklik.
- **Dilewati** (kode 2, tanpa panggilan API) bila slot khusus Instagram belum punya konten `disetujui` (belum dibuat,
  `menunggu`, atau `dilewati`), lalu diumumkan ke Telegram. **Tidak ada posting ganda:** `antrian.klaim_ig` mengunci
  `ig.status = memposting` sebelum apa pun dikirim; job kedua keluar dengan kode 2. `antrian status` menampilkan
  mis. `- jam08 (10:00 WIB, Instagram ig10): [bisnis] disetujui (…) | Instagram terposting → <tautan>`.
- Jadwal diubah di `antrian.JADWAL_IG` (tiap slot sumber hanya untuk satu slot IG), lalu reset cron.

**Persiapan (sekali):**
1. Akun Instagram **Professional** (Business/Creator), publik.
2. Meta app dengan use case **Instagram API** → *API setup with Unified login* → **2. Generate access tokens** →
   Add account (lantip.ai.id, sebagai Instagram Tester) → **Generate token**. Langkah 1 (configuration) tidak perlu.
   Token diawali `EAA…`, jadi API-nya `graph.facebook.com` (bukan graph.instagram.com).
3. Isi `~/.hermes/.env`: `IG_USER_ID_BISNIS` (angka di bawah nama akun, mis. 17841…) dan `IG_ACCESS_TOKEN_BISNIS`.
4. Cek: `~/.hermes/skills/konten-threads/scripts/jalankan post_instagram --cek --akun bisnis`
   (akun, kuota 100 posting/24 jam, masa berlaku token, izin).
5. Uji tanpa posting: `jalankan post_instagram --dari jam08 --dry-run` (perlu konten `jam08` hari ini yang
   `disetujui`; slide di `~/.hermes/konten-threads/instagram/<tanggal>_jam08/`). `--akun` bawaannya
   `antrian.AKUN_IG` (`bisnis`).
6. Reset cron (**Actions → Deploy konten-threads → Run workflow** dengan **reset_cron**): job "Threads buat" dan
   "Threads instagram" tiap slot (dan "Threads berita AI") hanya didaftarkan bila kedua variabel IG di atas sudah
   terisi (10 job; tanpa IG 2 job, yaitu laporan mingguan dan sapa pagi).

**Token:** bila `--cek` menunjukkan token berakhir (mis. 60 hari), isi `IG_APP_ID` dan `IG_APP_SECRET` (App settings
→ Basic) lalu `jalankan post_instagram --refresh-token --akun bisnis`, atau buat token baru di dashboard.

**Gagal sebelum publish** (render, imgbb, atau pembuatan container): status `ig` dihapus, kode 1; aman dijalankan
ulang. **Gagal di tengah/sesudah publish** (status `gagal` + pesan galat): tidak diulang otomatis. Cek Instagram;
bila belum tayang, `jalankan antrian ig-ulang --slot jam08` lalu `jalankan post_instagram --dari jam08`.

**Laporan mingguan** berisi laporan performa Instagram (pola 8 minggu) dan rencana konten minggu depan; lihat
*Laporan performa mingguan + rencana konten*.

## Berita AI — draf harian dengan tinjauan di Telegram

Pipeline konten @lantip.ai.id: setiap pagi pukul **08.00 WIB** job **"Threads berita AI"** (Mode 9) meriset berita
AI terbaru (≤ 24 jam, sumber primer dan media kredibel), membuat **dua draf carousel Instagram** untuk dua berita
yang berbeda (slot `ai1` dan `ai2`, `antrian.TINJAU`), menyimpannya sebagai `menunggu`, lalu menjalankan
`jalankan telegram draf`. Skrip itu mengirim ke chat Telegram pemilik (`THREADS_TELEGRAM`), untuk setiap draf:
slide carousel-nya (persis yang akan diposting) dan caption-nya; lalu satu pesan dengan tombol:

```
✅ Setuju ai1   ✏️ Revisi ai1   🗑 Buang ai1
✅ Setuju ai2   ✏️ Revisi ai2   🗑 Buang ai2
```

- **Setuju** → draf `disetujui`, dan job Instagram slot itu memposting pada jamnya (`ai1` 12.00, `ai2` 15.00). Bila
  disetujui setelah jamnya lewat, agen langsung memposting saat itu juga.
- **Revisi** → agen menanyakan apa yang diubah (atau langsung, mis. `revisi ai1: judulnya lebih tajam`), memperbaiki
  draf, dan mengirim pratinjau baru. Persetujuan lama gugur; perlu Setuju lagi.
- **Buang** → draf `dilewati`, tidak pernah diposting.
- Tidak ditinjau sampai jamnya → **tidak diposting** (job Instagram melaporkan "belum disetujui" ke Telegram).
  Draf hanya berlaku untuk hari itu.

**Cara kerja tombol:** tombolnya *papan tombol balasan* Telegram (ReplyKeyboardMarkup), bukan tombol inline: menekan
tombol mengirim teksnya (`✅ Setuju ai1`) sebagai pesan biasa dari Anda ke bot. Pesan itu diterima gateway Hermes
seperti chat biasa, dan aturan di `~/.hermes/SOUL.md` (dari `AGENTS-tambahan.md`) mengarahkannya ke skill
(Mode 9). `telegram.py` hanya mengirim lewat Bot API (tidak membaca pembaruan), jadi tidak berebut `getUpdates`
dengan gateway. Hanya chat `THREADS_TELEGRAM` yang boleh meninjau; Hermes sendiri juga hanya melayani
`TELEGRAM_ALLOWED_USERS`.

**Persiapan:** `TELEGRAM_BOT_TOKEN` (bot Telegram yang dipakai Hermes) dan `THREADS_TELEGRAM` di `~/.hermes/.env`,
IG `bisnis` sudah terisi (lihat *Instagram*), lalu deploy dengan **reset_cron**. Cek tanpa mengirim:
`jalankan telegram draf --dry-run` (merender slide draf yang menunggu dan mencetak pesannya). Uji sungguhan:
`hermes cron run "Threads berita AI"`. Kirim ulang tombol kapan saja: `jalankan telegram tombol`.

Mengubah jam tayang: `JADWAL_IG` (`ig12`/`ig15`) dan `JAM_TINJAU` di `antrian.py`, lalu reset cron. `antrian status`
menampilkan mis. `- ai1 (12:00 WIB, Instagram ig12): [bisnis] menunggu persetujuan Telegram (<topik>)`.

## Repurpose — satu artikel/video jadi empat konten

Kirim ke bot (WhatsApp dari nomor pemilik, atau chat Telegram pemilik): **`repurpose <url>`** (juga "olah <url>",
"jadikan konten <url>"). URL boleh artikel atau video YouTube. Hasilnya dikirim ke **Telegram** (Mode 10):

| Keluaran | Bentuk | Tayang? |
|---|---|---|
| 🧵 Utas Threads | 3–10 postingan (≤ 500 karakter), URL sumber di akhir | **Tidak** — Threads nonaktif; teks siap salin |
| 📸 Carousel Instagram | 4–7 slide, pratinjau slide + tombol Setuju/Revisi/Buang | **Ya, bila disetujui**: slot `rp1`, 17.00 WIB (langsung bila disetujui setelah 17.00) |
| 🎬 Skrip Reels | 15–90 detik: adegan (waktu, visual, narasi, teks di layar) + caption | **Tidak** — skrip untuk direkam sendiri |
| 📰 Newsletter | subjek, pratinjau, isi Markdown (berkas `.md`) | **Tidak** — tempel ke layanan newsletter Anda |

Cara kerja: `jalankan repurpose ambil <url>` mengambil teks sumber — artikel dari HTML (pustaka standar; hanya host
publik, maks 5 MB), video YouTube dari subtitle (manual atau otomatis, bahasa Indonesia lalu Inggris) lewat
**yt-dlp** di venv. Halaman yang butuh JavaScript/berbayar atau video tanpa subtitle: agen membaca sumbernya dengan
alatnya sendiri lalu mengirim teksnya (`--judul … < teks`). Claude menulis keempat keluaran dengan kata-kata sendiri
(bukan salinan; kutipan pendek saja; angka hanya dari sumber; sumber selalu disebut), lalu `repurpose simpan`
memvalidasinya (panjang, URL sumber di setiap keluaran, aturan rubrik, tanpa ayat/hadis) dan memasukkan carousel ke
antrian `rp1` hari ini sebagai `menunggu`; `repurpose kirim` mengirim semuanya ke Telegram.

- **Satu carousel repurpose per hari** (slot `rp1`). Permintaan kedua di hari yang sama mengganti draf yang masih
  menunggu; bila `rp1` hari itu sudah tayang, carousel dijadwalkan ke tanggal lain (`--tanggal`).
- Data di `~/.hermes/konten-threads/repurpose/<YYYY-MM-DD-NN>/` (`sumber.json`, `hasil.json`, `utas.md`,
  `reels.md`, `newsletter.md`). `jalankan repurpose daftar` = 10 terakhir.
- Revisi carousel lewat tombol **Revisi rp1**; minta perubahan utas/Reels/newsletter dengan pesan biasa.
- Gunakan untuk konten yang boleh Anda olah ulang (tulisan/video sendiri, atau rangkuman dengan sumber yang disebut).

## Deploy otomatis (GitHub Actions)

Setiap push ke `main` yang mengubah `skills/`, `pasang.sh` atau `AGENTS-tambahan.md` menjalankan
`.github/workflows/deploy.yml` di server Hermes: memeriksa skrip, memasang skill (`pasang.sh`: mengganti
`~/.hermes/skills/konten-threads` dengan salinan repo, contoh gaya yang tersimpan dari WhatsApp tetap dipertahankan),
`chmod +x` skrip, lalu `hermes gateway restart`. Hanya folder `konten-threads` yang diganti; skill bawaan Hermes dan
skill lain di `~/.hermes/skills/` tidak disentuh. Bisa juga dijalankan manual dari tab **Actions → Deploy
konten-threads → Run workflow**.

> Tanpa terminal, `hermes gateway restart` menolak berjalan bila gateway sedang menjalankan obrolan atau job cron
> (workflow sengaja tidak memakai `--yes`, agar posting yang sedang berjalan tidak terpotong). Workflow lalu gagal
> dengan pesan jelas; skill sudah tersalin, cukup jalankan ulang workflow beberapa menit kemudian.

Workflow ini berjalan **di server itu sendiri**, lewat self-hosted runner. Pasang sekali, sebagai user yang menjalankan
Hermes (pemilik `~/.hermes`):
1. GitHub → repo ini → **Settings → Actions → Runners → New self-hosted runner** (Linux), ikuti perintahnya
   di folder mis. `~/actions-runner`. Saat `config.sh` menanyakan label, tambahkan **`contabo-2-hermes`**.
2. Jalankan sebagai layanan: `sudo ./svc.sh install <user> && sudo ./svc.sh start`.
3. Pastikan `hermes` ada di PATH runner: jika `command -v hermes` menunjuk ke folder di luar PATH
   standar, tambahkan folder itu ke `~/actions-runner/.path`, lalu `sudo ./svc.sh stop && sudo ./svc.sh start`.

`THREADS_PEMILIK` tetap harus ada di `~/.hermes/.env` — workflow berhenti dengan pesan jelas jika belum.
Push tidak menyentuh cron. Untuk menghapus semua job Threads dan mendaftarkannya ulang, jalankan workflow secara manual
dengan **reset_cron** dicentang (lihat *Hapus semua cron job Threads dan daftarkan ulang*).

### Hapus gambar harian

`.github/workflows/hapus-gambar.yml` berjalan setiap hari pukul **23.00 WIB** (cron GitHub `0 16 * * *`, UTC) di
runner yang sama dan menghapus semua isi `~/.hermes/konten-threads/gambar/` (PNG dan file `.akun`).
Jam itu sesudah posting terakhir (Instagram 19.00) dan sebelum konten pertama dibuat (09.00), jadi gambar slot terjadwal tidak
ikut terhapus sebelum tayang; gambar yang sudah diposting sudah tersimpan di imgbb/Threads. Sebelum menghapus,
workflow mencetak daftar file (waktu ubah, ukuran, nama) ke log dan ke ringkasan run, beserta jumlahnya. Bisa juga dijalankan manual: **Actions → Hapus gambar konten-threads → Run workflow**.
Catatan: usulan manual untuk tanggal berikutnya yang gambarnya dibuat hari ini ikut terhapus dan perlu dirender ulang.
Jadwal GitHub bisa terlambat beberapa menit, dan hanya berjalan dari branch default (`main`).

## Beberapa akun Threads

> Saat ini kedua akun ada di `antrian.NONAKTIF` (lihat *Tema & jadwal per akun*), jadi tidak ada yang diposting ke
> Threads. `--daftar-akun` tetap menampilkan akun nonaktif. Bagian ini berlaku bila akun diaktifkan lagi.

Akun **`utama`** = @nasir19noor, akun **`bisnis`** = @lantip.ai.id; keduanya punya jadwal dan tema sendiri (lihat
*Tema & jadwal per akun*). Di luar jadwal, akun mana pun bisa diposting sesuai permintaan (`threads @bisnis …`), dengan
gaya bahasa dan contoh yang sama; persetujuan tetap dari nomor pemilik. Cek dengan `jalankan post_threads --daftar-akun`:
tiap akun ditandai jam terjadwalnya, dan ada peringatan bila akun berjadwal belum punya token.

**Menambah akun** (mis. `bisnis`):
1. Di aplikasi Meta yang sama, tambahkan akun Threads itu sebagai *Threads Tester* (langkah 3 di atas), terima
   undangannya dari akun tersebut, lalu buat long-lived token untuknya.
2. Tambahkan ke `~/.hermes/.env` (lihat `env.example`):
   ```bash
   THREADS_USER_ID_BISNIS=...
   THREADS_ACCESS_TOKEN_BISNIS=...
   THREADS_HANDLE_BISNIS=@akunbisnis
   ```
3. Cek: `jalankan post_threads --cek --akun bisnis`, lalu `jalankan post_threads --daftar-akun`.
4. `hermes gateway restart`.

**Memakai**: sebut akunnya di pesan pemicu, mis. `threads @bisnis teknologi pendek` atau `threads akun bisnis …`.
Tanpa sebutan akun, konten untuk `utama`, atau akun aktif pertama bila `utama` nonaktif (`antrian.AKUN_MANUAL`;
`None` bila tidak ada akun aktif). Setiap usulan menyebut handle tujuannya, jadi periksa sebelum `OK`.

**Watermark gambar** selalu handle akun yang memposting: @lantip.ai.id untuk slot `jam…`, @nasir19noor untuk slot
`u…` (atau akun yang disebut untuk slot manual). Handle diambil dari `THREADS_HANDLE` / `THREADS_HANDLE_BISNIS` di
`.env`; jika kosong, dipakai kedua handle di atas. Gambar dengan watermark akun lain ditolak saat disimpan ke antrian.

## Perawatan
- **Token Threads** berlaku 60 hari, per akun. Perpanjang tiap bulan dengan `jalankan post_threads --refresh-token`
  (akun lain: `--refresh-token --akun bisnis`), atau tambahkan cron bulanan untuk itu.
- Riwayat & antrian: `~/.hermes/konten-threads/antrian/` (satu file JSON per hari).
- **Anti posting ganda**: `post_threads` mengunci slot (`memposting`) sebelum memanggil API, jadi slot yang sama
  tidak pernah terposting dua kali walau perintahnya dijalankan ulang atau job cron-nya dobel. Jika posting terhenti
  setelah sebagian utas terbit, statusnya `gagal` dan tidak diulang otomatis: cek di Threads, lalu balas `OK <kode> 1`
  untuk posting ulang. Instagram memakai kunci yang sama (`ig.status = memposting`, lihat *Instagram*). Cek job
  dobel: `hermes cron list | grep -c "Threads instagram"` harus 5, `grep -c "Threads sapa pagi"` harus 1,
  `grep -c "Threads berita AI"` harus 1, dan `grep -c "Threads posting"` harus 0 (total job Threads 10).
- Log sapa pagi: `~/.hermes/konten-threads/sapa/` (satu file JSON per hari; tidak tersentuh deploy).
- Laporan: `~/.hermes/konten-threads/laporan/` (tidak tersentuh deploy; cadangkan bersama `~/.hermes`).
- Ubah gaya tulisan di `referensi/gaya-bahasa.md`, sumber di `referensi/sumber-tren.md`, warna/desain di `templates/visual.html`
  (tata letak) dan `scripts/render_visual.py` (palet & font), arah seni desain bebas di `referensi/desain-bebas.md`.
- Visual otomatis bervariasi: `render_visual` memilih tata letak (kartu, poster, split, catatan, gelap, bingkai, majalah),
  pasangan font, dan varian palet yang paling lama tidak dipakai; desain bebas memakai arah seni yang berbeda tiap kali.
  Lihat riwayatnya: `jalankan ragam`; saran arah berikutnya: `jalankan ragam --saran`.
- Konten **tidak pernah** diposting tanpa balasan "OK" dari Anda.

## Pengembangan & uji

Uji ada di `tests/` (pytest + Hypothesis), dijalankan di mesin pengembang, bukan di server. Uji memakai folder
antrian sementara (`KONTEN_DATA_DIR`), tidak membaca `~/.hermes/.env`, dan semua panggilan Threads/Instagram/imgbb
diganti stub, jadi tidak ada yang terposting.

```bash
pip install -r tests/requirements-dev.txt
pytest tests          # Windows: py -m pytest tests
```
