<div align="center">

<img src="banner.svg" alt="ClawLite, AI Agent di terminal HP lo" width="100%">

<br>

![Python](https://img.shields.io/badge/Python-3-e5383b?style=for-the-badge&logo=python&logoColor=white)
![Termux](https://img.shields.io/badge/Android-Termux-0f1012?style=for-the-badge&logo=android&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Gateway-e5383b?style=for-the-badge&logo=telegram&logoColor=white)
![Deps](https://img.shields.io/badge/dependensi-cuma_2-f5f5f5?style=for-the-badge&labelColor=0f1012)

**Ngoding, riset, dan ngurus file langsung dari HP. Gak perlu laptop.**

[Pasang](#pasang-dalam-1-menit) · [Fitur](#bisa-ngapain-aja) · [Telegram](#clawlite-gateway) · [Panduan](PANDUAN.md) · [FAQ](#faq)

</div>

---

<div align="center">
<img src="demo.svg" alt="Ilustrasi sesi ClawLite" width="100%">
</div>

## Pasang dalam 1 menit

**Termux** (Android):

```bash
termux-setup-storage
```

Pencet **Izinkan**, lalu:

```bash
pkg install -y git python
git config --global --add safe.directory /storage/emulated/0/ClawLite
git clone https://github.com/USERNAME/ClawLite /storage/emulated/0/ClawLite
cd /storage/emulated/0/ClawLite && python clawlite.py
```

> [!TIP]
> Semua proyek bisa dicek lewat **ZArchiver > Memori perangkat > ClawLite > Workspace**.

<details>
<summary><b>Windows · macOS · Linux</b></summary>

```bash
git clone https://github.com/USERNAME/ClawLite
cd ClawLite
python clawlite.py
```

</details>

<details>
<summary><b>Panel Pterodactyl</b></summary>

Pakai egg Python, upload semua file, set startup file ke `start.py`. Di panel yang jalan mode Gateway.

</details>

<details>
<summary><b>Dependensi gagal terpasang?</b></summary>

```bash
pip install -r requirements.txt
```

</details>

## Bisa ngapain aja

| | |
|---|---|
| **Kerja beneran**<br>Baca, tulis, edit file, jalanin command, cek sintaks | **Internet**<br>Cari dan baca halaman web |
| **Live di terminal**<br>Thinking, tool, dan jawaban tampil langsung | **Bebas pilih otak**<br>Ganti provider, model, dan API key kapan aja |
| **Mode UltraDeep**<br>Mikir lebih lama, pakai subagent, periksa ulang | **Skill & plugin**<br>Pasang dari link GitHub, tinggal suruh |
| **Ingat proyek lo**<br>Memory, profil, dan riwayat sesi | **Baca gambar**<br>Butuh model yang support gambar |

```mermaid
flowchart LR
    A([Lo kasih tugas]) --> B[Mikir & rencana]
    B --> C[Pakai tool]
    C --> D{Perlu izin?}
    D -- ya --> E[Lo setujui]
    D -- gak --> F[Periksa hasil]
    E --> F
    F --> G([Laporan jujur])
```

## Mulai pakai

1. Jalankan, lalu pilih **provider** di setup
2. Isi **API key** punya lo sendiri
3. Pilih **model**
4. Ketik tugasnya, misal: `bikinin to-do list pakai HTML`

> [!NOTE]
> Preset: Gemini, Claude, OpenAI, xAI, OpenRouter, Groq, DeepSeek, Mistral, Together, Ollama, atau server custom format OpenAI. API bisa berbayar. Kualitas hasil tergantung model dan effort.

<details>
<summary><b>Contekan tombol dan perintah</b></summary>

| Tombol / perintah | Fungsi |
|---|---|
| `Enter` | kirim |
| `Alt+Enter` | baris baru |
| `Esc` 3x / `Ctrl+C` | stop AI |
| `Ctrl+O` | buka blok yang diringkas |
| `/model` `/api` `/key` | atur model |
| `/effort` | atur think effort |
| `/ultradeep-agent on` | mode mikir dalam |
| `/btw` | nanya sampingan |
| `/sessions` `/resume` | lanjut proyek lama |
| `/help` | semua perintah |

</details>

## ClawLite Gateway

Kontrol agent dari **Telegram**: chat, terima file atau ZIP, pasang pengingat dan tugas terjadwal.

1. Bikin bot di [@BotFather](https://t.me/BotFather)
2. Jalankan `python clawlite.py gateway`, tempel token
3. Kirim kode `/pair` yang muncul ke private chat bot

## Keamanan

> [!WARNING]
> - **Jangan bagikan** `config.json` (API key) dan `telegram.json` (token bot).
> - `/auto all` menyetujui semua izin, termasuk command shell.
> - Pasang skill atau plugin hanya dari sumber terpercaya.

## FAQ

<details>
<summary><b>Gratis?</b></summary>

Script-nya bisa dipakai, tapi pemakaian model mengikuti harga provider lo.

</details>

<details>
<summary><b>Harus pakai laptop?</b></summary>

Enggak. Cukup HP Android dengan Termux.

</details>

<details>
<summary><b>Update versi baru?</b></summary>

```bash
cd /storage/emulated/0/ClawLite && git pull
```

</details>

---

<div align="center">

**Suka? Kasih bintang di repo ini.**

</div>
