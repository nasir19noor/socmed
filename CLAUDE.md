# socmed — notes for Claude

> **Current state: Instagram only.** Threads disabled both accounts permanently, so
> `antrian.NONAKTIF = {"utama", "bisnis"}` and nothing is posted to Threads. @lantip.ai.id
> (`bisnis`) publishes two automatic posts per day, created for and posted only to Instagram
> (`antrian.JADWAL_IG`, see "Instagram" below): 10:00 Deep Dive (`jam08`) and 19:00 Kisah
> Nyata (`jam16`), both carousels — plus up to two **Berita AI** carousels (`ai1` 12:00,
> `ai2` 15:00) drafted at 08:00 and posted only if the owner taps Setuju in Telegram (see
> "Berita AI pipeline" below), plus an on-demand **repurpose** carousel (`rp1` 17:00, same
review flow; see "Repurpose"). Fun Fact, Kutipan Tokoh, Tips & Trik, Kisah Fiktif and
> Berita are not published anywhere. A daily 07:00 WhatsApp greeting goes to every
> number in Hermes's `WHATSAPP_ALLOWED_USERS` (see "Greeting" below). Cron = **10 jobs**. After merging a change
> like this (including the greeting), the owner runs **Actions → Deploy konten-threads → Run workflow** with
> **reset_cron** ticked once; a push alone never touches cron, so the old jobs would keep running.
>
> **Platform: Hermes Agent** (Nous Research), migrated from OpenClaw. Hermes home = `~/.hermes`
> (`HERMES_HOME`): secrets in `~/.hermes/.env`, skill in `~/.hermes/skills/konten-threads/`, data
> in `~/.hermes/konten-threads/`, the "threads" rule in `~/.hermes/SOUL.md`. The one-time
> migration checklist (stop OpenClaw's jobs first, move `.env`, data and `contoh-postingan.md`,
> new runner label `contabo-2-hermes`) is at the top of README.md.

Automated Threads content for one personal account, run by a **Hermes Agent**
agent (Claude as the model) that takes the owner's commands over **WhatsApp**
and sends **every report to Telegram only** (see "Channels" below). The
agent researches trends, drafts posts in the owner's voice with a rendered
image, sends them to WhatsApp for approval, and posts only what the owner
approves. Everything user-facing — content, WhatsApp messages, README,
SKILL.md, script messages and comments — is in **Bahasa Indonesia**; keep it
that way. This file is in English, for whoever (or whatever) works on the code.

Read `README.md` (installation, WhatsApp commands) and
`skills/konten-threads/SKILL.md` (what the agent is told to do) before
changing behaviour. **Keep this file, README.md and SKILL.md current in the
same change as any code edit** — a stale file is worse than none.

## Layout

```
skills/konten-threads/          the Hermes skill — copied to ~/.hermes/skills/
  SKILL.md                      the agent's instructions: 4 modes, schedule, safety rules
  referensi/sumber-tren.md      where to research trends
  referensi/gaya-bahasa.md      the account's voice, hook and thread patterns
  referensi/contoh-postingan.md the owner's real posts (style reference; edited by contoh.py)
  referensi/desain-bebas.md     free-form HTML/SVG visuals: art-direction menu, fonts, rules
  templates/visual.html         1080×1350 template with 7 layouts (body class tata-*)
  scripts/jalankan              bash entry point: runs <script>.py with the venv's Python
  scripts/antrian.py            per-day queue of proposals and approvals (JSON)
  scripts/post_threads.py       posts the approved option to the Threads API
  scripts/render_visual.py      template card → PNG (Playwright, Chrome fallback)
  scripts/render_html.py        agent-written HTML/SVG → PNG, with safety checks
  scripts/foto.py               find/download free-license real photos (Commons, Openverse)
  scripts/ragam.py              visual style memory (ragam.json) so images don't look alike
  scripts/contoh.py             add / list / remove style examples
  scripts/post_instagram.py     posts to Instagram: one image (short rubric) or a carousel (long rubric)
  templates/carousel.html       1080×1350 Instagram slide (sampul / isi / penutup / gambar)
  scripts/sapa.py               07:00 WhatsApp greeting to every number in WHATSAPP_ALLOWED_USERS
  scripts/telegram.py           Berita AI draft previews + Setuju/Revisi/Buang reply keyboard via the Bot API
  scripts/laporan.py            weekly report: Threads Insights + Instagram block, SQLite, plan commands
  scripts/laporan_ig.py         Instagram performance (8-week patterns) + next week's content plan
  scripts/repurpose.py          article / YouTube video → thread, IG carousel (rp1), Reels script, newsletter
pasang.sh                       installs/updates the skill on the host, filling in the owner's number
cron-setup.sh                   registers the Hermes cron jobs (WIB; currently 9)
tests/                          pytest + Hypothesis suite (run on a dev machine, not the host)
AGENTS-tambahan.md              "threads" trigger rule; pasang.sh puts it in ~/.hermes/SOUL.md
env.example                     variables for ~/.hermes/.env
contoh-visual/                  sample renders (reference only, not used at runtime)
```

**Deploy**: `.github/workflows/deploy.yml` on push to `main` (paths
`skills/**`, `pasang.sh`, `AGENTS-tambahan.md`) or by hand. It runs on a
**self-hosted runner on the Hermes host** (labels `[self-hosted,
contabo-2-hermes]`, registered as the user that owns `~/.hermes` — the same
pattern as the Contabo runners in lantip and nasir.id): syntax-check the
scripts, `bash pasang.sh`, `chmod +x` the scripts, `hermes gateway restart`.
`pasang.sh` replaces only `~/.hermes/skills/konten-threads` (so files
deleted from the repo do not linger) and keeps its
`referensi/contoh-postingan.md`: the owner's saved style examples exist
only on the host and must survive every deploy. **Don't empty
`~/.hermes/skills/`** (the OpenClaw-era deploy did): Hermes keeps its own
bundled skills there. The restart runs without `--yes` on purpose: with no
TTY, Hermes refuses to restart while a chat turn or cron job is in flight,
so the step fails (re-run later) instead of cutting a post in half. Cron
jobs are not touched; `cron-setup.sh` stays a one-time manual step.

**Image cleanup**: `.github/workflows/hapus-gambar.yml`, a GitHub schedule
(`0 16 * * *` UTC = 23:00 WIB, plus manual dispatch) on the same runner,
deletes everything in `~/.hermes/konten-threads/gambar/`
(PNGs and `.akun` sidecars), after listing them (mtime, size, name) in the
log and the run summary. It is deliberately not a Hermes cron job.
23:00 WIB sits between the last post (Instagram 19:00) and the first
"Threads buat" (09:00); images are not needed after posting (they are uploaded to imgbb).
A manual proposal for a later date whose image was rendered earlier loses
it and must be re-rendered.

Nothing here is a service or a build: `pasang.sh` copies the skill folder
onto the Hermes host (Linux, `~/.hermes`, or `$HERMES_HOME`) and the agent
runs the scripts there. It keeps the host's `referensi/contoh-postingan.md`
(the owner adds examples to it from WhatsApp, so the repo copy is only the
seed), fills `{{PEMILIK}}`, `{{PEMILIK_WA}}` (the number without `+`, for
`hermes send --to whatsapp:<n>@s.whatsapp.net`) and `{{TELEGRAM}}`, and
replaces its own marked block in `~/.hermes/SOUL.md` (Hermes's always-loaded
identity file; it has no global AGENTS.md), so it is safe to re-run after
every update.

## How it works

**Modes** (SKILL.md; Mode 7 = Instagram, see "Instagram" below; Mode 8 =
morning greeting, see "Greeting"; Mode 9 = Berita AI drafts reviewed in
Telegram, see "Berita AI pipeline"; Mode 10 = repurpose, see "Repurpose"):
1. **Proposals** — only for owner requests ("buatkan konten …") and manual
   slots: research on the account's theme, 2 options, visuals, `antrian
   simpan`, each option to WhatsApp, wait for `OK`. Scheduled slots of both
   accounts have **no proposals** — see mode 6. `bisnis` (@lantip.ai.id,
   technology; business only as the business side of tech) has Threads
   slots `jam08` … `jam20` every 2 h, **one rubric per slot** (on Threads
   only while it is active; today two of them, `jam08` and `jam16`, feed Instagram, see
   "Instagram"); `utama` (@nasir19noor,
   personal & general knowledge) posts 5 daily slots `u09` `u1230` `u15`
   `u17` `u1930` plus one weekly slot per day (`usen` Mon 10:30, `usel`
   Tue 10:30, `urab` Wed 10:30, `ukam` Thu 10:20, `ujum` Fri 09:40, `usab`
   Sat 09:23, `umin` Sun 09:47 — odd minutes are the owner's choice).
   Weekly slots carry a cron day in `antrian.HARI` (0 = Sunday);
   `slot_aktif()` hides them from `status` on other days and `simpan`
   refuses them off-day. Schedules, themes and rubrics live in
   `antrian.JADWAL` / `HARI` / `TEMA` / `RUBRIK` (`antrian jadwal` prints
   them). README's *Jadwal Instagram @lantip.ai.id* and *Jadwal Threads
   gabungan kedua akun* tables mirror `JADWAL_IG` and these by hand
   (post time, day, rubric, format, creation time) — update it in the same
   change as any schedule or rubric edit. `RUBRIK[slot]` holds `nama`, `format` (panjang = 4–7-post
   thread, pendek = one post; `SLOT_PANJANG` is derived from it), `visual`
   (`bebas` / `foto` / `foto-tokoh` / `ilustrasi` / `tanpa`), `wajib`,
   `ingat` (days of topic memory) and optional `boleh_pendek` (a long slot
   may be saved as one post when there is little material — the owner's
   rule for utama; a 1-post option with no `format` is inferred pendek). bisnis: jam08 Deep Dive (long), jam10 Kisah Fiktif
   (long), jam12 Fun Fact (photo bg), jam14 Kutipan Tokoh (figure photo bg),
   jam16 Kisah Nyata (long, photo), jam18 Tips & Trik (photo if relevant),
   jam20 Berita (no image, news URL). `antrian simpan` enforces `wajib`:
   `fiktif` = post 1 contains "fiktif" (the disclosure), `tautan` = post 1
   has a URL, `sumber` = a source URL, `polling` = 2–4 options ≤ 25 chars
   (`polling` on any other rubric is rejected); visual `tanpa` rejects `gambar`, and
   a scheduled slot's format must match. Every scheduled slot (both
   accounts) is also checked against `antrian.DALIL` — the owner wants no
   Qur'an verses or hadith: HR. + a collector's name, QS. + surah/verse
   numbers, ﷺ, Rasulullah, sabda, firman, hadis, ayat, surah. "HR Tech" and
   "QS Rankings" deliberately pass. `antrian rubrik --slot S` prints
   the rubric plus that slot's topics for `ingat` days and today's other
   slots — Mode 6 reads it first.
2. **Owner replies** — `OK n`, `revisi n: …`, `ganti topik`, `skip`,
   `status`, `contoh: …`, free requests ("buatkan konten …", "analisa …").
3. **Posting** (Threads; no jobs while both accounts are in `NONAKTIF`) —
   one cron per slot (bisnis every 2 h 08.00–20.00, utama
   per `JADWAL`/`HARI`): `jalankan post_threads --slot <slot>`; posts
   only an approved option (auto slots are approved on save). Before it
   goes live the owner can `skip 14`, `revisi 14 1: …`, `ganti topik 14`
   (utama uses the slot name: `u1230`, `ujum`, …; a bare `12` is always
   bisnis). A text-only first post gets `poll_attachment` from the
   option's `polling` (option_a…d, JSON string), otherwise
   `link_attachment` from its first URL.
4. **Manual trigger** — a message starting with `threads` from the owner: a
   one-message wizard (topic, format, image, when), 2 options in slot
   `manualN`, posted immediately or by a one-shot cron (`hermes cron create "<YYYY-MM-DDTHH:MM:00>" … --timezone Asia/Jakarta`: an offset-less timestamp is read in that zone, so WIB is written as is).
   With no Threads account active the agent replies so and offers
   `post_instagram --dari <slot>` for today's saved content.
5. **Weekly performance report + content plan** — cron Sunday 21.00 WIB, or
   `threads laporan [@akun]`: `jalankan laporan buat` prints one block per
   Threads-active account (agent adds 3 suggestions, `laporan saran`) and one
   Instagram block per IG account (stats, 8-week patterns, then an
   `[untuk agen]` line naming next week's ISO label, dates and slots). For
   each Instagram block the agent writes next week's plan as JSON and saves
   it with `laporan rencana-simpan` (validated), then sends report + plan to
   Telegram. Mode 6 and Mode 9 read the day's entry with `laporan rencana
   --tanggal D --slot S`. Today there is no Threads block.
6. **Auto-post** (accounts in `antrian.OTOMATIS` — both) — cron "Threads
   buat <slot>" 60 min before a long-thread slot and 30 min before a short
   one (`antrian.jam_buat`): read `antrian rubrik`, research,
   write **one** option, render a visual, `antrian simpan` — which, for an
   auto slot, requires exactly one option and stores it already
   `disetujui` (`otomatis: true`; `ganti` keeps it approved). No WhatsApp
   proposal; "Threads posting <slot>" posts it and sends the link (for an
   IG-only slot, "Threads instagram <ig slot>" posts it to Instagram at the
   IG time, and the content is written for Instagram: no Threads wording, no
   "utas" call to action). Stricter
   content rules apply (SKILL.md Mode 6), since nobody reviews before it
   goes live.

**Cron** (`cron-setup.sh`): **10 jobs** (was 9, 6, 5, 11, 17): 2 "Threads buat <source
slot>" (`jam08` 09:00, `jam16` 18:00), "Threads berita AI" (08:00, Mode 9, drafts
`ai1`+`ai2`), 5 "Threads instagram <ig slot>" (`ig10` 10:00, `ig12` 12:00, `ig15`
15:00, `ig17` 17:00, `ig19` 19:00), the weekly report, and "Threads sapa pagi" (07:00, see
"Greeting"). Names keep the
`Threads ` prefix so `reset` removes jobs from every older version.
`N_JOB = N_SLOT*2 + N_IG_BUAT + N_TINJAU + N_IG + 2` (report + greeting; 2 without IG env;
`N_TINJAU` = 1 when `antrian cron-tinjau` prints a line and that account has IG env).

`antrian.NONAKTIF = {"utama", "bisnis"}` means "disabled on Threads" (both
accounts were disabled permanently by Threads): `cron-tabel` skips their
slots (it prints nothing now, and `cron-setup.sh` accepts that), `status`
hides their Threads slots that have no content, `post_threads` exits 2
("nonaktif di Threads") for any of their slots, saved or not, before any
API call, `daftar_akun()` leaves them out of the Threads report, and
`simpan` refuses them unless the slot is IG-only (below). Manual slots
default to `antrian.AKUN_MANUAL`, which is now `None`, so a manual `simpan`
exits with "Tidak ada akun Threads aktif". JADWAL/RUBRIK/TEMA/OTOMATIS are
unchanged, so re-enabling = remove the account from `NONAKTIF` + deploy with
reset_cron (only `bisnis`: 22 jobs = 7 buat + 7 posting + 2 instagram
cross-posts + berita AI + 3 review-slot instagram + report + greeting; both: 46 —
`ai1`/`ai2`/`rp1` stay Instagram-only either way). Threads slots, times, days and formats come from `python3
skills/konten-threads/scripts/antrian.py cron-tabel` (one line per slot:
akun slot menit_buat jam_buat menit_posting jam_posting hari format;
hari `*` or 0–6) and Instagram slots from `antrian.py cron-ig` (8 columns:
`akun ig_slot dari menit jam menit_buat jam_buat format`, e.g.
`bisnis ig10 jam08 0 10 0 9 panjang`; `- -` for the create time when the
source account is active on Threads, i.e. a cross-post whose create job
comes from `cron-tabel`). Both are read **before** any reset deletes jobs;
the script aborts on any non-empty line without 8 fields, and the job count is derived. Changing a
slot's format moves its "buat" time, so it needs a cron reset. `bash cron-setup.sh reset` removes every job whose
name starts with `Threads ` (`hermes cron list` has no JSON output, so ids
come from `${HERMES_HOME:-~/.hermes}/cron/jobs.json` — `{"jobs": [{id, name,
…}]}`, a bare array also accepted, missing file = no jobs, anything else
aborts rather than risk duplicates — then `hermes cron remove <id>`) and
registers the set again with `hermes cron create "<cron>" "<prompt>" --name
… --timezone Asia/Jakarta --skill konten-threads --deliver
telegram:$THREADS_TELEGRAM` (the greeting job without `--skill`); other
Hermes jobs are left alone. Hermes runs cron inside the gateway, so the
gateway must be running. The deploy workflow runs it only
on a manual dispatch with `reset_cron` ticked; a push never touches cron.
Without `reset` the script only adds, so re-running it duplicates jobs.

**Reports** (`laporan.py`, stdlib only — `sqlite3`): Threads Insights
(`/{user}/threads` since/until, `/{media}/insights` views/likes/replies/
reposts/quotes/shares, `/{user}/threads_insights` followers_count). Needs
the token permission `threads_manage_insights`. Data lives in
`$KONTEN_DATA_DIR/../laporan/` (outside `skills/`, so deploys never wipe
it): `laporan.db` with tables `postingan`, `metrik` (one row per post per
fetch, latest wins), `follower` (snapshots), `laporan` (summary JSON +
`saran`); plus `<akun>/<YYYY-Www>.json|.md` and a generated
`pelajaran.md`. Week = Monday 00.00 WIB to now; last week is re-fetched
for final numbers. The Instagram block is independent of the Threads list:
`cmd_buat` takes every `antrian.JADWAL` account with IG env (`punya_ig`, or
`--akun`) and appends `=== Instagram … ===` from `laporan_ig.buat` (see
"Instagram performance" below). With no Threads account and no IG account
it prints "Tidak ada yang dilaporkan…" and exits 0; it exits 1 only when
every attempted account (Threads + Instagram) failed. The "Waktu" pattern buckets posts by nearest hour
(`waktu_bagian`); scheduled slots are on the hour, so slots compare directly. Follower growth
= now minus the latest snapshot at least 6 days old, so the first report is only a baseline. Category /
format / visual / slot come from the queue (`media_ids[0]` of posted
slots); visual type is inferred (`desain/<stem>.html` = free design,
`gambar/` = template). A thread's numbers are its first post's. Mode 1
reads `laporan ringkas --akun` before choosing topics. JSON + SQLite for
now; PostgreSQL is planned later, so keep the SQL portable (nothing
SQLite-only beyond `INSERT OR REPLACE` / `ON CONFLICT`).

**Instagram performance** (`laporan_ig.py`, stdlib; imported lazily by
`laporan.py`, which owns the schema — keep SQL portable). Posts come from the
queue, not the IG media list: every slot whose `ig.status` is `terposting`
with a `media_id` (time = `ig.diposting`, else the slot's IG time), so manual
app posts are not counted. Tables: `ig_postingan` (slot, rubrik = RUBRIK
nama, kategori, topik, format, visual via `laporan.jenis_visual`, slide,
permalink), `ig_metrik` (one row per post per fetch, latest wins: reach,
likes, comments, saved, shares; a post whose insights fail gets no row and is
reported as "belum punya data insight"), `ig_follower` (snapshots; growth =
now minus the latest snapshot ≥ 6 days old), `ig_laporan` (summary JSON per
week), `ig_rencana` (plan JSON per **target** week). Each run fetches this and
last week (final numbers) and computes patterns over `MINGGU_POLA` = 8 weeks
(2–4 posts/week make one week meaningless): groups by rubrik, kategori, jam
(`waktu_bagian`), hari, visual → (avg reach, interactions/reach, n), sorted by
avg reach; < 6 posts adds a "data masih sedikit" line. Interactions = likes +
comments + saved + shares. Plan JSON = `{"fokus", "slot": [{"tanggal",
"slot", "topik", "alasan"?}], "catatan"?: [str]}`; `validasi_rencana` requires
fokus, dates inside the target ISO week, slots that are IG sources of that
account (`slot_akun`), non-empty topik, one entry per (tanggal, slot).
`rencana-simpan` defaults `--minggu` to the week after now and replaces any
earlier plan for that week; `rencana` looks up the plan of the date's ISO
week. The plan cannot move posting times (`JADWAL_IG` stays the source);
time suggestions go to `catatan` for the owner. Files:
`laporan/<akun>/ig-<week>.json|.md`, `rencana-<week>.md`; `pelajaran.md` /
`laporan ringkas` include an Instagram section (8-week patterns, last 4
weeks, current plan). `post_instagram.laporan` (the old live-only block) is
gone.

**Queue** (`antrian.py`): one JSON file per WIB date in
`$KONTEN_DATA_DIR` (default `~/.hermes/konten-threads/antrian/`).
Each slot: `status` ∈ `menunggu → disetujui → memposting → terposting`
(or `dilewati`, or `gagal`),
`disetujui` = 1-based option number, `opsi` = list of
`{topik, kategori, tag, posts[], gambar, sumber[], format?}`. A revision of
the approved option drops the approval. `simpan` validates every post
against the **500-character Threads limit** (counted as Threads counts —
see `panjang_threads`). Every read-modify-write of a day file runs under
`antrian.kunci(tanggal)` (`fcntl.flock` on `.<tanggal>.lock`; no-op on
Windows), so concurrent cron jobs don't clobber each other.

**No double posts** (SKILL 1.18.0): a long thread takes 1–3 min to post, and
the slot used to become `terposting` only at the end, so a second run in that
window (the agent re-running a command the platform had backgrounded, or a
duplicated "Threads posting" cron job) posted the whole thread again.
`post_threads` now calls `antrian.klaim_posting` first, which flips
`disetujui → memposting` under the lock; any other run sees `memposting` and
exits 2. Media ids are saved after each post. A failure before any publish
request was sent reverts to `disetujui` (safe to retry); after one was sent
it becomes `gagal` with `galat`, and is never retried automatically — the
owner checks Threads and re-approves with `setujui`. `simpan`/`ganti` refuse
`memposting`/`gagal`; `setujui`/`skip` refuse a live `memposting` but accept
one older than `MACET_MENIT` (15) as stale.

**Posting** (`post_threads.py`, stdlib only): the image is uploaded to
**imgbb** (Threads must fetch it from a public URL), each post becomes a
container (`IMAGE` for the first post when there is an image, `TEXT`
otherwise, `reply_to_id` chaining a thread, the topic tag on the first post
only; each post replies to the one before, 4 s apart), waits for
`FINISHED`, publishes, then records `terposting` with the first post's
permalink and every media id. Exit codes matter to the cron prompts: **0** posted, **2** not
approved / already posted / skipped, **1** error. `--dry-run` simulates,
`--cek` checks the token and prints the user id, `--refresh-token` extends
the 60-day long-lived token.

**Rendering**: `render_visual.py` fills `templates/visual.html`: 7 layouts
(kartu, poster, split, catatan, gelap, bingkai, majalah), 7 font pairings and
3 palette variants per `kategori`; `*accent*` in titles, `--poin` list,
`--angka` big stat, `--gaya kutipan`. Layout, font and palette default to
`auto` = least recently used, recorded in `ragam.json` (next to the queue
folder) by `ragam.py`. `render_html.py` renders an agent-written HTML file,
**rejects external resources** except Google Fonts (and local files other
than photos fetched by `foto.py`, whose `kredit` text must appear in the
design — see *Real photos*), warns when content
overflows 1080×1350, and records the art direction (`--arah`) so the next
free design picks another (`jalankan ragam --saran`). Both try Playwright
first, then a system Chrome/Chromium/Edge (Linux, macOS, Windows paths).
Goal: no two consecutive visuals look alike — don't hard-code a single look.

**Watermark** = the posting account's handle. `render_visual` and
`render_html` require `--slot` (account from `antrian.AKUN_SLOT`) or
`--akun <name|@handle>`; the handle comes from `antrian.handle_akun`
(`THREADS_HANDLE[_AKUN]`, falling back to `HANDLE_BAWAAN`). `render_html`
rejects a design missing that handle or containing another account's. Both
write `<png>.akun` with the handle, and `antrian simpan` refuses an image
whose `.akun` names a different account (images without one, e.g. the
owner's photos, pass).

**Real photos** (SKILL 1.14.0): for a concrete subject (a dish, a public
figure, a place) the agent tries a real photo first. `foto.py cari <kata>`
searches Wikimedia Commons and Openverse; `foto.py ambil <commons:File:…|
openverse:<id>>` re-reads the license **from the source API** (never from
the agent), accepts only CC0 / public domain / CC BY / CC BY-SA (NC and ND
rejected: images get text and the bisnis account is commercial-ish), checks
the bytes are JPG/PNG/WebP (≤ 20 MB), and saves to `<gambar>/foto/` with
`<file>.sumber.json` (`kredit`, `halaman`, …). Folder from
`KONTEN_GAMBAR_DIR`, default `~/.hermes/konten-threads/gambar`,
so the daily `hapus-gambar` workflow clears photos too. The photo is used
only in a free design (`render_html`), which checks every `file:`/absolute
reference sits in that folder with a sidecar and that the `kredit` text is
visible (tags stripped, case- and whitespace-insensitive). People: public
figures only, neutral context, no children; no photos from news sites,
Instagram, Google Images or restaurant sites.

**Accounts**: several Threads accounts, one approver (the owner), one voice.
`utama` uses `THREADS_USER_ID` / `THREADS_ACCESS_TOKEN` / `THREADS_HANDLE`;
another account `x` uses the same names suffixed `_X`
(`post_threads.nama_env`; `antrian.muat_env` is the one `.env` loader,
`post_threads` reuses it). Each scheduled slot belongs to one account
(`antrian.AKUN_SLOT`, built from `JADWAL`; the old `THREADS_AKUN_JADWAL`
is ignored). `antrian simpan` fills it in for scheduled slots and refuses any other;
manual slots default to `antrian.AKUN_MANUAL` (`utama`, else the first active
account, else `None` = refused), or `--akun` (`threads @bisnis …`). Each slot
stores its `akun`, and `post_threads --slot` posts to that account, so a
one-shot cron needs no account argument. `--daftar-akun` lists accounts
from the env (names and handles only); `--cek` / `--refresh-token` take
`--akun`. Proposals must name the target handle.

**Instagram** (`post_instagram.py`, SKILL.md Mode 7). `antrian.JADWAL_IG`
maps IG slots to a source slot and an IG time:

| IG slot | Time (WIB) | Source | Rubric | Shape | Create job |
|---|---|---|---|---|---|
| `ig10` | 10:00 | `jam08` | Deep Dive | panjang, carousel | 09:00 |
| `ig19` | 19:00 | `jam16` | Kisah Nyata | panjang, carousel | 18:00 |

`jam10` (Kisah Fiktif), `jam12` (Fun Fact), `jam14` (Kutipan Tokoh), `jam18`
(Tips & Trik) and `jam20` (Berita) are not produced or published. Single-image
support for `pendek` rubrics stays in `post_instagram.py` for future use. An import-time
check requires every `dari` to be a distinct key of `SLOT`. **Content is
keyed by the source slot** (`jam08`, `jam16`), so `RUBRIK[slot]`, validation,
`antrian rubrik` topic memory, the `ig` block and `post_instagram --dari
<slot>` work unchanged; the IG slot name only lives in `JADWAL_IG`.
Helpers (functions, so tests can patch `NONAKTIF`/`JADWAL_IG`):
`ig_dari(slot)` → IG slot or `None`; `slot_ig_saja(slot)` = scheduled slot
whose account is in `NONAKTIF` and that feeds an IG slot; `jam_tayang(slot)`
= IG time for IG-only slots, else the Threads time; `jam_buat` subtracts
60/30 min from `jam_tayang`; `ig_terkunci(s)` = `ig.status` in
`memposting`/`terposting`/`gagal`. `AKUN_IG` (account of the first
`JADWAL_IG` source, `bisnis`) is the default `--akun` of `post_instagram`.

Two cases:
- **IG-only** (source account in `NONAKTIF`, both today): "Threads buat
  <source>" saves the content as `disetujui` (`bisnis` is in `OTOMATIS`);
  `antrian rubrik` shows `Tayang: Instagram HH:MM WIB (igNN), tidak ke
  Threads` so Mode 6 writes for Instagram; `klaim_ig` requires `disetujui`;
  `post_instagram` exits 2 with "belum punya konten disetujui (status …)"
  before any API call otherwise. The slot `status` never becomes
  `terposting` (that means "live on Threads"); Instagram state is only
  `ig.status`. `status` lists these slots at their IG time
  (`- jam08 (10:00 WIB, Instagram ig10): …`), `jadwal` prints `bisnis
  (@lantip.ai.id): Threads NONAKTIF; Instagram:` plus one line per IG slot,
  and `riwayat` counts `ig.status == terposting` as posted.
- **Cross-post** (source account active on Threads): unchanged; requires
  the source slot `terposting`, no create job of its own.

`simpan`, `ganti` and `skip` refuse a slot where `ig_terkunci`. Slides are
rendered with Playwright straight to JPEG 1080×1350 (Instagram rejects PNG;
no Pillow dependency). `susun_slide(o, slot, handle, threads_aktif)`:
`pendek` = exactly one slide (the image, or one text card with `geser=False`);
`panjang` = image cover if any (else post 1 as text cover), one slide per
post, a closing "follow" slide, max 10. When Threads is disabled for the
account the closing slide says "untuk konten teknologi setiap hari." with
footer label "Instagram", and `caption()` drops "Utas lengkapnya juga di
Threads": nothing on Instagram mentions Threads. Caption = post 1 (+ "Geser…"
for carousels) + sources + ≤5 hashtags (topic tag + `IG_HASHTAG[_AKUN]`),
≤2200 chars. `cron-setup.sh` registers a slot's create and instagram jobs
**only** when `IG_ACCESS_TOKEN[_AKUN]` and `IG_USER_ID[_AKUN]` exist in
`~/.hermes/.env`, otherwise it prints the missing names and skips both
(6 jobs with them, 2 without). Images go through imgbb
(`post_threads.unggah_gambar`), then an IMAGE container (single image) or
child containers → CAROUSEL container → `media_publish` on
`graph.facebook.com/v21.0` — the token comes from "API setup with Unified
login" (`EAA…`), which `graph.instagram.com` rejects. `antrian.klaim_ig`
sets `memposting` under the lock before anything is sent; a failure
before `media_publish` removes `ig` (retryable, exit 1), during/after sets
`gagal` with the error (never retried automatically; `antrian ig-ulang
--slot S` clears it). Slides are deleted after a successful post (kept on
dry-run/failure under `konten-threads/instagram/<date>_<slot>/`).

**Berita AI pipeline** (`antrian.BERITA_AI = ("ai1", "ai2")`, part of `TINJAU =
BERITA_AI + REPURPOSE`; `JAM_TINJAU = "08:00"`, `telegram.py`, SKILL.md Mode 9;
everything below about review slots also applies to `rp1`, except that `rp1` has
no create job: `cron-tinjau` lists only `BERITA_AI`). `ai1`/`ai2` are `bisnis` slots in
`JADWAL` (nominal times 12:00/15:00), rubric "Berita AI" (panjang carousel,
`sumber` required, 7-day topic memory), and sources of `JADWAL_IG` `ig12`/`ig15`
(an import-time check requires every `TINJAU` slot to be a `JADWAL_IG` source).
Rules: `slot_ig_saja` is true for them **regardless of `NONAKTIF`** (never
Threads: `cron-tabel` skips them, `post_threads.tolak_nonaktif` exits 2);
`slot_otomatis` is false, so `simpan` stores them `menunggu` and requires
exactly 1 option; `jam_buat` = `JAM_TINJAU`; `cron-ig` prints `- -` for their
create time and `antrian cron-tinjau` prints one line `akun menit jam
ai1,ai2` for the single "Threads berita AI" job. Approval reuses the queue:
Setuju = `setujui --opsi 1`, Buang = `skip`, Revisi = `ganti` (drops approval
back to `menunggu`). `post_instagram`/`klaim_ig` already refuse anything not
`disetujui`, so the 12:00/15:00 jobs post only approved drafts. `setujui`
refuses an `ig_terkunci` slot and, when `tayang_lewat(slot, tanggal)` (the IG
time already passed), prints a `TAYANG_LEWAT: … jalankan post_instagram
--dari aiN --tanggal …` line that tells the agent to post right away.
`telegram.py` (stdlib; renders with `post_instagram.susun_slide/caption/render`
into `instagram/<date>_<slot>/`, the same slides that will be posted) sends
via the Bot API with `TELEGRAM_BOT_TOKEN` (Hermes's own bot) to
`THREADS_TELEGRAM`: `sendMediaGroup` (or `sendPhoto` for 1 slide) + a caption
message per pending draft, then one message with a **ReplyKeyboardMarkup**
(`✅ Setuju aiN` / `✏️ Revisi aiN` / `🗑 Buang aiN`, one row per pending draft);
`telegram tombol` resends it or sends `remove_keyboard` when nothing is
pending. **Why a reply keyboard, not inline buttons:** a tap sends plain text
that Hermes's gateway receives like any owner message (routed by the
`AGENTS-tambahan.md` block in SOUL.md, which now also gets `{{TELEGRAM}}`
filled), whereas inline `callback_query` updates would go to Hermes's own
poller and never reach us; the script only sends and never calls
`getUpdates`, so it does not fight the gateway. Approval comes only from the
owner's Telegram chat; the agent must never approve a draft itself. Exit
codes: 0 sent, 2 nothing pending, 1 error (token never in error text).

**Repurpose** (`repurpose.py`, stdlib + optional `yt-dlp`; SKILL.md Mode 10;
triggered by the owner on WhatsApp or Telegram: "repurpose <url>"). `ambil <url>`
→ `cek_url` (http(s) only; host must not resolve to a private/loopback/
link-local/reserved address — simple SSRF guard), then YouTube (`POLA_YOUTUBE`)
via `yt_dlp` subtitles (manual before automatic, `id` then `en`, VTT →
`teks_vtt`), or an article via `unduh` (≤ 5 MB) + `teks_artikel` (an
`HTMLParser` that keeps p/h/li/blockquote/pre inside `<article>`, else `<main>`,
else `<body>`, skipping nav/aside/footer/script…; og:title first). `--judul` /
`--stdin` take the text from stdin instead (pages needing JS, videos without
captions — the agent reads them with its own tools). < 400 chars of text →
exit 1 asking for that fallback. Stored as
`$KONTEN_DATA_DIR/../repurpose/<YYYY-MM-DD-NN>/sumber.json`. `simpan <id>`
validates the four outputs (thread 3–10 posts ≤ 500 via `panjang_threads`;
carousel via `antrian.validasi_opsi(…, "rp1")`; Reels 15–90 s, ≥ 3 scenes with
waktu/visual/narasi; newsletter subject ≤ 90, preview ≤ 150, body ≥ 300; the
source URL must appear in the thread, `carousel.sumber`, the Reels caption and
the newsletter body; `DALIL` over everything), then saves the carousel into
the queue as slot `rp1` (`menunggu`, tagged `repurpose: <id>`) by calling
`antrian.cmd_simpan` in-process with stdin swapped (same rules, works with a
patched `antrian.DATA` in tests), and only then writes hasil.json, utas.md,
reels.md, newsletter.md. `kirim <id>` sends the thread and Reels script as text
(`telegram.kirim_teks`, split at 4096), the newsletter as a document
(`sendDocument`), and — only if `rp1` on that date is still `menunggu` and
belongs to this id — the carousel preview + keyboard via
`telegram.kirim_draf/kirim_tombol`. One `rp1` per day: a second request
replaces a pending draft; an `ig_terkunci` slot refuses. Only the carousel is
ever published; thread (Threads disabled), Reels script and newsletter are
deliverables for the owner. `laporan_ig.slot_akun` leaves `REPURPOSE` out, so
the weekly plan never schedules `rp1`.

**Greeting** (`sapa.py`, stdlib only, SKILL.md Mode 8). Cron "Threads sapa
pagi" (`0 7 * * *` Asia/Jakarta, no skill attached, delivered to
Telegram) tells the agent to run `jalankan sapa` once and reply
with its summary line. The script sends exactly `sapa.TEKS` = `[LANTIP]
Selamat pagi, ada yang bisa dibantu` to every number in
`WHATSAPP_ALLOWED_USERS`, `JEDA` = 2 s apart, via `hermes send --to
whatsapp:<digits>@s.whatsapp.net <text>` (argument list, no shell, 60 s
timeout; the WhatsApp bridge in the gateway must be up). The JID target form
comes from Hermes's WhatsApp docs; if Hermes rejects it, `sapa.kirim` is the
one place to change. Design decisions:
- **The script sends; the agent only runs it.** A model looping over numbers
  could skip, rephrase, or retry and double-send. Don't move sending into
  the prompt.
- **Allowlist = Hermes's `WHATSAPP_ALLOWED_USERS`** (comma-separated,
  country code, no `+`), from the process environment first, else the last
  `WHATSAPP_ALLOWED_USERS=` line of `${HERMES_HOME:-~/.hermes}/.env`
  (`sapa.ENV_FILE`); unset/empty = `[]`. Hermes has no config.yaml key for
  it, so there is no CLI call. `normalisasi` strips spaces, `-`, `.`, `()`, a
  `whatsapp:` prefix and `@s.whatsapp.net` suffix, turns `00` into `+`,
  prefixes bare `[1-9]` + 8–14 digits with `+`, and keeps only
  `^\+[0-9]{9,15}$`; `penerima` dedupes in
  first-seen order and counts skipped entries (`*`, `…@g.us`, junk). It is read
  every run, so changing recipients needs no cron reset.
- **Per-day log + lock**: `<KONTEN_DATA_DIR>/../sapa/YYYY-MM-DD.json`
  (`{"tanggal", "terkirim": {number: "HH:MM:SS"}}`), rewritten atomically
  after each successful send, under `kunci_hari` (`fcntl.flock` on
  `.YYYY-MM-DD.lock` for the whole run; no-op on Windows). A second run waits,
  then skips logged numbers; failed numbers are not logged, so a rerun retries
  only those. The log is host-only and outside `skills/`, so deploys keep it.
- **Masking**: output never contains a full number. `samarkan` keeps the last 4
  digits (`+62*******1234`); `samarkan_teks` masks any 9–15-digit run in
  error text from the CLI.
- **Exit**: 0 = done (also "nobody to greet" / "all already greeted"); 1 =
  allowlist unreadable, or sends were attempted and all failed. `--dry-run`
  prints masked recipients and the text, sends and writes nothing;
  `--tanggal` sets the log date (tests).
- **`Threads ` name prefix** although it is WhatsApp, so `cron-setup.sh reset`
  removes it with the rest. Adding the job required one deploy with
  **reset_cron**.
Replies from greeted numbers are ordinary chat; content commands stay
owner-only. Daily unsolicited messages risk WhatsApp spam reports or a ban
of the bot number, so the README tells the owner to keep the list small and
opted-in.

## Conventions and gotchas

- **Nothing is ever posted without the owner's explicit "OK".** The posting
  script enforces it (status must be `disetujui`); do not add a path around
  it.
- **Only the owner's number may approve, revise, skip or trigger content**
  (and, for Berita AI drafts, only the owner's Telegram chat `THREADS_TELEGRAM`).
  Other allowlisted numbers can chat with the bot but must be refused for
  content commands.
- **Channels.** WhatsApp is the owner's command channel (wizard,
  proposals, skip/revisi/OK, short replies); Telegram is where Berita AI
  drafts are reviewed (Setuju/Revisi/Buang, Mode 9). Every report — post links and
  errors (Threads and Instagram, scheduled or manual), the weekly report —
  goes to Telegram only: cron jobs use `--deliver
  telegram:$THREADS_TELEGRAM` (the owner's chat id with the Hermes Telegram
  bot, in `~/.hermes/.env`), and SKILL.md tells the agent to use `hermes
  send --to telegram:{{TELEGRAM}} "…"` outside cron. `pasang.sh`
  fills `{{TELEGRAM}}` like `{{PEMILIK}}`; both it and `cron-setup.sh` refuse
  to run without a valid `THREADS_TELEGRAM`. Changing channels needs a cron
  reset (existing jobs keep their old `--deliver`).
- **No phone numbers in the repo.** The owner's number is `THREADS_PEMILIK`
  in `~/.hermes/.env`; SKILL.md and AGENTS-tambahan.md say `{{PEMILIK}}`,
  which `pasang.sh` fills in on the host, and `cron-setup.sh` reads the
  variable itself. Write `{{PEMILIK}}` (or "pemilik") in anything new — never
  a real number. The same goes for tokens: the git remote is a plain HTTPS
  URL, credentials stay in the credential manager.
- **Run scripts through `scripts/jalankan`**, never `python3 x.py`
  directly: it picks the venv (`KONTEN_VENV`, default
  `$HOME/projects/threads/venv`) where Playwright lives. Only the
  renderers need packages (Playwright), plus optional `yt-dlp` for YouTube
  in `repurpose`; everything else is the Python standard library — keep it
  that way.
- **Secrets live only in `~/.hermes/.env`** on the host
  (`THREADS_PEMILIK`, `THREADS_TELEGRAM`, `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN`,
  `IMGBB_API_KEY`, optional `KONTEN_VENV`, `THREADS_HANDLE`). `post_threads.py` reads that file
  itself. Never commit a real token; `env.example` holds empty names only.
- **Times are WIB (Asia/Jakarta).** Cron jobs, recurring and one-shot, use
  `--timezone Asia/Jakarta`, so one-shot timestamps are written in WIB. Queue dates are WIB dates.
- **Facts need sources**: every option carries `sumber` URLs; the agent
  must not invent facts, numbers or quotes. No SARA, partisan politics,
  hoaxes, or other people's personal data. Real people in visuals: only
  public figures via `foto.py` (free license, credit shown), never private
  people or children.
- **No fictional anecdotes** (both accounts, since SKILL 1.13.0): never
  invent first-person events ("tadi sore saya beli mendoan…", "anak saya
  tadi…"). Opinions are fine; personal stories only if the owner told them.
- **Voice**: the agent reads `contoh-postingan.md` (the owner's own posts)
  before `gaya-bahasa.md` and imitates style, never content. First person
  "saya", no emoji or hashtags in posts.
- `contoh.py` rewrites `contoh-postingan.md` in place, splitting on `---`
  lines; keep that separator format if you edit the file by hand.

## Testing

`tests/` holds a pytest + Hypothesis suite (`pip install -r
tests/requirements-dev.txt`, then `pytest tests`; on Windows `py -m pytest
tests`). `tests/conftest.py` puts `skills/konten-threads/scripts` on
`sys.path`, points `KONTEN_DATA_DIR` at a temp folder before importing
`antrian`, and stubs `post_threads.http`, `post_threads.unggah_gambar`,
`post_instagram.get`/`post`/`render`, so nothing reaches the network.
Hypothesis tests use their own `tempfile.TemporaryDirectory()` per example.
It runs on a dev machine; CI (the deploy workflow) only runs `py_compile`
and `bash -n`. Add tests there for any behaviour change.

`post_instagram.py --dari <slot> --dry-run` renders the slides and prints the
caption without uploading (needs Playwright; point `KONTEN_DATA_DIR` at a
temp queue with a `disetujui` IG-only slot, or a `terposting` cross-post
slot). On the host after deploy: `jalankan post_instagram --dari jam08
--dry-run` and `jalankan antrian jadwal`.

`laporan.py` calls the live API; to test it offline, replace
`post_threads.http` with a fake returning Graph-shaped JSON (see
`laporan.insight_postingan` / `daftar_postingan`) and point
`KONTEN_DATA_DIR` and `HOME` at a temp folder.

Other safe checks that touch nothing live:

```bash
cd skills/konten-threads/scripts
KONTEN_DATA_DIR=/tmp/antrian ./jalankan antrian simpan --slot jam08 < opsi.json   # IG-only: saved disetujui
KONTEN_DATA_DIR=/tmp/antrian ./jalankan antrian status
KONTEN_DATA_DIR=/tmp/antrian ./jalankan post_instagram --dari jam08 --dry-run
KONTEN_DATA_DIR=/tmp/antrian ./jalankan post_threads --slot jam08 --dry-run      # exits 2: nonaktif di Threads
./jalankan render_visual --kategori lokal --judul "Uji *visual*" --isi "Tes" --out /tmp/uji.png
./jalankan sapa --dry-run      # on the host: masked recipients + text, sends and logs nothing
KONTEN_DATA_DIR=/tmp/antrian ./jalankan telegram draf --dry-run   # renders pending ai1/ai2 drafts, sends nothing
KONTEN_DATA_DIR=/tmp/antrian ./jalankan repurpose kirim <id> --dry-run  # prints thread/Reels/newsletter + carousel
```

`post_threads` without `--dry-run`, `sapa` / `telegram` / `repurpose kirim` without `--dry-run`, and anything with `hermes send` or `hermes cron create`, acts on the real account and real WhatsApp
numbers — do not run those to test.
