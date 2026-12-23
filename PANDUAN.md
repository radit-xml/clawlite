# Panduan ClawLite

Panduan resmi cara pakai ClawLite. AI membaca bab yang relevan lewat tool read_guide.

Urutan buat pemula: Mulai dan jalanin -> Ganti model dan API key -> Dashboard -> Layar chat -> Izin dan /auto.

## Mulai dan jalanin (pasang pertama kali)
Termux, cukup satu perintah:
`curl -fsSL https://raw.githubusercontent.com/radit-xml/clawlite/main/install.sh | bash`
Installer mengurus izin penyimpanan, paket (git, python, python-pip), unduhan, lalu menjalankan ClawLite di
/storage/emulated/0/ClawLite. Menjalankan ulang perintah yang sama akan memperbarui ClawLite.

Sesudah terpasang: `cd /storage/emulated/0/ClawLite && python clawlite.py`.
Setup pertama: pilih provider, isi API key, pilih model, pilih fitur.

Panel Pterodactyl (egg Python): upload semua file, startup file `start.py`. Di panel yang jalan mode Gateway.

Urutan layar: setup -> dashboard -> chat.

## Folder dan file
- Workspace: semua hasil kerja AI.
- Shared File: taruh file atau ZIP yang mau dianalisis. AI cuma bisa baca. ZIP otomatis diekstrak ke Workspace/unzipped.
- Sessions: riwayat obrolan.
- Skills dan Plugins: yang terpasang.
- Preference: profil dan ingatan jangka panjang.
- RAHASIA, jangan dibagikan: config.json (API key) dan telegram.json (token bot).

## Dashboard (pilih dan hapus sesi)
- Isinya: token dan biaya hari ini / bulan ini, grafik harian, daftar sesi, pemakaian context.
- Panah atas/bawah pilih, Enter buka, n sesi baru, g gateway, s setup, q keluar.
- Hapus sesi: pilih sesinya, tekan d (atau ketuk "hapus"). Ada konfirmasi, pilihan awalnya Batal. Yang kehapus
  cuma riwayat chat, file di Workspace aman.
- /dashboard buat balik ke dashboard dari chat.

## Layar chat (tampilan dan tombol)
| Mau apa | Caranya |
|---|---|
| Kirim pesan | Enter |
| Baris baru | Alt+Enter atau Ctrl+J |
| Stop AI | Esc 3x (jeda maksimal 3 detik) atau Ctrl+C |
| Gulir | geser layar / scroll mouse, PageUp / PageDown; End ke paling bawah |
| Buka thinking atau tool yang diringkas | tap barisnya, atau Ctrl+O |
| Daftar perintah | ketik / |
| Nunjuk file | ketik @ |
| Cari ketikan lama | Ctrl+R |
| Salin jawaban terakhir | /copy |
| Lihat kode atau output panjang | /logs |

- Kepala (kepiting dan nama model) tetap di atas, kotak ketik tetap di bawah, yang digulir cuma isi chat.
- Esc yang cuma nutup panel atau popup tidak dihitung buat stop. Ketuk tombol [Esc 3x stop] juga butuh 3x.
- Durasi ditulis seperti 45s, 2m 5s, 1h 3m 23s.
- "ctx" di bawah: perkiraan isi context, diperbarui selama AI kerja.
- Susah seleksi teks karena mouse: jalankan `CLAWLITE_NO_MOUSE=1 python clawlite.py`.

## Daftar perintah
Sesi:
- /new sesi baru. /sessions daftar. /resume N lanjutin. /clear hapus obrolan.
- /context dan /compact urusan riwayat.

Model dan AI:
- /model ganti model. /api ganti atau tambah provider. /key ganti API key.
- /effort atur think effort. /ultradeep-agent on atau off.
- /thinking tampil atau sembunyikan thinking. /verbose output lengkap.
- /btw pertanyaan: tanya sampingan tanpa ganggu kerjaan.
- /btw saat agent lagi kerja: muncul pilihan "Kirim ke sesi utama" atau "Tanya aja". Kirim ke sesi utama = isi /btw
  jadi masukan tambahan yang dibaca agent setelah langkah yang sedang jalan, tanpa menghentikannya. Di chat tampil
  "+ Masukan: ...". Contoh: /btw nanti modul A harus pakai template C. Kalau kerjaan keburu selesai, dikirim sebagai
  pesan biasa. Kalau agent di-stop sebelum masukan terbaca, teksnya balik ke kolom ketik.

File dan data:
- /files Shared File. /tasks tugas. /memory ingatan. /pref profil. /undo batalkan perubahan file terakhir.
- /copy salin jawaban. /logs log tool.

Izin dan tambahan:
- /auto on, off, all.
- /skills, /plugins: lihat atau hapus. /github token GitHub. /tavily key pencarian.
- /harga input output: harga per 1 juta token buat perkiraan biaya.

Lainnya: /help, /gateway, /setup, /dashboard, /exit.

## Ganti model, provider, dan API key
- /model: pilih model dari provider aktif (ketik buat nyaring). /model nama-model ganti langsung.
- /api: pindah provider, atau tambah server custom format OpenAI (isi base URL dan key).
- /key: ganti API key provider aktif. Key cuma diketik di terminal, jangan dikirim ke chat.
- Di Telegram: /model list, /model nama, /api nama (provider yang key-nya sudah ada).

## Think effort
- /effort low, medium, high, atau max. Bawaan: medium. Makin tinggi makin teliti, lama, dan boros token.
- Model atau server menolak: ClawLite turunin atau lepas setting itu dan ngasih tau.
- Sebagian server diam-diam mengabaikannya, itu tidak bisa dideteksi.
- DeepSeek menganggap medium sama dengan high.

## Mode UltraDeep
- Nyalain: /ultradeep-agent on (Telegram: /ultradeep_agent on). Ada peringatan dan konfirmasi dulu.
- Yang dilakukan AI: effort max, menilai skala proyek, pakai subagent sesuai kebutuhan tanpa minta izin, riset
  beberapa sumber, dan memeriksa ulang hasil.
- Token dan biaya bisa jauh lebih besar.
- Matikan: /ultradeep-agent off. Otomatis mati kalau ClawLite dijalankan ulang.
- Cuma Owner. Grup yang belum terverifikasi tidak bisa.

## Izin dan /auto
| Mode | Simpan file | Command shell |
|---|---|---|
| off | tanya dulu | tanya dulu |
| on | langsung | tanya dulu |
| all | langsung | langsung |

- /auto all menampilkan peringatan dulu. Semua permintaan izin otomatis disetujui.
- Yang tetap ditanya: pertanyaan AI, subagent di mode biasa, dan pasang skill.

## Skill (pasang dan pakai)
- Pasang: suruh AI, contoh "pasang skill dari https://github.com/user/repo". Bisa juga dari ZIP di Shared File.
- Pakai: /nama-skill perintah kamu. AI juga membaca skill yang cocok dengan sendirinya.
- Lihat: /skills. Hapus: /skills hapus nama.
- Skill yang butuh program tambahan (misal Chromium, ffmpeg) baru jalan kalau programnya terpasang. Command yang
  lebih dari 5 menit dihentikan.

## Plugin dan GitHub
- Plugin: suruh AI pasang dari link GitHub. Lihat /plugins, hapus /plugins hapus nama.
- GitHub: pasang token dengan /github (fine-grained, izin Contents read and write), lalu suruh AI hubungkan folder
  proyek ke repo, commit, atau push.
- Push diblok kalau ada key atau token di file. Tidak ada force push.

## Gambar
- Taruh di Shared File lalu minta AI lihat, atau kirim foto lewat Telegram dengan caption.
- Butuh model yang bisa baca gambar (misal Gemini, Claude, deepseek-flash). Model teks saja akan dikasih tau.
- Format png, jpg, webp, gif, maksimal 5 MB.

## Telegram Gateway
Pasang:
1. Buat bot di @BotFather.
2. Jalankan /gateway atau `python clawlite.py gateway`, tempel token.
3. Pairing: kirim kode /pair yang muncul di terminal ke private chat bot.

Grup:
- Terverifikasi (isi cuma Owner dan bot): /verify KODE di grup. Akses sama kayak private chat. Dicabut otomatis
  kalau ada orang lain masuk.
- Grup lain: AI cuma ngobrol, tanpa file, memory, atau tool.

Pakai:
- Perintah penting: /new, /stop, /status, /model list, /effort, /ultradeep_agent, /auto, /jadwal, /btw.
- File: minta AI kirim. Lebih dari satu file jadi ZIP bernama sesuai isinya; isinya berubah jadi -v2, -v3.
- Pengingat dan tugas terjadwal: bilang aja, contoh "1 jam lagi ingetin gw makan". Jalan selama Gateway nyala.
- Reset token: `python clawlite.py gateway reset`.

## Hemat token
- Yang dikirim ke AI cuma 5 obrolan terakhir plus tugas yang masih jalan. Yang lama dicari lewat searching_previous_context.
- Hasil tool lama diringkas otomatis, riwayat dipadatkan kalau lewat batas (/context buat atur).
- Tips: effort low atau medium, UltraDeep seperlunya, /new buat topik baru.

## HP, layar mati, dan notifikasi
- ClawLite otomatis pakai termux-wake-lock selama AI kerja.
- Set baterai Termux ke "tidak dibatasi" di pengaturan Android biar gak dimatikan sistem.
- Notifikasi tugas selesai di terminal: `pkg install termux-api` dan pasang app Termux:API. Di Telegram, balasan bot
  sudah jadi notifikasi.

## Error yang sering muncul
| Error | Arti | Solusi |
|---|---|---|
| upstream error / koneksi putus | jaringan atau server | diulang otomatis 3x, lalu kamu ditanya |
| API error 401 / 403 | key salah atau tanpa akses | /key |
| API error 402 / 429 | saldo habis atau kena batas | tunggu atau ganti provider |
| API error 404 | nama model salah | /model |
| "gak support effort" | model tidak terima effort | normal, abaikan |
| Gateway 409 | token dipakai gateway lain | matikan salah satu |
| AI berhenti di tengah | jawaban terputus | ketik lanjut |

## Update ClawLite
- Nomor versi tampil di atas dashboard.
- Kalau ada versi baru di GitHub, dashboard nampilin kotak "Versi baru". Ketuk tombol Update (atau panah atas lalu
  Enter), baca ringkasannya, pilih "Update sekarang". ClawLite update lalu nyala ulang sendiri. "Nanti aja" = tunda.
- Manual: masuk ke folder ClawLite, jalankan git pull, lalu buka ulang ClawLite.
- Pengguna v1.2 ke bawah perlu git pull manual sekali. Tombol Update cuma ada kalau pasangnya lewat installer atau
  git clone.
- config.json, telegram.json, Workspace, Sessions, Preference tidak diubah. File program yang kamu edit sendiri tidak
  ditimpa; updatenya dibatalkan kalau bentrok.
