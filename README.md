<div align="center">

<img src="banner.svg" alt="ClawLite, AI Agent untuk terminal Android" width="100%">

<br>

![Python](https://img.shields.io/badge/Python-3-e5383b?style=flat-square&logo=python&logoColor=white)
![Termux](https://img.shields.io/badge/Android-Termux-0f1012?style=flat-square&logo=android&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Gateway-e5383b?style=flat-square&logo=telegram&logoColor=white)

**AI Agent ringan untuk menulis kode, riset, dan mengelola file langsung dari ponsel.**

[Instalasi](#instalasi) · [Fitur](#fitur) · [Penggunaan](#penggunaan) · [Telegram Gateway](#telegram-gateway) · [Keamanan](#keamanan) · [Panduan](PANDUAN.md)

</div>

---

## Tentang

ClawLite adalah AI Agent berbasis terminal yang dirancang untuk Android (Termux) dan juga berjalan di Windows, macOS, Linux, serta panel Pterodactyl. Agent bekerja di dalam folder `Workspace`, meminta izin sebelum mengubah file atau menjalankan perintah, dan dapat dikendalikan dari Telegram.

<div align="center">
<img src="demo.svg" alt="Ilustrasi sesi ClawLite" width="100%">
</div>

## Fitur

| Fitur | Keterangan |
|---|---|
| **Agentic coding** | Membaca, menulis, mengedit file, menjalankan perintah, dan memeriksa sintaks |
| **Akses web** | Mencari dan membaca halaman web |
| **Tampilan langsung** | Proses berpikir, tool, dan jawaban tampil secara real time |
| **Multi provider** | Ganti provider, model, API key, dan think effort kapan saja |
| **Mode UltraDeep** | Penalaran lebih dalam, subagent, dan pemeriksaan ulang |
| **Skill dan plugin** | Dipasang langsung dari tautan GitHub |
| **Memory** | Profil, ingatan jangka panjang, dan riwayat sesi |
| **Gambar** | Membaca gambar pada model yang mendukung |

## Cara kerja

```mermaid
flowchart LR
    A([Tugas]) --> B[Perencanaan]
    B --> C[Eksekusi tool]
    C --> D{Perlu izin?}
    D -- Ya --> E[Persetujuan pengguna]
    D -- Tidak --> F[Verifikasi]
    E --> F
    F --> G([Laporan])
```

## Instalasi

### Android (Termux)

Salin satu perintah ini ke Termux:

```bash
curl -fsSL https://raw.githubusercontent.com/radit-xml/clawlite/main/install.sh | bash
```

Installer akan meminta izin penyimpanan, memasang paket yang dibutuhkan, mengunduh ClawLite, menampilkan panduan di terminal, lalu menjalankannya.

> [!TIP]
> Hasil kerja agent ada di **Penyimpanan internal > ClawLite > Workspace**. Buka dengan **File Manager / ZArchiver / MT Manager (rekomendasi)**.

### Linux dan macOS

```bash
curl -fsSL https://raw.githubusercontent.com/radit-xml/clawlite/main/install.sh | bash
```

### Windows (PowerShell)

```powershell
irm https://raw.githubusercontent.com/radit-xml/clawlite/main/install.ps1 | iex
```

> [!NOTE]
> Instalasi di Windows belum terverifikasi. Jika menemui kendala atau berhasil menjalankannya, mohon informasikan melalui [t.me/reiisxx](https://t.me/reiisxx).

### Menjalankan ClawLite

Setelah instalasi selesai, tutup terminal lalu buka kembali, kemudian ketik:

```bash
clawlite
```

Perintah ini tersedia jika pintasan dibuat saat instalasi (pilihan bawaan di Termux, Linux, dan macOS).

<details>
<summary><b>Panel Pterodactyl</b></summary>

Gunakan egg Python, unggah semua file, lalu atur startup file ke `start.py`. Di panel, ClawLite berjalan dalam mode Gateway.

</details>

<details>
<summary><b>Dependensi gagal terpasang</b></summary>

Dependensi dipasang otomatis saat pertama dijalankan. Jika gagal, jalankan:

```bash
pip install -r requirements.txt
```

</details>

## Penggunaan

1. Pilih **provider** pada layar setup
2. Masukkan **API key** milik sendiri
3. Pilih **model**
4. Ketik tugas, contoh: `Buat aplikasi to-do list dengan HTML`

Preset yang tersedia: Gemini, Claude, OpenAI, xAI, OpenRouter, Groq, DeepSeek, Mistral, Together, Ollama, dan server custom berformat OpenAI.

> [!NOTE]
> Penggunaan API dapat dikenai biaya oleh provider. Kualitas hasil bergantung pada model dan think effort yang dipilih.

<details>
<summary><b>Daftar tombol dan perintah</b></summary>

| Tombol / perintah | Fungsi |
|---|---|
| `Enter` | Kirim pesan |
| `Alt+Enter` | Baris baru |
| `Esc` 3x / `Ctrl+C` | Hentikan agent |
| `Ctrl+O` | Buka blok yang diringkas |
| `/model` `/api` `/key` | Atur model dan provider |
| `/effort` | Atur think effort |
| `/ultradeep-agent on` | Aktifkan Mode UltraDeep |
| `/btw` | Bertanya sampingan, atau mengirim masukan ke agent yang sedang bekerja |
| `/sessions` `/resume` | Lanjutkan sesi lama |
| `/help` | Semua perintah |

</details>

## Telegram Gateway

Kendalikan agent dari Telegram: chat, menerima file atau ZIP, pengingat, dan tugas terjadwal.

1. Buat bot melalui [@BotFather](https://t.me/BotFather)
2. Jalankan `python clawlite.py gateway`, lalu masukkan token
3. Kirim kode `/pair` yang muncul di terminal ke private chat bot

## Keamanan

- File `config.json` dan `telegram.json` berisi kredensial API dan token bot.
- `/auto all` menyetujui semua permintaan izin, termasuk perintah shell.
- Pasang skill atau plugin hanya dari sumber tepercaya.

## Pembaruan

Ada dua cara memperbarui ClawLite. Versi yang sedang dipakai tampil di bagian atas dashboard.

### Lewat tombol Update (mulai v1.3)

Saat versi baru tersedia, dashboard menampilkan kotak pemberitahuan berisi nomor versinya.

1. Ketuk atau klik tombol **Update**. Dengan keyboard, tekan panah atas sampai tombol menyala, lalu `Enter`.
2. Baca ringkasan perubahannya.
3. Pilih **Update sekarang**. ClawLite memperbarui diri lalu memulai ulang secara otomatis.

Pilih **Nanti aja** untuk menunda. `config.json`, `telegram.json`, dan isi folder `Workspace` tidak diubah. Jika ada berkas program yang Anda ubah sendiri dan bentrok dengan versi baru, pembaruan dibatalkan dan berkas tersebut tidak ditimpa.

### Lewat command

**Android (Termux)**

```bash
cd /storage/emulated/0/ClawLite && git pull
```

**Linux & macOS**

```bash
cd ~/ClawLite && git pull
```

**Windows (PowerShell)**

```powershell
cd $HOME\ClawLite; git pull
```

Setelah pembaruan selesai, tutup ClawLite lalu jalankan kembali dengan `clawlite`.

> Pengguna v1.2 atau lebih lama perlu memperbarui lewat command satu kali. Tombol Update baru tersedia sejak v1.3.
>
> Tombol Update hanya muncul pada instalasi melalui installer atau `git clone`.

---

<div align="center">

Jika ClawLite bermanfaat, berikan bintang pada repository ini.

</div>
