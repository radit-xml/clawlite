"""Onboarding, dashboard, kepiting animasi, dan statistik token/biaya ClawLite."""
import asyncio, json, os, re, shutil, subprocess, sys, threading, time
import urllib.error, urllib.request

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.filters import Condition
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.keys import Keys
from prompt_toolkit.layout import Layout
from prompt_toolkit.layout.containers import ConditionalContainer, HSplit, Window
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.processors import BeforeInput, PasswordProcessor
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.output.color_depth import ColorDepth
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth

BASE = os.path.dirname(os.path.realpath(__file__))
STATS = os.path.join(BASE, "stats.json")
MERAH, PUTIH, ABU = "#e5383b", "#f5f5f5", "#8a8a8a"
GAYA = Style.from_dict({"merah": MERAH, "judul": f"{PUTIH} bold", "redup": ABU, "pilih": f"bg:{MERAH} #ffffff bold",
                        "galat": "#ff8787"})
_kunci = threading.Lock()

# ================================================================ statistik
def _baca_stats():
    try:
        with open(STATS, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault("hari", {})
    d.setdefault("harga_auto", {})
    return d

def _tulis_stats(d):
    with open(STATS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(STATS + ".tmp", STATS)

def catat(model, masuk, keluar, kira=False):
    """Dipanggil tiap request ke API."""
    if not (masuk or keluar):
        return
    with _kunci:
        d = _baca_stats()
        h = d["hari"].setdefault(time.strftime("%Y-%m-%d"), {}).setdefault(model or "?", {"in": 0, "out": 0})
        h["in"] += masuk
        h["out"] += keluar
        if kira:
            h["kira"] = True
        for lama in sorted(d["hari"])[:-400]:
            del d["hari"][lama]
        _tulis_stats(d)

def rekap(cfg, awalan):
    """Total untuk tanggal yang diawali `awalan` (YYYY-MM-DD atau YYYY-MM)."""
    d = _baca_stats()
    harga = {**d["harga_auto"], **cfg.get("harga", {})}          # isian user menang
    r = {"in": 0, "out": 0, "biaya": 0.0, "ada_harga": False, "kurang": False, "kira": False}
    for hari, model2 in d["hari"].items():
        if not hari.startswith(awalan):
            continue
        for model, v in model2.items():
            r["in"] += v.get("in", 0)
            r["out"] += v.get("out", 0)
            r["kira"] |= bool(v.get("kira"))
            h = harga.get(model)
            if h:
                r["biaya"] += (v.get("in", 0) * h[0] + v.get("out", 0) * h[1]) / 1e6
                r["ada_harga"] = True
            else:
                r["kurang"] = True
    return r

def _modul():
    """clawlite bisa jalan sebagai __main__ atau di-import (panel)."""
    m = sys.modules.get("__main__")
    return m if hasattr(m, "save_config") else sys.modules["clawlite"]

def atur_harga(cfg, arg):
    p = _modul().provider(cfg)
    bagian = arg.replace(",", ".").split()
    if len(bagian) == 2:
        try:
            cfg.setdefault("harga", {})[p["model"]] = [float(bagian[0]), float(bagian[1])]
        except ValueError:
            return "Pakai: /harga <input> <output> (USD per 1 juta token), contoh /harga 3 15"
        _modul().save_config(cfg)
        return f"Harga {p['model']}: input ${bagian[0]} / output ${bagian[1]} per 1 juta token."
    h = cfg.get("harga", {}).get(p["model"]) or _baca_stats()["harga_auto"].get(p["model"])
    sekarang = f"${h[0]:g} / ${h[1]:g}" if h else "belum diisi"
    return f"Harga {p['model']}: {sekarang} per 1 juta token. Ubah: /harga <input> <output>"

def simpan_harga_openrouter(data):
    """data: isi /models OpenRouter (pricing = USD per token)."""
    harga = {}
    for m in data:
        pr = m.get("pricing") or {}
        try:
            masuk, keluar = float(pr.get("prompt")) * 1e6, float(pr.get("completion")) * 1e6
        except (TypeError, ValueError):
            continue
        if masuk >= 0 and keluar >= 0:
            harga[m.get("id")] = [round(masuk, 6), round(keluar, 6)]
    if harga:
        with _kunci:
            d = _baca_stats()
            d["harga_auto"].update(harga)
            _tulis_stats(d)

def angka(n):
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M"
    return f"{n / 1e3:.1f}k" if n >= 1000 else str(int(n))

def uang(r):
    if not r["ada_harga"]:
        return "-" if r["kurang"] else "$0"
    return f"±${r['biaya']:.2f}" + ("+?" if r["kurang"] else "")

# ================================================================ kepiting
URUTAN = [0, 0, 0, 1, 0, 1, 0, 0, 3, 0, 3, 0, 0, 2, 0, 0]

def _bingkai(dasar):
    ganti = ({}, {0: "..R........", 1: ".RRR......."}, {2: "RRRRR......", 3: ".RRR...WW.."},
             {10: "...R.RR....", 11: "..R.R......"})
    return [[g.get(i, b) for i, b in enumerate(dasar)] for g in ganti]

def balok(piksel, kiri=""):
    """Grid warna (None = kosong) jadi fragmen prompt_toolkit, dua baris piksel per baris terminal."""
    hasil = []
    for n, (atas, bawah) in enumerate(zip(piksel[::2], piksel[1::2])):
        hasil.append(("", ("\n" if n else "") + kiri))
        for a, b in zip(atas, bawah):
            # warna latar mengisi satu sel penuh, jadi tidak ada celah antar baris (mis. Terminal macOS)
            if a and b:
                hasil.append((f"bg:{a}", " ") if a == b else (f"fg:{a} bg:{b}", "▀"))
            elif a:
                hasil.append((f"fg:{a} reverse", "▄"))
            elif b:
                hasil.append((f"fg:{b}", "▄"))
            else:
                hasil.append(("", " "))
    return hasil

def piksel_merah(cl, bingkai=0):
    warna = {"R": MERAH, "W": PUTIH}
    return [[warna.get(c) for c in b + b[:-1][::-1]] for b in _bingkai(cl.SETENGAH)[bingkai]]

def campur(a, b, t):
    a, b = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))

def gradasi(t):
    """Ungu > pink > cyan, dipakai tema UltraDeep."""
    t = max(0.0, min(1.0, t))
    return campur("#7c5cff", "#e05cf0", t * 2) if t < 0.5 else campur("#e05cf0", "#38d6f5", t * 2 - 1)

WARNA_KOSMIK = ("#a78bfa", "#b794fb", "#c084fc", "#d67cf9", "#e879f9", "#ee76d8", "#f472b6", "#b9a0e0",
                "#7dd3fc", "#67e8f9")
CINCIN = ((0, 11), (1, 10), (2, 10), (3, 11), (0, 12), (1, 13), (2, 14), (3, 14), (4, 15), (5, 15), (6, 16),
          (7, 16), (8, 16), (9, 17), (10, 17), (11, 17), (12, 17), (16, 17), (17, 17), (18, 17), (19, 17),
          (20, 16), (21, 16), (22, 16), (23, 15), (24, 15), (25, 14), (26, 14), (27, 13), (28, 12), (28, 11),
          (27, 11), (26, 10), (25, 10))
MAHKOTA = ((14, 0), (14, 1), (12, 2), (14, 2), (16, 2), (12, 3), (13, 3), (14, 3), (15, 3), (16, 3))
BINTANG = ((2, 3, "#67e8f9"), (26, 2, "#f472b6"), (1, 17, "#c084fc"), (27, 18, "#fde68a"), (22, 6, "#f5f5f5"))

def teks_kosmik(teks):
    """Fragmen teks warna-warni per huruf."""
    return [(f"fg:{WARNA_KOSMIK[i % len(WARNA_KOSMIK)]} bold", h) for i, h in enumerate(teks)]

def piksel_kosmik(cl, bingkai=0, detik=0.0):
    """Kepiting bermahkota dengan cincin orbit, 29 x 20 piksel."""
    kisi = [[None] * 29 for _ in range(20)]
    for y, baris in enumerate(_bingkai(cl.SETENGAH)[bingkai]):
        for x, c in enumerate(baris + baris[:-1][::-1]):
            if c == "R":
                kisi[y + 4][x + 4] = gradasi(((x + 4) / 28 + (y + 4) / 19) / 2 * 1.25 - 0.12)
            elif c == "W":
                kisi[y + 4][x + 4] = PUTIH
    fase = int(detik * 3)
    for n, (x, y) in enumerate(CINCIN):
        kisi[y][x] = "#8ea2ff" if (n + fase) % 4 == 0 else "#4a4f8f"
    for x, y in MAHKOTA:
        kisi[y][x] = "#fde68a"
    for n, (x, y, warna) in enumerate(BINTANG):
        if (fase // 2 + n) % 3:
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= x + dx < 29 and 0 <= y + dy < 20:
                    kisi[y + dy][x + dx] = warna
    return kisi

# Kepiting sedang (14 x 10 piksel) buat kartu dashboard. R badan, W mata, P pupil
SEDANG = ("R.R........R.R",
          "R.R........R.R",
          "RRR........RRR",
          ".RR........RR.",
          ".RRRRRRRRRRRR.",
          "...RWWRRWWR...",
          "...RWPRRPWR...",
          "...RRRRRRRR...",
          "..R.R....R.R..",
          "..R.R....R.R..")

def piksel_sedang(bingkai=0, kosmik=False):
    baris = list(SEDANG)
    if bingkai == 1:                              # capit nutup
        baris[0] = baris[1] = ".R..........R."
    elif bingkai == 2:                            # kedip
        baris[5], baris[6] = "...RRRRRRRR...", "...RPPRRPPR..."
    elif bingkai == 3:                            # kaki gerak
        baris[9] = ".R.R......R.R."
    kisi = []
    for y, b in enumerate(baris):
        kisi.append([None if c == "." else PUTIH if c == "W" else "#1c1d21" if c == "P" else
                     gradasi((x / 13 + y / 9) / 2) if kosmik else MERAH for x, c in enumerate(b)])
    if kosmik:                                    # mahkota
        atas = [[None] * 14 for _ in range(2)]
        for x, y in ((5, 0), (7, 0), (8, 0), (5, 1), (6, 1), (7, 1), (8, 1)):
            atas[y][x] = "#fde68a"
        atas[0][6] = "#fde68a"
        kisi = atas + kisi
    return kisi

MINI = ("R.......R",
        "RR.....RR",
        "..RRRRR..",
        ".RWRRRWR.",
        "..RRRRR..",
        ".R.R.R.R.")
MINI_KOSMIK = ("R..YYY..R",
               "RR..Y..RR",
               "..RRRRR..",
               ".RWRRRWR.",
               "..RRRRR..",
               ".R.R.R.R.")

def kepiting_mini(kosmik=False):
    """Kepiting kecil 3 baris buat header chat. Return daftar baris fragmen."""
    if os.environ.get("CLAWLITE_ASCII"):
        return [[("class:merah", "  \\ /   ")], [("class:merah", " (o.o)   ")], [("class:merah", " /| |\\  ")]]
    kisi = []
    for y, baris in enumerate(MINI_KOSMIK if kosmik else MINI):
        kisi.append([None if c == "." else PUTIH if c == "W" else "#fde68a" if c == "Y" else
                     gradasi((x / 8 + y / 5) / 2) if kosmik else MERAH for x, c in enumerate(baris)])
    return [balok(kisi[i:i + 2]) for i in range(0, len(kisi), 2)]

def kepiting(cl, lebar, diam=False, kosmik=False):
    """Fragmen prompt_toolkit, rata tengah. Frame dipilih dari jam."""
    if os.environ.get("CLAWLITE_ASCII"):
        return [("class:merah", "(\\/) (o.o) (\\/)".center(lebar).rstrip())]
    bingkai = 0 if diam else URUTAN[int(time.time() / 0.26) % len(URUTAN)]
    piksel = piksel_kosmik(cl, bingkai, time.time()) if kosmik else piksel_merah(cl, bingkai)
    return balok(piksel, " " * max(0, (lebar - len(piksel[0])) // 2))

# ================================================================ layar dasar
def _ukuran():
    s = shutil.get_terminal_size()
    return s.lines, s.columns

def _aplikasi(cl, isi, kb, buffer=None, sandi=False, label="❯ "):
    """Satu layar penuh (alternate screen): kepiting, isi, input opsional."""
    bagian = [ConditionalContainer(
        Window(FormattedTextControl(lambda: kepiting(cl, _ukuran()[1])), height=6, always_hide_cursor=True),
        filter=Condition(lambda: _ukuran()[0] >= 20)),
        Window(FormattedTextControl(isi, focusable=buffer is None, show_cursor=False), wrap_lines=True,
               dont_extend_height=buffer is not None, always_hide_cursor=True)]
    if buffer is not None:
        proses = [BeforeInput(label, style="class:merah bold")]
        if sandi:
            proses.insert(0, PasswordProcessor())
        jendela = Window(BufferControl(buffer, input_processors=proses), height=1)
        bagian += [jendela, Window()]
    app = Application(layout=Layout(HSplit(bagian), focused_element=jendela if buffer is not None else bagian[1]),
                      key_bindings=kb, style=GAYA, full_screen=True, refresh_interval=0.26, erase_when_done=True)
    app.ttimeoutlen = 0.05
    return app

class Keluar(Exception):
    pass

BALIK = "balik"

def _kepala(langkah, judul, sub):
    hasil = [("class:merah bold", "\nClaw"), ("class:judul", "Lite")]
    if langkah:
        hasil.append(("class:redup", f"   langkah {langkah}/5  " + "●" * langkah + "○" * (5 - langkah)))
    hasil.append(("", "\n\n"))
    hasil.append(("class:judul", judul + "\n"))
    if sub:
        hasil.append(("class:redup", sub + "\n"))
    hasil.append(("", "\n"))
    return hasil

def menu(cl, langkah, judul, sub, item, posisi=0, centang=None, cari=False):
    """item: [(label, ket)]. Return nomor, set nomor (kalau centang), atau BALIK."""
    pos, ketik = [posisi], [""]
    tanda = set(centang) if centang is not None else None

    def saring():
        return [i for i, (l, _) in enumerate(item) if ketik[0].lower() in l.lower()]

    def isi():
        rows, kolom = _ukuran()
        hasil = _kepala(langkah, judul, sub)
        if cari:
            hasil.append(("class:redup", "cari: " + (ketik[0] or "(ketik buat nyaring)") + "\n"))
        daftar = saring()
        pos[0] = max(0, min(pos[0], len(daftar) - 1))
        muat = max(4, rows - (18 if rows >= 20 else 12))
        awal = max(0, min(pos[0] - muat // 2, len(daftar) - muat))
        for n in range(awal, min(len(daftar), awal + muat)):
            i = daftar[n]
            label, ket = item[i]
            aktif = n == pos[0]
            kotak = "" if tanda is None else "[x] " if i in tanda else "[ ] "
            baris = f"{'❯' if aktif else ' '} {kotak}{label}"
            hasil.append(("class:pilih" if aktif else "", baris[:kolom - 1]))
            if ket and kolom - len(baris) > 8:
                hasil.append(("class:redup", "  " + ket[:kolom - len(baris) - 3]))
            hasil.append(("", "\n"))
        if not daftar:
            hasil.append(("class:redup", "(gak ada yang cocok)\n"))
        bantu = "↑↓ pilih · spasi centang · enter lanjut" if tanda is not None else "↑↓ pilih · enter lanjut"
        hasil.append(("class:redup", f"\n{bantu} · esc balik" + (" · ctrl+c keluar" if kolom >= 62 else "")))
        return hasil

    kb = KeyBindings()

    @kb.add("up")
    def atas(e):
        n = len(saring())
        pos[0] = (pos[0] - 1) % max(1, n)

    @kb.add("down")
    @kb.add("tab")
    def bawah(e):
        pos[0] = (pos[0] + 1) % max(1, len(saring()))

    @kb.add("space", filter=Condition(lambda: tanda is not None))
    def pilih_(e):
        daftar = saring()
        if daftar:
            tanda.symmetric_difference_update({daftar[pos[0]]})

    @kb.add("enter")
    def ok(e):
        daftar = saring()
        if tanda is not None:
            e.app.exit(result=tanda)
        elif daftar:
            e.app.exit(result=daftar[pos[0]])

    @kb.add("escape", eager=True)
    def balik(e):
        e.app.exit(result=BALIK)

    @kb.add("c-c")
    def keluar(e):
        e.app.exit(exception=Keluar())

    if cari:
        @kb.add("backspace")
        def hapus(e):
            ketik[0], pos[0] = ketik[0][:-1], 0

        @kb.add(Keys.Any)
        def huruf(e):
            if e.data.isprintable():
                ketik[0], pos[0] = ketik[0] + e.data, 0
    return _aplikasi(cl, isi, kb).run()

def isian(cl, langkah, judul, sub, sandi=False, awal="", galat=""):
    """Return teks (bisa kosong) atau BALIK."""
    buf = Buffer(multiline=False)
    buf.text = awal
    buf.cursor_position = len(awal)

    def isi():
        hasil = _kepala(langkah, judul, sub)
        if galat:
            hasil.append(("class:galat", galat + "\n\n"))
        hasil.append(("class:redup", "enter lanjut · esc balik · ctrl+c keluar\n"))
        return hasil

    kb = KeyBindings()

    @kb.add("enter")
    def ok(e):
        e.app.exit(result=buf.text.strip())

    @kb.add("escape", eager=True)
    def balik(e):
        e.app.exit(result=BALIK)

    @kb.add("c-c")
    def keluar(e):
        e.app.exit(exception=Keluar())
    return _aplikasi(cl, isi, kb, buf, sandi).run()

def tunggu(cl, langkah, judul, fungsi):
    """Jalanin fungsi di belakang sambil kepitingnya gerak. Return (hasil, galat)."""
    def isi():
        titik = "." * (1 + int(time.time() * 3) % 3)
        return _kepala(langkah, judul + titik, "")

    kb = KeyBindings()

    @kb.add("c-c")
    def keluar(e):
        e.app.exit(exception=Keluar())
    app = _aplikasi(cl, isi, kb)

    async def jalan():
        loop = asyncio.get_running_loop()
        try:
            hasil = (await loop.run_in_executor(None, fungsi), None)
        except Exception as e:
            hasil = (None, e)
        if not app.is_done:
            app.exit(result=hasil)
    return app.run(pre_run=lambda: app.create_background_task(jalan()))

# ================================================================ update
def layar_update(cl):
    """Konfirmasi + unduh. Return True kalau versi baru sudah terpasang."""
    u = cl.fitur.UPDATE
    muat = max(3, _ukuran()[0] - 18)
    catatan = ["· " + c for c in u["catatan"][:muat]]
    if len(u["catatan"]) > muat:
        catatan.append(f"· dan {len(u['catatan']) - muat} lainnya")
    sub = f"v{u['lokal']} → v{u['baru']}" + ("\n\nYang baru:\n" + "\n".join(catatan) if catatan else "")
    try:
        if menu(cl, 0, "Update ClawLite", sub, [("Update sekarang", ""), ("Nanti aja", "")]) != 0:
            return False
        galat, e = tunggu(cl, 0, "Mengunduh update", cl.fitur.pasang_update)
        if e is not None or galat:
            menu(cl, 0, "Update gagal", str(galat or e), [("Oke", "")])
            return False
        return True
    except (Keluar, KeyboardInterrupt, EOFError):
        return False

# ================================================================ onboarding
PROVIDER = [("openrouter", "OpenRouter", "banyak model, 1 key"), ("openai", "OpenAI", "model GPT"),
            ("claude", "Anthropic", "model Claude"), ("gemini", "Google Gemini", "model Gemini"),
            ("custom", "Custom", "server format OpenAI, isi base URL"), ("groq", "Groq", ""),
            ("deepseek", "DeepSeek", ""), ("xai", "xAI", ""), ("mistral", "Mistral", ""),
            ("together", "Together", ""), ("ollama", "Ollama", "model lokal, tanpa key")]

def _json_get(url, headers):
    req = urllib.request.Request(url, headers={"User-Agent": "ClawLite/1.0", **headers})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def ambil_model(nama, p):
    """Tes koneksi + ambil daftar model."""
    dasar = p["base_url"].rstrip("/")
    if p["format"] == "anthropic":
        h = {"x-api-key": p["key"], "anthropic-version": "2023-06-01"}
    else:
        h = {"Authorization": f"Bearer {p['key']}"} if p["key"] else {}
    if nama == "openrouter":
        _json_get(dasar + "/key", h)             # /models-nya publik, key dicek di sini
    data = _json_get(dasar + "/models", h)
    data = data if isinstance(data, list) else data.get("data", [])
    if nama == "openrouter":
        simpan_harga_openrouter(data)
    return sorted(m["id"].removeprefix("models/") for m in data if isinstance(m, dict) and m.get("id"))

def _pesan_galat(e, key, p=None, nama=""):
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (401, 403):
            teks = f"Key ditolak server ({e.code})."
            if p:      # biar ketahuan key-nya dikirim ke mana dan yang diterima seperti apa
                server = urllib.parse.urlsplit(p["base_url"]).netloc
                teks += f"\nProvider: {nama} ({server})"
                if len(key) > 12:
                    teks += f"\nKey terbaca: {key[:4]}...{key[-4:]} ({len(key)} karakter)"
            return teks
        teks = f"Server jawab {e.code}."
    else:
        teks = f"Gak bisa nyambung: {e}"[:200]
    return teks.replace(key, "***") if key else teks

def _pasang_git(cl):
    if shutil.which("git"):
        return
    termux = "com.termux" in os.environ.get("PREFIX", "") and shutil.which("pkg")
    saran = {"win32": "winget install Git.Git", "darwin": "xcode-select --install"}.get(sys.platform, "pasang lewat package manager lo")
    if not termux:
        menu(cl, 4, "git belum ada di komputer ini", "Pasang dulu biar fitur GitHub jalan: " + saran, [("Oke, lanjut", "")])
        return
    if menu(cl, 4, "git belum ada", "Cuma dibutuhin buat fitur GitHub.",
            [("Pasang git sekarang", "pkg install git"), ("Nanti aja", "")]) != 0:
        return
    os.system("clear")
    print("Masang git...\n")
    kode = subprocess.call(["pkg", "install", "-y", "git"])
    if kode or not shutil.which("git"):                  # error dibiarin keliatan
        input("\nGagal pasang git. Coba manual: pkg install git. Enter buat lanjut...")

def onboarding(cl, cfg):
    """Return True kalau selesai, False kalau dibatalin."""
    d = json.loads(json.dumps(cfg))
    d.setdefault("providers", {})
    fitur_ = d.setdefault("fitur", {"web": True, "github": False, "subagent": True, "skills": True})
    langkah, model_daftar, galat = 1, [], ""
    try:
        while True:
            if langkah == 1:
                # provider custom yang sudah disimpan ikut tampil, biar key gak nyasar ke server lain
                daftar = [(n, n, "custom tersimpan") for n in d["providers"] if n not in cl.PRESETS] + PROVIDER
                # config belum ada: mulai dari atas, bukan dari bawaan "gemini"
                posisi = next((i for i, x in enumerate(daftar) if x[0] == d.get("aktif")), 0) \
                    if os.path.exists(cl.CONFIG) or d["providers"] else 0
                n = menu(cl, 1, "Pilih provider AI", "Bisa diganti kapan aja pakai /api",
                         [(l, k) for _, l, k in daftar], posisi)
                if n == BALIK:
                    if os.path.exists(cl.CONFIG):
                        return False
                    continue
                nama = daftar[n][0]
                if nama == "custom":
                    nm = isian(cl, 1, "Nama provider custom", "bebas, contoh: serverku")
                    if nm == BALIK or not nm:
                        continue
                    nama = re.sub(r"[^a-z0-9_-]", "", nm.lower())
                    if not nama or nama in cl.PRESETS:
                        continue
                    url, salah = d["providers"].get(nama, {}).get("base_url", ""), ""
                    while True:
                        url = isian(cl, 1, "Base URL", "contoh https://host/v1", awal=url, galat=salah)
                        if url == BALIK or cl.rapikan_url(url):
                            break
                        salah = "Itu bukan alamat server."
                    if url == BALIK:
                        continue
                    url = cl.rapikan_url(url)
                    d["providers"].setdefault(nama, {"format": "openai", "model": "", "key": ""})["base_url"] = url
                d["aktif"] = nama
                cl.provider(d)
                langkah, galat = 2, ""
            elif langkah == 2:
                p = cl.provider(d)
                if d["aktif"] != "ollama":
                    k = isian(cl, 2, f"API key {d['aktif']}",
                              "Disimpan cuma di config.json perangkat ini."
                              + (" Enter = pakai key yang lama." if p["key"] else ""), sandi=True, galat=galat)
                    if k == BALIK:
                        langkah = 1
                        continue
                    p["key"] = cl.rapikan_key(k) or p["key"]
                    if not p["key"]:
                        galat = "Key-nya kosong."
                        continue
                hasil, e = tunggu(cl, 2, "Ngetes koneksi", lambda: ambil_model(d["aktif"], p))
                if e is not None:
                    n = menu(cl, 2, "Koneksi gagal", _pesan_galat(e, p["key"], p, d["aktif"]),
                             [("Ulangi / ganti key", ""), ("Lanjut aja", "isi nama model manual")])
                    if n != 1:
                        galat = _pesan_galat(e, p["key"], p, d["aktif"])
                        if n == BALIK:
                            langkah = 1
                        continue
                    hasil = []
                model_daftar, langkah, galat = hasil, 3, ""
            elif langkah == 3:
                p = cl.provider(d)
                if model_daftar:
                    item = [(m, "") for m in model_daftar] + [("Ketik manual...", "")]
                    posisi = model_daftar.index(p["model"]) if p["model"] in model_daftar else 0
                    n = menu(cl, 3, "Pilih model", "Ketik buat nyari", item, posisi, cari=True)
                    if n == BALIK:
                        langkah = 2
                        continue
                    m = model_daftar[n] if n < len(model_daftar) else None
                else:
                    m = None
                if m is None:
                    m = isian(cl, 3, "Nama model", "persis seperti di dokumentasi provider", awal=p["model"])
                    if m == BALIK:
                        langkah = 2
                        continue
                if m:
                    p["model"] = m
                    langkah = 4
            elif langkah == 4:
                kunci = ["web", "github", "subagent", "skills"]
                item = [("Web search", "DuckDuckGo gratis, Tavily opsional"), ("GitHub", "commit & push dari chat"),
                        ("Subagent", "agent tambahan, selalu minta izin"), ("Skills & plugin", "install dari link")]
                n = menu(cl, 4, "Pilih fitur", "Yang dicentang aktif", item,
                         centang={i for i, k in enumerate(kunci) if fitur_.get(k)})
                if n == BALIK:
                    langkah = 3
                    continue
                fitur_.update({k: i in n for i, k in enumerate(kunci)})
                if fitur_["web"]:
                    t = isian(cl, 4, "Tavily key (opsional)", "Enter = lewati, pakai DuckDuckGo", sandi=True)
                    if t == BALIK:
                        continue
                    if t:
                        d["tavily_key"] = t
                if fitur_["github"]:
                    _pasang_git(cl)
                    t = isian(cl, 4, "Token GitHub (opsional)",
                              "Fine-grained, pilih repo-nya aja, izin Contents read & write. Enter = lewati", sandi=True)
                    if t == BALIK:
                        continue
                    if t:
                        d["github_token"] = t
                langkah = 5
            else:
                n = menu(cl, 5, "Sambungin Telegram? (opsional)", "Ngobrol sama agent lewat bot lo sendiri",
                         [("Lewati", "bisa nanti: /gateway"), ("Pasang sekarang", "butuh token dari @BotFather")])
                if n == BALIK:
                    langkah = 4
                    continue
                if n == 1 and not _telegram(cl):
                    continue
                break
        cfg.clear()
        cfg.update(d)
        cl.save_config(cfg)
        menu(cl, 0, "Siap dipakai!", f"{d['aktif']} · {cl.provider(d)['model']}", [("Masuk dashboard", "")])
        return True
    except (Keluar, KeyboardInterrupt, EOFError):
        return False

def _telegram(cl):
    galat = ""
    while True:
        t = isian(cl, 5, "Token bot Telegram", "Dari @BotFather (/newbot). Verifikasi owner pas gateway dinyalain.",
                  sandi=True, galat=galat)
        if t == BALIK:
            return False
        if not re.fullmatch(r"\d+:[\w-]{20,}", t):
            galat = "Format token salah."
            continue
        hasil, e = tunggu(cl, 5, "Ngecek token", lambda: _json_get(f"https://api.telegram.org/bot{t}/getMe", {}))
        if e is not None or not hasil.get("ok"):
            galat = "Token ditolak Telegram atau koneksi putus."
            continue
        path = os.path.join(cl.BASE, "telegram.json")
        try:
            with open(path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        data["token"] = t
        with open(path, "w") as f:
            json.dump(data, f)
        menu(cl, 5, f"Bot @{hasil['result'].get('username')} siap",
             "Pilih 'Gateway Telegram' di dashboard buat nyalain, terus kirim kode /pair.", [("Oke", "")])
        return True

# ================================================================ dashboard
def _sesi_ringkas(cl, cfg):
    try:
        dasar = len(cl.system_prompt(cl.provider(cfg)["model"], cfg["aktif"])) + len(json.dumps(cl.TOOLS))
    except OSError:
        dasar = 0
    return [(s, (dasar + len(json.dumps(s.get("messages", [])))) // 4) for s in cl.daftar_sesi()[:40]]

def harian(n):
    """[(tanggal, total token)] untuk n hari terakhir, yang paling lama duluan."""
    hari = _baca_stats()["hari"]
    hasil = []
    for i in range(n - 1, -1, -1):
        t = time.localtime(time.time() - i * 86400)
        data = hari.get(time.strftime("%Y-%m-%d", t), {})
        hasil.append((t, sum(v.get("in", 0) + v.get("out", 0) for v in data.values())))
    return hasil

def umur(waktu):
    try:
        d = time.time() - time.mktime(time.strptime(waktu, "%Y-%m-%d %H:%M"))
    except (ValueError, OverflowError, TypeError):
        return ""
    if d < 3600:
        return f"{max(1, int(d // 60))}m"
    return f"{int(d // 3600)}j" if d < 86400 else f"{int(d // 86400)}h"

HARI = ("Sn", "Sl", "Rb", "Km", "Jm", "Sb", "Mg")

def _lebar(baris):
    return sum(get_cwidth(f[1]) for f in baris)

def _pas(teks, lebar):
    """Potong/isi teks sampai pas selebar `lebar` kolom."""
    if get_cwidth(teks) > lebar:
        while teks and get_cwidth(teks) > lebar - 1:
            teks = teks[:-1]
        teks += "…"
    return teks + " " * max(0, lebar - get_cwidth(teks))

def _kotak(isi, lebar, garis, judul="", kanan="", rapat=False):
    """Kotak bersudut bulat. isi: daftar baris fragmen. rapat: tanpa spasi kiri-kanan."""
    a = os.environ.get("CLAWLITE_ASCII")
    k1, k2, k3, k4, h, v = ("+", "+", "+", "+", "-", "|") if a else ("╭", "╮", "╰", "╯", "─", "│")
    pinggir = 0 if rapat else 1
    dalam = lebar - 2 - 2 * pinggir
    atas = [(garis, k1 + h)]
    if judul:
        atas.append(("class:redup", f" {judul} "))
    sisa = lebar - 2 - _lebar(atas[1:]) - 1 - (get_cwidth(kanan) + 2 if kanan else 0)
    atas.append((garis, h * max(0, sisa)))
    if kanan:
        atas.append(("class:redup", f" {kanan} "))
    atas.append((garis, k2))
    hasil = [atas]
    for baris in isi:
        isian = dalam - _lebar(baris)
        hasil.append([(garis, v), ("", " " * pinggir)] + baris + [("", " " * max(0, isian + pinggir)), (garis, v)])
    hasil.append([(garis, k3 + h * (lebar - 2) + k4)])
    return hasil

def _jejer(kolom, jarak=1):
    """Gabung beberapa kolom (daftar baris) jadi sejajar."""
    tinggi = max(len(k) for k in kolom)
    lebar = [max((_lebar(b) for b in k), default=0) for k in kolom]
    hasil = []
    for i in range(tinggi):
        baris = []
        for n, k in enumerate(kolom):
            isi = k[i] if i < len(k) else []
            baris += ([("", " " * jarak)] if n else []) + isi + [("", " " * (lebar[n] - _lebar(isi)))]
        hasil.append(baris)
    return hasil

def _pecah(fragmen):
    baris = [[]]
    for gaya, teks in fragmen:
        for i, x in enumerate(teks.split("\n")):
            if i:
                baris.append([])
            if x:
                baris[-1].append((gaya, x))
    return baris

def dashboard(cl, cfg):
    """Return (aksi, sesi): baru | sesi | setup | gateway | keluar."""
    sesi = _sesi_ringkas(cl, cfg)
    batas = cfg.get("budget", cl.BUDGET)
    p = cl.provider(cfg)
    lain = [("gateway", None), ("setup", None)]
    daftar_sesi = [("baru", None)] + [("sesi", s) for s in sesi]
    pos = [0]
    hapus = {"sesi": None, "ya": False}
    cache = {"waktu": 0}
    ultra = bool(cl.ULTRA)
    garis = "class:garis"
    garis_utama = "class:merah"

    def ukuran():
        return _ukuran()

    def lebar_lebar():
        return ukuran()[1] >= 86

    def item():
        return daftar_sesi + (lain if lebar_lebar() else [])

    def kabar():
        return cl.fitur.UPDATE["baru"]

    def posisi():
        """-1 = tombol Update (hanya ada kalau versi baru tersedia)."""
        return max(-1 if kabar() else 0, min(pos[0], len(item()) - 1))

    def pilihan():
        n = posisi()
        return ("update", None) if n < 0 else item()[n]

    def data():
        if time.time() - cache["waktu"] > 2:
            cache.update(waktu=time.time(), hari=rekap(cfg, time.strftime("%Y-%m-%d")),
                         bulan=rekap(cfg, time.strftime("%Y-%m")), grafik=harian(14))
        return cache

    def selesai(app, jenis, isi=None):
        if not app.is_done:
            app.exit(result=(jenis, isi))

    def klik(jenis, isi=None):
        def tangani(ev):
            if ev.event_type == MouseEventType.MOUSE_UP:
                return selesai(app, jenis, isi)
            if ev.event_type in (MouseEventType.SCROLL_UP, MouseEventType.SCROLL_DOWN):
                geser(-1 if ev.event_type == MouseEventType.SCROLL_UP else 1)
                return None
            return NotImplemented
        return tangani

    def geser(n):
        if hapus["sesi"]:
            hapus["ya"] = not hapus["ya"]
            return
        awal = -1 if kabar() else 0
        pos[0] = (posisi() - awal + n) % (len(item()) - awal) + awal

    def terpilih():
        jenis, d = pilihan()
        return d[0] if jenis == "sesi" else None

    def tanya_hapus():
        if terpilih():
            hapus.update(sesi=terpilih(), ya=False)

    def jawab_hapus(ya):
        s = hapus["sesi"]
        hapus.update(sesi=None, ya=False)
        if ya and s:
            try:
                cl.hapus_sesi(s["id"])
            except OSError:
                return
            daftar_sesi[:] = [x for x in daftar_sesi if x[0] != "sesi" or x[1][0]["id"] != s["id"]]
            pos[0] = min(pos[0], len(item()) - 1)

    def ketuk_(fungsi, *a):
        def tangani(ev):
            if ev.event_type == MouseEventType.MOUSE_UP:
                return fungsi(*a)
            return NotImplemented
        return tangani

    def judul():
        hasil = [("class:merah bold", "Claw"), ("class:judul", "Lite")]
        if cl.fitur.UPDATE["lokal"]:
            hasil.append(("class:redup", f" v{cl.fitur.UPDATE['lokal']}"))
        if ultra:
            hasil += [("", " ")] + teks_kosmik("✦ ULTRADEEP ✦")
        return hasil

    def info_model():
        effort = "effort max" if ultra else f"auto {cfg.get('auto', 'off')}"
        return f"{p['model'] or '(belum pilih model)'} · {effort}"

    def folder():
        return cl.WORKSPACE.replace(os.path.expanduser("~"), "~", 1)

    def maskot(besar=False):
        if os.environ.get("CLAWLITE_ASCII"):
            return [[("class:merah", "(\\/) (o.o) (\\/)")]]
        bingkai = URUTAN[int(time.time() / 0.26) % len(URUTAN)]
        if besar:
            piksel = piksel_kosmik(cl, bingkai, time.time()) if ultra else piksel_merah(cl, bingkai)
        else:
            piksel = piksel_sedang(bingkai, ultra)
        return _pecah(balok(piksel))

    def kartu_kepala(lebar):
        seni = maskot()
        lebar_seni = max(_lebar(b) for b in seni)
        ruang = lebar - 4 - lebar_seni - 2
        if ruang >= 16:
            teks = [judul(), [("class:redup", _pas(info_model(), ruang).rstrip())],
                    [("class:redup", ("…" + folder()[-ruang + 1:]) if len(folder()) > ruang else folder())]]
            if _lebar(teks[0]) > ruang:
                teks[0] = teks[0][:2]
            teks = [[]] * max(0, (len(seni) - len(teks)) // 2) + teks
            isi = _jejer([seni, teks], 2)
        else:
            isi = [judul(), [("class:redup", _pas(info_model(), lebar - 4).rstrip())]]
        return _kotak(isi, lebar, garis_utama)

    def kartu_angka(nama, besar, kecil, lebar):
        return _kotak([[("class:judul", _pas(besar, lebar - 4).rstrip())], [("class:redup", _pas(kecil, lebar - 4).rstrip())]],
                      lebar, garis, nama)

    def statistik(lebar, tiga=False):
        d = data()
        h, b = d["hari"], d["bulan"]
        n = 3 if tiga else 2
        w = (lebar - (n - 1)) // n
        kartu = [kartu_angka("HARI INI", angka(h["in"] + h["out"]), f"token · {uang(h)}", w),
                 kartu_angka("BULAN INI", angka(b["in"] + b["out"]), f"token · {uang(b)}", lebar - (n - 1) - w * (n - 1))]
        if tiga:
            rasio = f"{h['in'] / h['out']:.0f} : 1" if h["out"] else "-"
            kartu.append(kartu_angka("IN / OUT", rasio, f"{angka(h['in'])} / {angka(h['out'])}", w))
        return _jejer(kartu)

    def grafik(lebar, hari, tinggi=4):
        isi_data = data()["grafik"][-hari:]
        puncak = max([v for _, v in isi_data] + [1])
        kol = max(2, (lebar - 4) // hari)
        tebal = max(1, kol - 1)
        blok = " ▁▂▃▄▅▆▇█" if not os.environ.get("CLAWLITE_ASCII") else " ...:::##"
        isi = []
        for r in range(tinggi - 1, -1, -1):
            baris = []
            for i, (_, v) in enumerate(isi_data):
                isian = v / puncak * tinggi * 8
                if v and isian < 1:
                    isian = 1
                h = blok[max(0, min(8, int(round(isian - r * 8))))]
                warna = MERAH if i == hari - 1 else "#8f2a2d"
                if ultra:
                    warna = gradasi(i / max(1, hari - 1))
                baris += [(f"fg:{warna}", h * tebal), ("", " " * (kol - tebal))]
            isi.append(baris)
        if not any(v for _, v in isi_data):
            isi[len(isi) // 2] = [("class:redup", "belum ada pemakaian".center(lebar - 4).rstrip())]
        label = []
        for i, (t, _) in enumerate(isi_data):
            nama = HARI[t.tm_wday] if kol >= 3 else HARI[t.tm_wday][0]
            label.append(("class:judul" if i == hari - 1 else "class:redup", _pas(nama[:max(1, tebal)] if kol < 3 else nama, kol)))
        isi.append(label)
        nama = f"{hari} HARI" if hari == 7 else f"PEMAKAIAN {hari} HARI"
        return _kotak(isi, lebar, garis, nama, "token")

    def kotak_update(lebar):
        if not kabar() or hapus["sesi"]:
            return []
        aktif = posisi() < 0
        tombol = " ❯ Update " if aktif else " [Update] "
        dalam = lebar - 4
        ruang = dalam - get_cwidth(tombol) - 1
        aksi = klik("update")
        atas = _pas(f"Versi baru v{kabar()}", ruang)
        bawah = _pas(f"kamu pakai v{cl.fitur.UPDATE['lokal']}", dalam)
        return _kotak([[("class:judul", atas, aksi), ("", " ", aksi),
                        ("class:pilih" if aktif else "class:merah bold", tombol, aksi)],
                       [("class:redup", bawah, aksi)]], lebar, garis_utama)

    def kotak_hapus(lebar):
        dalam = lebar - 2
        nama = cl.bersih(hapus["sesi"].get("judul") or "(tanpa judul)")
        isi = [[("class:judul", _pas(" " + nama, dalam))],
               [("class:redup", _pas(" Riwayat chat hilang permanen.", dalam))],
               [("class:redup", _pas(" File di Workspace aman.", dalam))]]
        for label, ya in (("Batal", False), ("Hapus", True)):
            aktif = hapus["ya"] == ya
            isi.append([("class:pilih" if aktif else "", _pas((" ❯ " if aktif else "   ") + label, dalam),
                         ketuk_(jawab_hapus, ya))])
        return _kotak(isi, lebar, garis_utama, "HAPUS SESI?", "", rapat=True)

    def kotak_sesi(lebar, muat):
        if hapus["sesi"]:
            return kotak_hapus(lebar)
        semua = item()
        aktif_pos = posisi()
        muat = max(1, muat)
        awal = max(0, min(aktif_pos - muat // 2, len(semua) - muat))
        dalam = lebar - 2
        isi = []
        for n in range(awal, min(len(semua), awal + muat)):
            jenis, d = semua[n]
            aktif = n == aktif_pos
            tanda = " ❯ " if aktif else "   "
            ekor, sasaran = "", None
            if jenis == "sesi":
                s, tok = d
                label, sasaran = cl.bersih(s.get("judul") or "(tanpa judul)"), s
                ekor = f"{angka(tok)} · {umur(s.get('waktu'))} " if dalam >= 30 else f"{angka(tok)} "
            else:
                label = {"baru": "+ Sesi baru", "gateway": "Gateway Telegram", "setup": "Setup"}[jenis]
            ruang = dalam - len(tanda) - get_cwidth(ekor) - (1 if ekor else 0)
            kiri = tanda + _pas(label, ruang) + (" " if ekor else "")
            aksi = klik(jenis, sasaran)
            isi.append([("class:pilih" if aktif else "", kiri, aksi),
                        ("class:pilih" if aktif else "class:redup", ekor, aksi)])
        sisa = len(semua) - muat
        return _kotak(isi, lebar, garis, "SESI", f"{max(0, aktif_pos) + 1}/{len(semua)}" if sisa > 0 else "", rapat=True)

    def konteks(lebar):
        jenis, d = pilihan()
        tok = d[1] if jenis == "sesi" else 0
        pct = min(999, round(100 * tok / max(1, batas)))
        kanan = f"{pct}% · {angka(tok)}/{angka(batas)}"
        penuh = min(lebar, round(lebar * tok / max(1, batas)))
        a, b = ("#", ".") if os.environ.get("CLAWLITE_ASCII") else ("▬", "▬")
        return [[("class:redup", "Context" + " " * max(1, lebar - 7 - len(kanan)) + kanan)],
                [("class:merah", a * penuh), ("fg:#2a2c30", b * (lebar - penuh))]]

    def kaki(lebar):
        pintasan = (("n", "baru", "baru"), ("g", "gateway", "gateway"), ("s", "setup", "setup"), ("q", "keluar", "keluar"))
        if terpilih():
            pintasan = pintasan[:3] + (("d", "hapus", "hapus"),) + pintasan[3:]
            if lebar < 42:
                pintasan = tuple((k, "gw" if k == "g" else t, j) for k, t, j in pintasan)
        sela = max(1, (lebar - sum(len(k) + len(t) + 1 for k, t, _ in pintasan)) // (len(pintasan) - 1))
        baris = []
        for i, (k, t, jenis) in enumerate(pintasan):
            aksi = ketuk_(tanya_hapus) if jenis == "hapus" else klik(jenis)
            baris += ([("", " " * sela)] if i else []) + [("class:judul", k, aksi), ("class:redup", " " + t, aksi)]
        return [baris]

    def tata_hp(rows, kolom):
        lebar = kolom - 2
        kepala = kartu_kepala(lebar) if rows >= 24 else [judul(), [("class:redup", _pas(info_model(), lebar).rstrip())]]
        if rows >= 18:
            stat = statistik(lebar)
        else:
            d = data()
            stat = [[("class:redup", "hari "), ("class:judul", angka(d["hari"]["in"] + d["hari"]["out"])),
                     ("class:redup", "  bulan "), ("class:judul", angka(d["bulan"]["in"] + d["bulan"]["out"]))]]
        baru = kotak_update(lebar)
        chart = grafik(lebar, 7) if rows >= (38 if baru else 34) else []
        bawah = (konteks(lebar) if rows >= 22 else []) + kaki(lebar)
        sisa = rows - len(kepala) - len(baru) - len(stat) - len(chart) - len(bawah) - 2
        kotak = kotak_sesi(lebar, min(sisa, len(item())))
        hasil = kepala + baru + stat + chart + kotak
        return hasil + [[]] * max(0, rows - len(hasil) - len(bawah)) + bawah

    def tata_lebar(rows, kolom):
        lebar = min(kolom - 2, 130)
        kiri_w = max(34, lebar * 2 // 5)
        kanan_w = lebar - kiri_w - 2
        kepala = [judul() + [("class:redup", "  dashboard   "),
                             ("class:redup", _pas(f"{info_model()} · {folder()}", max(10, lebar - 36)).rstrip())], []]
        seni = maskot(besar=rows >= 28 or not ultra) if rows >= 22 else []
        seni = [[("", " " * max(0, (kiri_w - _lebar(b)) // 2))] + b for b in seni]
        kiri = seni + ([[]] if seni else [])
        baru = kotak_update(lebar)
        kepala += baru
        kiri += kotak_sesi(kiri_w, min(rows - len(baru) - len(kiri) - 6, len(item())))
        kanan = statistik(kanan_w, tiga=kanan_w >= 48)
        if rows >= 20:
            kanan += grafik(kanan_w, 14 if kanan_w >= 46 else 7, 6 if rows >= 30 else 4)
        kanan += [[]] + konteks(kanan_w)
        isi = _jejer([kiri, kanan], 2)
        hasil = kepala + isi + [[]] + kaki(min(lebar, 60))
        tepi = [("", " " * max(0, (kolom - 2 - lebar) // 2))]
        return [[]] * max(0, (rows - len(hasil)) // 2) + [tepi + b for b in hasil]

    def teks():
        rows, kolom = ukuran()
        baris = (tata_lebar if lebar_lebar() else tata_hp)(rows, kolom)
        hasil = []
        for i, b in enumerate(baris[:rows]):
            hasil += ([("", "\n")] if i else []) + [("", " ")] + b
        return hasil

    kb = KeyBindings()

    @kb.add("up")
    def atas(e):
        geser(-1)

    @kb.add("down")
    @kb.add("tab")
    def bawah(e):
        geser(1)

    @kb.add("enter")
    def ok(e):
        if hapus["sesi"]:
            return jawab_hapus(hapus["ya"])
        jenis, d = pilihan()
        selesai(e.app, jenis, d[0] if d else None)

    @kb.add("n")
    def baru(e):
        if not hapus["sesi"]:
            selesai(e.app, "baru")

    @kb.add("g")
    def gateway_(e):
        if not hapus["sesi"]:
            selesai(e.app, "gateway")

    @kb.add("s")
    def setup(e):
        if not hapus["sesi"]:
            selesai(e.app, "setup")

    @kb.add("d")
    @kb.add("delete")
    def hapus_(e):
        tanya_hapus()

    @kb.add("left")
    @kb.add("right")
    def samping(e):
        if hapus["sesi"]:
            geser(1)

    @kb.add("q")
    @kb.add("escape", eager=True)
    @kb.add("c-c")
    @kb.add("c-d")
    def keluar(e):
        if hapus["sesi"]:
            return jawab_hapus(False)
        selesai(e.app, "keluar")

    jendela = Window(FormattedTextControl(teks, focusable=True, show_cursor=False), always_hide_cursor=True,
                     style="bg:#0f1012" if ultra else "")
    gaya = Style.from_dict({"merah": "#8b6cff" if ultra else MERAH, "judul": f"{PUTIH} bold", "redup": ABU,
                            "garis": "#4a3f7a" if ultra else "#5a2a2c",
                            "pilih": f"bg:{'#6d4aff' if ultra else '#c92a2e'} #ffffff bold"})
    truecolor = os.environ.get("COLORTERM", "") in ("truecolor", "24bit")
    app = Application(layout=Layout(jendela), key_bindings=kb, style=gaya, full_screen=True,
                      mouse_support=not os.environ.get("CLAWLITE_NO_MOUSE"), refresh_interval=0.26,
                      erase_when_done=True, color_depth=ColorDepth.TRUE_COLOR if truecolor else None)
    app.ttimeoutlen = 0.05

    # harga OpenRouter diambil sekali di belakang kalau belum ada
    if cfg["aktif"] == "openrouter" and p["model"] not in _baca_stats()["harga_auto"] and p["key"]:
        def harga():
            try:
                simpan_harga_openrouter(_json_get(p["base_url"].rstrip("/") + "/models", {}).get("data", []))
                cache["waktu"] = 0
            except Exception:
                pass
        threading.Thread(target=harga, daemon=True).start()
    return app.run()
