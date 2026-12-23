"""Tampilan terminal interaktif ClawLite: composer, popup, dialog, log tool, status bar.

Dipakai kalau stdin/stdout itu terminal asli. Inti agent tetap di clawlite.py: modul ini cuma
mengganti hook tampilannya (sama seperti gateway.py), lalu mengembalikannya saat keluar.
Layar penuh: header kepiting diam di atas, kolom ketik di bawah, yang scroll cuma obrolannya.
Thinking dan tool tampil langsung selagi jalan, lalu diringkas jadi satu baris yang bisa dibuka.
"""
import asyncio, collections, difflib, http.client, io, json, os, re, shutil, signal, socket, sys
import textwrap, threading, time, urllib.request

import awal

from rich import box
from rich.console import Console, Group
from rich.padding import Padding
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from prompt_toolkit.application import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import ANSI as ANSI_PT, to_formatted_text
from prompt_toolkit.formatted_text.utils import split_lines
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.keys import Keys
from prompt_toolkit.input.ansi_escape_sequences import ANSI_SEQUENCES
from prompt_toolkit.layout import Layout
from prompt_toolkit.layout.containers import HSplit, VSplit, Window, ConditionalContainer
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl, UIContent, UIControl
from prompt_toolkit.layout.dimension import Dimension as D
from prompt_toolkit.layout.processors import ConditionalProcessor, PasswordProcessor, Processor, Transformation
from prompt_toolkit.layout.utils import explode_text_fragments
from prompt_toolkit.mouse_events import MouseEventType
from prompt_toolkit.output.color_depth import ColorDepth
from prompt_toolkit.patch_stdout import patch_stdout
from prompt_toolkit.styles import DynamicStyle, Style
from prompt_toolkit.utils import get_cwidth

cl = None                                    # modul clawlite, diisi jalan()

# ---------------------------------------------------------------- tema
MERAH, HIJAU, KUNING, ERROR, ABU = "#e5383b", "#5fd75f", "#ffaf00", "#ff5f5f", "#808080"
SALAH, UNGU, UNGU_TOMBOL = "#ff8a8c", "#8b6cff", "#6d4aff"

UNICODE = {"prompt": "❯", "ai": "●", "ok": "✓", "gagal": "✗", "jalan": "◉", "tunggu": "○", "garis": "─",
           "penuh": "█", "kosong": "░", "titik": "·", "silang": "✕", "sudut": "└", "tepi": "│", "bullet": "•", "info": "◆",
           "pikir": "✻", "awas": "▲", "lagi": "…", "putar": ["·", "✢", "✶", "✻", "✽", "✻", "✶", "✢"]}
ASCII = {"prompt": ">", "ai": "*", "ok": "+", "gagal": "x", "jalan": "@", "tunggu": "o", "garis": "-",
         "penuh": "#", "kosong": ".", "titik": "-", "silang": "x", "sudut": "\\", "tepi": "|", "bullet": "-", "info": "*",
         "pikir": "*", "awas": "!", "lagi": "...", "putar": ["|", "/", "-", "\\"]}
S = UNICODE

def kotak_rich():
    return box.ROUNDED if S is UNICODE else box.ASCII

def pilih_simbol():
    enc = (getattr(sys.__stdout__, "encoding", "") or "").lower().replace("-", "")
    return ASCII if os.environ.get("CLAWLITE_ASCII") or "utf" not in enc else UNICODE

# ---------------------------------------------------------------- paste
AWAL_TEMPEL = 0xF0000                        # tiap paste = 1 karakter private-use di composer
POLA_TEMPEL = re.compile("[\U000f0000-\U000ffffd]")
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b.")
BATAS_TEMPEL = 200                           # satu baris lebih panjang dari ini diringkas

def label_tempel(isi):
    return f"[ Pasted Text {len(ANSI.sub('', isi)):,} Char ]"

class Tempelan:
    def __init__(self):
        self.isi, self.nomor = {}, 0

    def simpan(self, payload):
        kode = chr(AWAL_TEMPEL + self.nomor)
        self.nomor = (self.nomor + 1) % 0xFFF0
        self.isi[kode] = payload
        return kode

    def utuh(self, teks):                    # satu kali lewat: isi paste gak pernah diurai ulang
        return POLA_TEMPEL.sub(lambda m: self.isi.get(m.group(0), m.group(0)), teks)

    def ringkas(self, teks):
        return POLA_TEMPEL.sub(lambda m: label_tempel(self.isi[m.group(0)]) if m.group(0) in self.isi else m.group(0), teks)

    def segmen(self, teks):
        """Buat disimpan ke riwayat: string biasa dan {"p": payload}."""
        hasil = []
        for bagian in re.split("([\U000f0000-\U000ffffd])", teks):
            if bagian in self.isi:
                hasil.append({"p": self.isi[bagian]})
            elif bagian:
                hasil.append(bagian)
        return hasil

    def dari_segmen(self, segmen):
        return "".join(self.simpan(x["p"]) if isinstance(x, dict) else POLA_TEMPEL.sub("", x) for x in segmen)

class TampilTempel(Processor):
    """Karakter penanda ditampilkan sebagai label, kursor tetap melompatinya sebagai satu unit."""
    def __init__(self, tempelan):
        self.t = tempelan

    def apply_transformation(self, ti):
        asli = explode_text_fragments(ti.fragments)
        baru, peta, geser = [], [], 0
        for gaya, huruf, *sisa in asli:
            peta.append(geser)
            if huruf in self.t.isi:
                label = label_tempel(self.t.isi[huruf])
                baru.append((gaya + " class:tempel", label))
                geser += len(label)
            else:
                baru.append((gaya, huruf, *sisa))
                geser += 1
        peta.append(geser)
        n = len(peta) - 1

        def ke_tampil(i):
            return peta[i] if i <= n else peta[n] + i - n

        def ke_sumber(j):
            if j >= peta[n]:
                return n + j - peta[n]
            for i in range(n, -1, -1):
                if peta[i] <= j:
                    return i
            return 0

        return Transformation(explode_text_fragments(baru), source_to_display=ke_tampil, display_to_source=ke_sumber)

# ---------------------------------------------------------------- markdown streaming
POLA_INLINE = re.compile(r"(`[^`]+`)|(\*\*[^*]+\*\*)|(__[^_]+__)|(?<![\w*])(\*[^*\s][^*]*\*)(?![\w*])"
                         r"|(?<![\w_])(_[^_\s][^_]*_)(?![\w_])|(\[[^\]]+\]\([^)\s]+\))")

def inline(teks, gaya=""):
    hasil, akhir = Text(style=gaya), 0
    for m in POLA_INLINE.finditer(teks):
        hasil.append(teks[akhir:m.start()])
        x = m.group(0)
        if m.group(1):
            hasil.append(x[1:-1], style=f"{KUNING}")
        elif m.group(2) or m.group(3):
            hasil.append_text(inline(x[2:-2], "bold"))
        elif m.group(4) or m.group(5):
            hasil.append(x[1:-1], style="italic")
        else:
            nama, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", x).groups()
            hasil.append(nama, style="underline")
            hasil.append(f" ({url})", style=ABU)
        akhir = m.end()
    hasil.append(teks[akhir:])
    return hasil

class Markdown:
    """Baris demi baris. Blok kode dan tabel ditahan sampai utuh; yang belum selesai aman di-flush."""
    MAKS_KODE = 15

    def __init__(self, penuh=False, simpan_kode=None):
        self.penuh, self.simpan_kode = penuh, simpan_kode
        self.kode, self.bahasa, self.tabel, self.pagar = None, "", [], ""

    def baris(self, teks):
        if self.kode is not None:
            if teks.strip().startswith(self.pagar) and not teks.strip()[len(self.pagar):].strip():
                return self.tutup_kode()
            self.kode.append(teks)
            return []
        m = re.match(r"\s*(`{3,}|~{3,})\s*([\w+#.-]*)", teks)
        if m:
            keluar = self.tutup_tabel()
            self.kode, self.pagar, self.bahasa = [], m.group(1), m.group(2)
            return keluar
        if teks.strip().startswith("|") and teks.strip().count("|") >= 2:
            self.tabel.append(teks.strip())
            return []
        return self.tutup_tabel() + [self.satu(teks)]

    def satu(self, teks):
        m = re.match(r"(#{1,6})\s+(.*)", teks)
        if m:
            return inline(m.group(2), f"bold {aksen()}" if len(m.group(1)) <= 2 else "bold")
        if re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", teks):
            return Text(S["garis"] * 24, style=ABU)
        m = re.match(r"\s*>\s?(.*)", teks)
        if m:
            return Text(S["tepi"] + " ", style=ABU) + inline(m.group(1), "italic")
        m = re.match(r"(\s*)[-*+]\s+(\[[ xX]\]\s+)?(.*)", teks)
        if m:
            tanda = S["bullet"] if not m.group(2) else S["ok"] if "x" in m.group(2).lower() else S["tunggu"]
            return Text.assemble((m.group(1) + tanda + " ", aksen()), inline(m.group(3)))
        m = re.match(r"(\s*)(\d+[.)])\s+(.*)", teks)
        if m:
            return Text.assemble((m.group(1) + m.group(2) + " ", aksen()), inline(m.group(3)))
        return inline(teks)

    def tutup_kode(self):
        isi, bahasa, self.kode = "\n".join(self.kode), self.bahasa, None
        if self.simpan_kode:
            self.simpan_kode(bahasa, isi)
        baris = isi.split("\n")
        tampil = baris if self.penuh or len(baris) <= self.MAKS_KODE else baris[:10]
        keluar = [Text(f"  {bahasa or 'kode'}", style=f"{ABU} italic"),
                  Syntax("\n".join(tampil), bahasa or "text", theme="ansi_dark", word_wrap=True,
                         background_color="default", padding=(0, 2))]
        if len(tampil) < len(baris):
            keluar.append(Text(f"  {S['lagi']} {len(baris) - len(tampil)} baris lagi (/logs buat liat semua)", style=ABU))
        return keluar

    def tutup_tabel(self):
        baris, self.tabel = self.tabel, []
        if not baris:
            return []
        sel = [[c.strip() for c in b.strip("|").split("|")] for b in baris]
        if len(sel) < 2 or not all(re.fullmatch(r":?-{1,}:?", c) for c in sel[1] if c):
            return [inline(b) for b in baris]
        t = Table(box=box.SIMPLE_HEAD if S is UNICODE else box.ASCII2, header_style="bold", pad_edge=False, show_edge=False)
        for judul in sel[0]:
            t.add_column(inline(judul), overflow="fold")
        for b in sel[2:]:
            t.add_row(*[inline(c) for c in (b + [""] * len(sel[0]))[:len(sel[0])]])
        return [t]

    def selesai(self):
        keluar = self.tutup_kode() if self.kode is not None else []
        return keluar + self.tutup_tabel()

# ---------------------------------------------------------------- hook untuk inti agent
def cek_batal():
    if UI and UI.batal_flag:
        raise KeyboardInterrupt

class Status:
    """Pengganti Spinner: cuma nyimpen label, yang gambar animasinya area hidup."""
    def __init__(self, ui):
        self.ui, self.kunci, self.label = ui, threading.RLock(), ""

    def mulai(self, label=None):
        if label is None:
            self.label = "Thinking"
        elif label != "Running":             # "Running" dari inti: pertahankan label tool yang lebih spesifik
            self.label = label
        self.ui.segarkan()

    def stop(self):
        pass

    def hapus(self):
        pass

class Konsol:
    """Pengganti console Rich: semua cetakan jadi baris utuh di atas composer."""
    def __init__(self, ui):
        self.ui, self.bisu = ui, False
        self.is_terminal = True

    @property
    def width(self):
        return self.ui.kolom()

    def print(self, *apa, **kw):
        if not self.bisu:
            self.ui.cetak(*apa, **kw)

    def clear(self):
        self.ui.bersihkan_layar()

class Layar:
    """Satu jawaban streaming: thinking di kotak hidup, teksnya langsung masuk chat."""
    def __init__(self, label, show_think, verbose=False):
        self.label, self.show, self.verbose = label, show_think, verbose
        self.sisa, self.mode, self.md = "", None, None
        self.tanda = None                        # nomor blok pertama jawaban ini, buat buang()

    def _tandai(self):
        if self.tanda is None:
            self.tanda = UI.nomor

    def tulis(self, mode, teks):
        cek_batal()
        teks = cl.bersih(teks).replace("\t", "    ")
        if not teks:
            return
        self._tandai()
        if mode == "think":
            UI.status.label = "Thinking"
            if self.mode:
                self._tutup_teks()
            if UI.pikir is None:
                UI.pikir = {"t0": time.time(), "teks": "", "tampil": self.show}
            UI.pikir["teks"] += teks
            UI.segarkan()
            return
        self.tutup_pikir()
        UI.tutup_grup()
        UI.status.label = "Preparing response"
        if not self.mode:
            teks = teks.lstrip("\n")
            if not teks:
                return
            self.mode, self.sisa = "teks", ""
            self.md = Markdown(self.verbose, UI.simpan_kode)
            UI.cetak("")
            UI.cetak(Text(f"{S['ai']} ", style=aksen()) + Text(self.label, style=f"bold {aksen()}"))
        self.sisa += teks
        UI.alir += len(teks)
        *utuh, self.sisa = self.sisa.split("\n")
        keluar = []
        for b in utuh:
            keluar += self.md.baris(b)
        if keluar:
            UI.cetak_banyak(keluar)
        if self.md.kode is not None:
            UI.hidup, UI.hidup_gaya = f"{S['lagi']} nulis kode, {len(self.md.kode)} baris", "class:redup"
        else:
            UI.hidup, UI.hidup_gaya = self.sisa, ""
        UI.segarkan()

    def tutup_pikir(self):
        p, UI.pikir = UI.pikir, None
        if not p:
            return
        detik = max(1, round(time.time() - p["t0"]))
        isi = samarkan(p["teks"].strip())[:20000]
        UI.tambah_lipat(Text(f"{S['ok']} ", style=HIJAU) + Text(f"Berpikir {S['titik']} {cl.lama_teks(detik)}", style=ABU),
                        [Text(isi, style="italic " + ABU)])
        UI.logs.append({"nama": "thinking", "sasaran": cl.lama_teks(detik), "ok": True, "durasi": detik, "args": {},
                        "output": isi, "diff": []})

    def _tutup_teks(self):
        if self.mode:
            keluar = self.md.baris(self.sisa) if self.sisa else []
            keluar += self.md.selesai()
            UI.hidup = ""
            if keluar:
                UI.cetak_banyak(keluar)
        self.mode, self.sisa = None, ""

    def selesai(self):
        if UI is None:
            return
        self.tutup_pikir()
        self._tutup_teks()
        UI.hidup, self.tanda = "", None
        UI.segarkan()

    def buang(self):
        """Koneksi putus di tengah: hapus potongan jawaban, nanti diulang dari awal."""
        if UI is None:
            return
        UI.pikir, UI.hidup = None, ""
        self.mode, self.sisa, self.md = None, "", None
        if self.tanda is not None:
            UI.buang_sejak(self.tanda)
        self.tanda = None

    def siapkan(self, nama):
        cek_batal()
        self._tandai()
        self.tutup_pikir()
        self._tutup_teks()
        UI.status.label = LABEL_TOOL.get(nama, "Preparing response")
        UI.segarkan()

LABEL_TOOL = {"write_file": "Writing files", "append_file": "Writing files", "edit_file": "Editing code",
              "read_file": "Reading files", "list_dir": "Reading files", "search_files": "Searching files",
              "run_shell": "Running command", "run_background": "Running command", "web_search": "Searching the web",
              "web_fetch": "Fetching webpage", "check_code": "Checking code", "update_tasks": "Planning",
              "undo": "Editing code"}
POLA_TES = re.compile(r"\b(pytest|unittest|jest|vitest|test|tests)\b|go test|cargo test|npm (run )?test")
TOOL_FILE = ("write_file", "append_file", "edit_file", "undo")
TOOL_BACA = {"read_file": "file", "list_dir": "folder", "search_files": "pencarian", "read_skill": "skill"}
LABEL_TOOL.update(spawn_agents="Running subagents", read_skill="Reading skill", install_skill="Installing skill",
                  install_plugin="Installing plugin", github="GitHub", view_image="Looking at image",
                  searching_previous_context="Searching past chats", read_guide="Reading guide")

def rahasia():
    try:
        return cl.rahasia()
    except (OSError, ValueError):
        return []

def samarkan(teks):
    for r in rahasia():
        teks = teks.replace(r, "••••")
    return teks

def isi_file(rel):
    try:
        path = cl.di_workspace(rel)
        if not os.path.isfile(path) or os.path.getsize(path) > 1024 * 1024:
            return None
        with open(path, "rb") as f:
            data = f.read()
        return None if b"\0" in data else data.decode("utf-8", "replace")
    except (OSError, ValueError):
        return None

def buat_diff(lama, baru):
    """Return (baris diff, jumlah tambah, jumlah hapus) dari isi asli sebelum & sesudah."""
    baris = list(difflib.unified_diff((lama or "").splitlines(), (baru or "").splitlines(), lineterm="", n=2))[2:]
    return (baris, sum(b.startswith("+") for b in baris), sum(b.startswith("-") for b in baris))

def gaya_diff(baris):
    if baris.startswith("+"):
        return HIJAU
    if baris.startswith("-"):
        return ERROR
    return ABU

def keluaran_live(baris):
    """Dipanggil inti tiap ada satu baris output command."""
    ui = UI
    alat = ui.alat if ui else None
    if alat is not None:
        alat["output"].append(samarkan(cl.bersih(baris.rstrip("\r\n")))[:400])

def _satu_baris(teks, batas):
    teks = " ".join(teks.split())
    return teks if len(teks) <= batas else teks[:batas - len(S["lagi"])] + S["lagi"]

def blok_alat(name, sasaran, ok, teks, durasi, diff, ada_dulu, args):
    """Return (kepala, isi) untuk blok ringkas satu tool yang sudah beres."""
    kepala = Text()
    kepala.append(f"{S['ok'] if ok else S['silang']} ", style=HIJAU if ok else SALAH)
    gaya = ABU if ok else SALAH
    m = re.match(r"exit=(-?\d+)", teks)
    badan = teks[m.end():].strip("\n") if m else teks
    if teks == "Ditolak user.":
        kepala.append(f"{name} ditolak", style=gaya)
        return kepala, [Text(sasaran, style=ABU)]
    if not ok:
        akhir = [b for b in badan.splitlines() if b.strip()]
        alasan = _satu_baris(akhir[-1] if akhir else (f"exit {m.group(1)}" if m else "error"), 60)
        kepala.append(f"{name} gagal {S['titik']} {alasan}", style=gaya)
    elif name in ("run_shell", "run_background"):
        kepala.append(f"executed {name} {S['titik']} {_satu_baris(sasaran, 40)}", style=gaya)
        if durasi >= 1:
            kepala.append(f" {S['titik']} {cl.lama_teks(durasi)}", style=gaya)
    elif name in TOOL_FILE:
        kata = {"write_file": "Edit" if ada_dulu else "Tulis", "append_file": "Tambah", "edit_file": "Edit",
                "undo": "Undo"}[name]
        kepala.append(f"{kata} {sasaran}", style=gaya)
        if diff[1] or diff[2]:
            kepala.append(f" (+{diff[1]} -{diff[2]})", style=gaya)
    elif name == "web_search":
        jml = len(re.findall(r"(?m)^\d+\. ", teks))
        kepala.append(f"executed web_search {S['titik']} {jml} hasil", style=gaya)
    else:
        kepala.append(f"executed {name} {S['titik']} {_satu_baris(sasaran, 40)}", style=gaya)

    isi = []
    if name in ("run_shell", "run_background"):
        isi.append(Text("$ " + samarkan(cl.bersih(args.get("command", "")))[:2000], style="bold"))
    elif sasaran:
        isi.append(Text(sasaran, style=ABU))
    if diff[0]:
        baris = [b for b in diff[0] if not b.startswith("@@")]
        for b in baris[:200]:
            isi.append(Text(samarkan(cl.bersih(b))[:400], style=gaya_diff(b)))
        if len(baris) > 200:
            isi.append(Text(f"{S['lagi']} {len(baris) - 200} baris lagi (/logs)", style=ABU))
    else:
        baris = samarkan(cl.bersih(badan)).splitlines() or ["(tanpa output)"]
        if len(baris) > 60:
            baris = [f"{S['lagi']} {len(baris) - 60} baris sebelumnya (/logs)"] + baris[-60:]
        isi.append(Text("\n".join(b[:400] for b in baris), style=ABU if ok else SALAH))
    return kepala, isi

def jumlah_tugas(args):
    t = args.get("tasks")
    n = len([x for x in (t.splitlines() if isinstance(t, str) else t or []) if str(x).strip()])
    return f"{min(n, cl.fitur.MAX_SUB)} subagent"

def pakai_tool(name, args, cfg):
    cek_batal()
    ui = UI
    t0 = time.time()
    perintah = str(args.get("command") or "")
    sasaran = str(args.get("path") or perintah or args.get("query") or args.get("url") or args.get("id")
                  or args.get("source") or args.get("name") or args.get("topic") or args.get("action") or "")
    if name == "spawn_agents":
        sasaran = jumlah_tugas(args)
    sasaran = samarkan(" ".join(cl.bersih(sasaran).split()))
    label = "Running tests" if name == "run_shell" and POLA_TES.search(perintah) else LABEL_TOOL.get(name, name)
    ui.status.label, ui.args_kini, ui.hidup = label, (name, args), ""
    if name not in TOOL_BACA:
        ui.tutup_grup()
    if name not in TOOL_BACA and name not in ("update_tasks", "spawn_agents"):
        ui.alat = {"nama": name, "sasaran": sasaran, "cmd": samarkan(cl.bersih(perintah)),
                   "output": collections.deque(maxlen=200), "t0": t0}
    ui.segarkan()
    lama = isi_file(str(args["path"])) if name in TOOL_FILE and args.get("path") else None
    ada_dulu = lama is not None
    ui.konsol.bisu = True
    try:
        hasil = cl.jalankan(name, args, cfg.get("auto", "off"))
    except KeyError as e:
        hasil = f"Error: parameter {e} kurang"
    except Exception as e:
        hasil = f"Error: {e}"
    finally:
        ui.konsol.bisu = False
        ui.alat, ui.args_kini, ui.ultra = None, None, None
    cek_batal()
    durasi = time.time() - t0
    teks = str(hasil)
    m = re.match(r"exit=(-?\d+)", teks)
    ok = not (teks.startswith(("Error", "Gagal", "Masalah", "Ditolak")) or bool(m and m.group(1) != "0"))
    diff = ([], 0, 0)
    if name in TOOL_FILE and ok and args.get("path"):
        diff = buat_diff(lama, isi_file(str(args["path"])))
    catatan = {"nama": name, "sasaran": sasaran, "ok": ok, "durasi": durasi,
               "args": {k: samarkan(cl.bersih(v))[:4000] for k, v in args.items()},
               "output": samarkan(cl.bersih(teks))[:20000], "diff": diff[0]}
    ui.logs.append(catatan)

    if name == "update_tasks" and ok:
        ui.muat_tasks()
        return hasil
    if name in TOOL_BACA and ok:
        ui.grup.append((name, sasaran, catatan["output"]))
        ui.segarkan()
        if cfg.get("verbose"):
            ui.tutup_grup()
        return hasil
    ui.tutup_grup()
    kepala, isi = blok_alat(name, sasaran, ok, teks, durasi, diff, ada_dulu, args)
    if name in TOOL_FILE and ok:
        ui.tambah_tulis(kepala, isi, bool(cfg.get("verbose")))
    else:
        ui.tambah_lipat(kepala, isi, bool(cfg.get("verbose")))
    ui.segarkan()
    return hasil

def izin(judul="", detail=""):
    ui = UI
    nama, args = ui.args_kini or ("", {})
    aksi = {"run_shell": "jalanin command shell", "run_background": "jalanin command di background",
            "edit_file": "ngedit file", "write_file": "nulis file", "append_file": "nambah isi file",
            "undo": "balikin file ke versi sebelumnya"}.get(nama, judul.lower() or "melakukan aksi")
    baris, awas = [], ""
    if nama in ("run_shell", "run_background"):
        perintah = str(args.get("command", detail))
        baris = [(b, "") for b in cl.bersih(perintah).split("\n")]
        try:
            from gateway import RISIKO
            if RISIKO.search(perintah):
                awas = "Berisiko: bisa hapus file, akses internet, atau keluar Workspace."
        except ImportError:
            pass
        if cl.WEB_DIBACA:
            awas = (awas + " Giliran ini udah baca web, jadi ditanya lagi.").strip()
    elif nama == "edit_file":
        lama = isi_file(str(args.get("path", "")))
        if lama is not None and args.get("old"):
            baris = [(b, gaya_diff(b)) for b in buat_diff(lama, lama.replace(args["old"], args.get("new", "")))[0]]
    if not baris:
        baris = [(b, "") for b in cl.bersih(detail).split("\n")] if detail else []
    target = str(args.get("path") or "") if nama not in ("run_shell", "run_background") else "folder Workspace"
    return ui.dialog_izin(f"ClawLite mau {aksi}.", nama or judul, target, baris, awas)

def izin_tulis(judul, isi):
    ui = UI
    nama, args = ui.args_kini or ("write_file", {})
    rel = str(args.get("path", ""))
    lama = isi_file(rel)
    baru = (lama or "") + isi if nama == "append_file" else isi
    baris = [(b, gaya_diff(b)) for b in buat_diff(lama, baru)[0]]
    awas = "File lama bakal ditimpa." if lama is not None and nama == "write_file" else ""
    return ui.dialog_izin(f"ClawLite mau {'nambah isi' if nama == 'append_file' else 'nulis'} file.", nama, rel, baris, awas)

def tanya_user(a):
    pertanyaan = " ".join(cl.bersih(a["question"]).split())[:300]
    opsi = [re.sub(r"^\s*(\d+[.)]|[-*•])\s+", "", cl.bersih(o)).strip()[:80]
            for o in str(a.get("options") or "").splitlines()]
    opsi = [o for o in opsi if o and not o.lower().startswith("lainnya")][:6]
    UI.tutup_grup()
    jawab = UI.dialog_tanya(pertanyaan, opsi, bool(a.get("multi")) and len(opsi) > 1)
    if not jawab:
        return cl.BATAL
    UI.cetak(Text(f"{S['ai']} ", style=aksen()) + Text(pertanyaan, style="bold"))
    UI.cetak(Text(f"  {S['sudut']} Lo jawab: {jawab}"))
    return "Jawaban user: " + jawab

def tanya_pilihan(judul, opsi):
    """Izin subagent/skill/plugin: pilihan tetap, default di yang terakhir (nolak)."""
    UI.tutup_grup()
    d = {"jenis": "tanya", "judul": cl.bersih(judul)[:1500], "pilihan": [cl.bersih(o)[:60] for o in opsi],
         "posisi": len(opsi) - 1, "status": "Waiting for approval"}
    n = UI._tunggu(d)
    if n is not None:
        UI.cetak(Text(f"{S['ai']} ", style=aksen()) + Text(f"{d['judul'].splitlines()[0]} -> {opsi[n]}"))
    return n

def pilih_menu(judul, opsi, aktif=None):
    """Pop-up pilihan: hilang setelah dipilih, gak ninggalin apa-apa di chat."""
    d = {"jenis": "tanya", "judul": cl.bersih(judul), "pilihan": [cl.bersih(o)[:60] for o in opsi],
         "posisi": len(opsi) - 1 if aktif is None else aktif, "status": "Waiting for user response"}
    return UI._tunggu(d)

def pilih_model(daftar, aktif):
    return UI.dialog_model(daftar, aktif)

def konfirmasi_ultra():
    return pilih_menu(cl.PERINGATAN_ULTRA, ["Aktifkan", "Batalkan"]) == 0

def konfirmasi_auto_all():
    return pilih_menu("Aktifkan AUTO ALL?\n\n" + cl.PERINGATAN_AUTO_ALL, ["Lanjutkan", "Batalkan"]) == 0

def animasi_ultra(nyala):
    UI.animasi(nyala)

def ultra_spawn(skor, alasan, tugas):
    ui = UI
    ui.tutup_grup()
    try:
        skor = max(1, min(10, int(skor)))
    except (TypeError, ValueError):
        skor = 0
    d = {"skor": skor, "alasan": samarkan(" ".join(cl.bersih(alasan).split()))[:300],
         "tugas": [samarkan(" ".join(cl.bersih(t).split()))[:90] for t in tugas], "selesai": set(), "gagal": set()}
    ui.ultra = d
    ui.tambah({"ultra": d})

def ultra_progres(tugas, selesai, gagal):
    d = UI.ultra
    if d is not None:
        d["selesai"], d["gagal"] = set(selesai), set(gagal)
        UI.sentuh_ultra(d)

def info(pesan, gaya="dim"):
    UI.tutup_grup()
    UI.cetak(Text(pesan, style=gaya))
    if "dipadatkan" in pesan:
        UI.toast("Context dipadatkan", "info")

def tampil_tasks():
    UI.cetak_tasks(cl.baca(cl.TASKS))

def tulis_mentah(teks):
    """Buat urutan escape (clipboard OSC 52): langsung ke output aplikasi."""
    def kirim():
        UI.app.output.write_raw(teks)
        UI.app.output.flush()
    UI.di_loop(kirim)

def tanya_teks(pesan="", is_password=False, **_):
    """Pengganti prompt_toolkit.prompt di inti: isian di dalam aplikasi (key, URL, dll)."""
    judul = pesan if isinstance(pesan, str) else "Isi:"
    jawab = UI.dialog_isian(cl.bersih(judul).strip(), bool(is_password))
    if jawab is None:
        raise KeyboardInterrupt
    return jawab

def banner(cfg):
    """Info provider/model udah ada di header tetap."""
    UI.hitung_info()

def bungkus_padatkan(asli):
    def padatkan(*a, **kw):
        UI.status.label = "Compacting context"
        UI.segarkan()
        return asli(*a, **kw)
    return padatkan

def bungkus_set_api(asli):
    def set_api(cfg, nama=""):
        if not nama:
            semua = list(cl.PRESETS) + [n for n in cfg["providers"] if n not in cl.PRESETS]
            n = UI.dialog_daftar("Ganti provider", semua + ["custom (OpenAI-compatible)"],
                                 semua.index(cfg["aktif"]) if cfg["aktif"] in semua else 0)
            if n is None:
                return False
            nama = semua[n] if n < len(semua) else "custom"
        return asli(cfg, nama)
    return set_api

def ringkasan(detik, jml_tool):
    UI.tutup_grup()
    UI.commit_tasks()
    bagian = [f"Selesai {cl.lama_teks(detik)}"]
    u = cl.USAGE
    if u.get("in"):
        bagian.append(f"in {awal.angka(u['in'])}")
    if u.get("out"):
        bagian.append(f"out {awal.angka(u['out'])}")
    if u.get("cache"):
        bagian.append(f"cache {awal.angka(u['cache'])}")
    if jml_tool:
        bagian.append(f"{jml_tool} tool")
    UI.cetak(Text(f" {S['titik']} ".join(bagian), style=ABU))

# ---------------------------------------------------------------- koneksi yang bisa diputus
def catat_soket(kelas):
    class Koneksi(kelas):
        def connect(self):
            super().connect()
            if UI and threading.current_thread() is UI.utas_kerja:
                UI.soket = self.sock
    return Koneksi

class BukaHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(catat_soket(http.client.HTTPConnection), req)

class BukaHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(catat_soket(http.client.HTTPSConnection), req, context=self._context)

# ---------------------------------------------------------------- file reference
RAHASIA_NAMA = re.compile(r"(^\.)|(^config\.json$)|(^telegram\.json$)|\.(pem|key|p12|pfx|keystore|session)$"
                          r"|id_rsa|id_ed25519|secret|credential|passw|(?<![a-z])tokens?(?![a-z])", re.I)
LEWATI = {"node_modules", "__pycache__", "venv", ".git", "dist", "build"}

def indeks_file(maks=2000, dalam=6):
    hasil = []
    for akar, awalan in ((cl.WORKSPACE, ""), (cl.SHARED, "Shared File/")):
        antre = collections.deque([("", 0)])
        while antre and len(hasil) < maks:
            rel, d = antre.popleft()
            try:
                isi = sorted(os.scandir(os.path.join(akar, rel)), key=lambda e: e.name.lower())
            except OSError:
                continue
            for e in isi:
                if len(hasil) >= maks:
                    break
                if RAHASIA_NAMA.search(e.name) or e.is_symlink() or any(ord(c) < 32 for c in e.name):
                    continue
                sub = f"{rel}/{e.name}" if rel else e.name
                if e.is_dir(follow_symlinks=False):
                    if e.name in LEWATI:
                        continue
                    hasil.append(awalan + sub + "/")
                    if d + 1 < dalam:
                        antre.append((sub, d + 1))
                else:
                    hasil.append(awalan + sub)
    return hasil

def saring_file(semua, cari):
    cari = cari.lower().strip('"')
    if not cari:
        return sorted(semua, key=lambda p: (p.count("/"), p.lower()))[:50]
    def nilai(p):
        kecil, nama = p.lower(), p.rstrip("/").rsplit("/", 1)[-1].lower()
        if nama.startswith(cari):
            return 0
        if cari in kecil:
            return 1
        huruf = iter(kecil)
        return 2 if all(c in huruf for c in cari) else 9
    cocok = [(nilai(p), len(p), p) for p in semua]
    return [p for n, _, p in sorted(cocok) if n < 9][:50]

def catatan_mention(teks):
    ada = []
    for m in re.finditer(r'(?<![\w@])@(?:"([^"\n]+)"|([^\s"]+))', teks):
        rel = (m.group(1) or m.group(2)).rstrip(".,;:!?)")
        akar = cl.SHARED if rel.startswith("Shared File/") else cl.WORKSPACE
        sisa = rel[len("Shared File/"):] if rel.startswith("Shared File/") else rel
        akar = os.path.realpath(akar)
        path = os.path.realpath(os.path.join(akar, sisa))
        if sisa and (path.startswith(akar + os.sep)) and os.path.exists(path) and not RAHASIA_NAMA.search(os.path.basename(path)):
            ada.append(rel)
    ada = list(dict.fromkeys(ada))[:20]
    return ("\n\n(ClawLite: user menunjuk path berikut. Baca pakai read_file/list_dir kalau perlu: "
            + ", ".join(json.dumps(x, ensure_ascii=False) for x in ada) + ")") if ada else ""

def daftar_perintah():
    """Dari BANTUAN, biar cuma command yang beneran ada."""
    hasil = {}
    for b in cl.BANTUAN.splitlines():
        m = re.match(r"(/[a-z-]+)(?: (?:N|all|on/off))?\s{2,}(.*)", b)
        if m and m.group(1) not in hasil:
            hasil[m.group(1)] = m.group(2)
    for n, d in cl.fitur.daftar_skill().items():
        hasil.setdefault("/" + n, "skill: " + d["desk"][:50])
    return hasil

def aksen():
    return UNGU if cl is not None and cl.ULTRA else MERAH

def ke_baris(teks_ansi):
    """String ANSI hasil rich jadi daftar baris fragmen prompt_toolkit."""
    hasil = []
    for baris in split_lines(to_formatted_text(ANSI_PT(teks_ansi))):
        rapat = []
        for gaya, huruf, *_ in baris:
            if rapat and rapat[-1][0] == gaya:
                rapat[-1][1].append(huruf)
            elif huruf:
                rapat.append((gaya, [huruf]))
        hasil.append([(g, "".join(h)) for g, h in rapat])
    if hasil and not hasil[-1]:
        hasil.pop()
    return hasil

def lebar_teks(fragmen):
    return sum(get_cwidth(x[1]) for x in fragmen)

def potong(teks, lebar):
    if get_cwidth(teks) <= lebar:
        return teks
    while teks and get_cwidth(teks) > lebar - len(S["lagi"]):
        teks = teks[:-1]
    return teks + S["lagi"]

def kotak(judul, isi, lebar, gaya="class:aksen"):
    """Bingkai pop-up. isi: daftar baris, tiap baris daftar fragmen (boleh bawa mouse handler)."""
    sudut = ("╭", "╮", "╰", "╯", "─", "│") if S is UNICODE else ("+", "+", "+", "+", "-", "|")
    dalam = max(8, lebar - 4)
    judul = potong(judul, dalam - 2)
    hasil = [(gaya, sudut[0] + sudut[4] + " "), (gaya + " bold", judul),
             (gaya, " " + sudut[4] * max(0, lebar - 5 - get_cwidth(judul)) + sudut[1] + "\n")]
    for baris in isi:
        hasil.append((gaya, sudut[5] + " "))
        sisa = dalam
        for f in baris:
            teks = f[1]
            if get_cwidth(teks) > sisa:
                teks = potong(teks, sisa)
            sisa = max(0, sisa - get_cwidth(teks))
            hasil.append((f[0], teks, *f[2:]))
        hasil += [("", " " * sisa), (gaya, " " + sudut[5] + "\n")]
    hasil.append((gaya, sudut[2] + sudut[4] * max(0, lebar - 2) + sudut[3]))
    return hasil

def lipat_teks(teks, lebar):
    hasil = []
    for par in teks.split("\n"):
        hasil += textwrap.wrap(par, max(8, lebar)) or [""]
    return hasil

def ketuk(fungsi):
    """Mouse handler buat fragmen: jalan pas tombol dilepas (ketuk di HP)."""
    def tangani(ev):
        if ev.event_type != MouseEventType.MOUSE_UP:
            return NotImplemented
        fungsi()
    return tangani

class KontrolChat(UIControl):
    """Area obrolan: scroll diatur sendiri, biar header dan kolom ketik gak ikut geser."""
    def __init__(self, ui):
        self.ui = ui

    def is_focusable(self):
        return False

    def create_content(self, width, height):
        baris = self.ui.isi_chat(width, height)
        return UIContent(get_line=lambda i: baris[i] if i < len(baris) else [], line_count=len(baris),
                         show_cursor=False)

    def mouse_handler(self, ev):
        jenis = ev.event_type
        if jenis == MouseEventType.SCROLL_UP:
            self.ui.gulir_chat(3)
        elif jenis == MouseEventType.SCROLL_DOWN:
            self.ui.gulir_chat(-3)
        elif jenis == MouseEventType.MOUSE_UP:
            self.ui.ketuk_baris(ev.position.y)
        elif jenis != MouseEventType.MOUSE_DOWN:
            return NotImplemented

class KontrolPopup(FormattedTextControl):
    """Sama seperti teks biasa, tapi usapan/scroll diterusin ke isi pop-up."""
    def __init__(self, teks, gulir, **kw):
        super().__init__(teks, **kw)
        self.gulir = gulir

    def mouse_handler(self, ev):
        if ev.event_type == MouseEventType.SCROLL_UP:
            return self.gulir(-2)
        if ev.event_type == MouseEventType.SCROLL_DOWN:
            return self.gulir(2)
        return super().mouse_handler(ev)

# ---------------------------------------------------------------- transisi UltraDeep
LAMA_NYALA, LAMA_MATI = 3.1, 0.7

def acak(*n):
    x = 2166136261
    for i in n:
        x = ((x ^ i) * 16777619) & 0xFFFFFFFF
    return x ^ (x >> 13)

def bingkai_transisi(t, nyala, baris_layar, rows, kolom):
    """Satu frame animasi. baris_layar: teks polos isi layar sebelumnya."""
    kosong = [[("", "")] for _ in range(rows)]

    def layar(y):
        return potong(baris_layar[y], kolom - 1) if y < len(baris_layar) else ""

    def tengah(isi, atas=None):
        hasil = [list(x) for x in kosong]
        atas = max(0, (rows - len(isi)) // 2) if atas is None else atas
        for i, b in enumerate(isi):
            if atas + i < rows:
                hasil[atas + i] = [("", " " * max(0, (kolom - lebar_teks(b)) // 2))] + b
        return hasil

    def pecah(fragmen):
        baris = [[]]
        for gaya, teks, *_ in fragmen:
            bagian = teks.split("\n")
            for i, x in enumerate(bagian):
                if i:
                    baris.append([])
                if x:
                    baris[-1].append((gaya, x))
        return baris

    def sapuan(maju, dari, ke, redup):
        y = int(maju * (rows + 1))
        hasil = []
        for r in range(rows):
            if r == y:
                potongan = max(1, kolom // 12)
                hasil.append([(f"fg:{awal.gradasi(i / 11)} bold", ("━" if S is UNICODE else "=") * potongan)
                              for i in range(12)])
            else:
                warna = ke(r) if r < y else dari(r)
                if r > y:
                    warna = awal.campur(warna, "#101014", redup)
                hasil.append([(f"fg:{warna}", layar(r))])
        return hasil

    merah = lambda r: MERAH
    ungu = lambda r: awal.gradasi(r / max(1, rows))
    if not nyala:
        return sapuan(t / LAMA_MATI, ungu, merah, 0.3)
    if t < 0.9:
        return sapuan(t / 0.9, merah, ungu, t / 0.9 * 0.7)
    if t < 1.4:
        return tengah(pecah(awal.balok(awal.piksel_merah(cl))))
    if t < 1.9:                                  # glitch
        langkah = int(t * 24)
        hasil = []
        for i, b in enumerate(pecah(awal.balok(awal.piksel_merah(cl)))):
            n = acak(langkah, i)
            geser = (n % 9) - 4 if n % 3 == 0 else 0
            if n % 4 == 1:
                warna = awal.gradasi((n % 100) / 100)
                b = [(f"bg:{warna}" if s.startswith("bg:") else f"fg:{warna} reverse" if "reverse" in s
                      else f"fg:{warna}" if s else s, x) for s, x in b]
            hasil.append([("", " " * (4 + geser))] + b)
        hasil = tengah(hasil)
        for k in range(rows // 3):
            n = acak(langkah, 99, k)
            y = n % rows
            if not lebar_teks(hasil[y]):
                hasil[y] = [("", " " * (n % max(1, kolom - 8))), (f"fg:{awal.gradasi((n % 7) / 7)}", "▚▞▖▗"[: 1 + n % 4])]
        return hasil
    if t < 2.7:
        kepiting = pecah(awal.balok(awal.piksel_kosmik(cl, 0, t)))
        judul = "✦ U L T R A D E E P ✦" if S is UNICODE else "* U L T R A D E E P *"
        return tengah(kepiting + [[], awal.teks_kosmik(judul)])
    maju = (t - 2.7) / 0.4                       # mengecil lalu hilang
    if maju < 0.65:
        return tengah([b for b in awal.kepiting_mini(True)])
    return tengah([[(f"fg:{UNGU}", "✦" if S is UNICODE else "*")]])

# ---------------------------------------------------------------- aplikasi
UI = None

class Tampilan:
    def __init__(self, cfg):
        self.cfg, self.st = cfg, {"messages": [], "sesi": cl.sesi_baru()}
        self.tempel = Tempelan()
        self.antrian, self.ada = collections.deque(), threading.Condition()
        self.sibuk, self.batal_flag, self.mulai_giliran, self.keluar = False, False, 0.0, None
        self.soket = None
        self.status = Status(self)
        self.konsol = Konsol(self)
        self.blok, self.nomor, self.versi, self.kunci = [], 0, 0, threading.RLock()
        self.cache_chat, self.cache_hidup = (None, [], []), (None, [])
        self.cache_gaya = {}
        self.gulir, self.total_lama, self.mulai_lama, self.jangkar, self.tinggi_chat = 0, 0, 0, None, 10
        self.peta, self.layar_chat = [], []
        self.hidup, self.hidup_gaya, self.args_kini = "", "", None
        self.pikir, self.alat, self.ultra, self.anim = None, None, None, None
        self.alir, self.alir_pesan, self.ctx_waktu = 0, 0, 0.0
        self.esc_n, self.esc_waktu = 0, 0.0
        self.tangkap = None
        self.grup, self.tasks, self.logs = [], "", collections.deque(maxlen=200)
        self.pesan_toast = None
        self.dialog, self.overlay = None, None
        self.popup, self.pilih_popup, self.popup_mati = [], 0, None
        self.cache_file = (0.0, [])
        self.riwayat, self.posisi_riwayat, self.draft = [], None, ""
        self.btw, self.utas_kerja = None, None
        self.info = {}
        self.perintah = daftar_perintah()
        self.muat_riwayat()
        self.bangun()

    # ---------- ukuran & render ----------
    def ukuran(self):
        try:
            s = self.app.output.get_size()
            return s.rows, s.columns
        except (OSError, AttributeError):
            s = shutil.get_terminal_size()
            return s.lines, s.columns

    def kolom(self):
        return max(20, self.ukuran()[1] - 1)     # satu kolom buat penanda scroll

    def sempit(self):
        r, k = self.ukuran()
        return r < 20 or k < 48

    def render(self, *apa, lebar=None, **kw):
        buf = io.StringIO()
        warna = "truecolor" if os.environ.get("COLORTERM", "") in ("truecolor", "24bit") else "256"
        c = Console(file=buf, force_terminal=True, width=lebar or self.kolom(), highlight=False, color_system=warna)
        c.print(*apa, **kw)
        return buf.getvalue()

    # ---------- blok obrolan ----------
    def tambah(self, blok):
        with self.kunci:
            blok["n"] = self.nomor
            self.nomor += 1
            self.blok.append(blok)
            if len(self.blok) > 1500:
                del self.blok[:300]
            self.versi += 1
        self.segarkan()

    def sentuh(self, blok):
        with self.kunci:
            blok.pop("c", None)
            self.versi += 1
        self.segarkan()

    def sentuh_ultra(self, d):
        for b in reversed(self.blok):
            if b.get("ultra") is d:
                return self.sentuh(b)

    def buang_sejak(self, nomor):
        with self.kunci:
            self.blok = [b for b in self.blok if b["n"] < nomor]
            self.versi += 1
        self.segarkan()

    def cetak(self, *apa, **kw):
        kw.pop("end", None)
        if self.tangkap is not None and threading.current_thread() is self.utas_kerja:
            self.tangkap.append((apa, kw))       # keluaran command baca-saja: masuk pop-up
            return
        self.tambah({"daftar": [(apa, kw)]})

    def cetak_banyak(self, daftar):
        self.tambah({"daftar": [((x,), {}) for x in daftar]})

    def tambah_lipat(self, kepala, isi, buka=False):
        self.tambah({"lipat": True, "kepala": kepala, "isi": isi, "buka": buka})

    def tambah_tulis(self, kepala, isi, buka=False):
        """Penulisan file beruntun digabung jadi satu baris."""
        with self.kunci:
            b = self.blok[-1] if self.blok else None
            if b is None or "tulis" not in b:
                return self.tambah({"lipat": True, "kepala": kepala, "isi": isi, "buka": buka,
                                    "tulis": [(kepala, isi)]})
            b["tulis"].append((kepala, isi))
            b["kepala"] = Text(f"{S['ok']} ", style=HIJAU) + Text(f"{len(b['tulis'])} file ditulis", style=ABU)
            b["isi"] = [x for k, i in b["tulis"] for x in [k, *i]]
        self.sentuh(b)

    def panel_ultra(self, d):
        n, beres = len(d["tugas"]), len(d["selesai"])
        isi = [Text.assemble(("✦ " if S is UNICODE else "* ", UNGU), ("Agent (UltraDeep mode)", f"bold {UNGU}")),
               Text(f"spawning {n} Subagent", style="bold")]
        if d["skor"]:
            kata = "kecil" if d["skor"] <= 3 else "sedang" if d["skor"] <= 6 else "besar"
            isi.append(Text(f"Skala proyek: {kata} ({d['skor']}/10)", style=ABU))
            bar = Text()
            for i in range(20):
                isi_bar = i < d["skor"] * 2
                bar.append(S["penuh"] if isi_bar else S["kosong"], style=awal.gradasi(i / 19) if isi_bar else "#3a3550")
            isi.append(bar)
        if d["alasan"]:
            isi.append(Text(d["alasan"], style=ABU))
        if beres:
            isi.append(Text(f"Progres {beres}/{n} selesai", style=f"bold {UNGU}"))
        for i, tugas in enumerate(d["tugas"]):
            tanda, warna = ((S["silang"], SALAH) if i in d["gagal"] else (S["ok"], HIJAU) if i in d["selesai"]
                            else (S["jalan"], UNGU))
            isi.append(Text.assemble((tanda + " ", warna), (tugas, "")))
        return Panel(Group(*isi), box=kotak_rich(), border_style=UNGU, padding=(0, 1))

    def baris_blok(self, b, lebar):
        cache = b.get("c")
        if cache and cache[0] == lebar:
            return cache[1]
        if "ultra" in b:
            baris = ke_baris(self.render(self.panel_ultra(b["ultra"]), lebar=lebar))
        elif b.get("lipat"):
            kepala = b["kepala"].copy()
            tanda = ("▾" if b["buka"] else "▸") if S is UNICODE else ("v" if b["buka"] else ">")
            kepala.truncate(max(8, lebar - 3), overflow="ellipsis")
            kepala.append(" " + tanda, style=ABU)
            baris = ke_baris(self.render(kepala, lebar=lebar))[:1]
            if b["buka"]:
                for x in b["isi"]:
                    for isi in ke_baris(self.render(x, lebar=max(10, lebar - 3))):
                        baris.append([("fg:#7a3a3d", "  " + ("▏" if S is UNICODE else "|"))] + isi)
        else:
            baris = []
            for apa, kw in b["daftar"]:
                baris += ke_baris(self.render(*apa, lebar=lebar, **kw))
        b["c"] = (lebar, baris)
        return baris

    def baris_tetap(self, lebar):
        kunci = (self.versi, lebar)
        if self.cache_chat[0] != kunci:
            baris, milik = [], []
            with self.kunci:
                for b in list(self.blok):
                    x = self.baris_blok(b, lebar)
                    baris += x
                    lipat = b if b.get("lipat") else None
                    milik += [(lipat, i == 0) if lipat else None for i in range(len(x))]
            self.cache_chat = (kunci, baris, milik)
        return self.cache_chat[1], self.cache_chat[2]

    def bagian_hidup(self, lebar):
        """Yang lagi berjalan: thinking, tool, potongan jawaban, task."""
        hasil = []
        rows = self.ukuran()[0]
        muat = max(2, min(6, rows // 4))
        putar = S["putar"][int(time.time() * 8) % len(S["putar"])]
        p = self.pikir
        if p:
            isi = [Text.assemble((putar + " ", aksen()), ("Berpikir..", "bold"),
                                 (f" {S['titik']} {cl.lama_teks(int(time.time() - p['t0']))}", ABU))]
            if p["tampil"]:
                ekor = lipat_teks(p["teks"][-1500:].strip(), lebar - 4)[-muat:]
                isi.append(Text("\n".join(ekor), style=ABU))
            hasil.append(Panel(Group(*isi), box=kotak_rich(), border_style=aksen(), padding=(0, 1)))
        if self.hidup:
            baris = lipat_teks(self.hidup[-1200:], lebar)[-4:]
            hasil.append(Text("\n".join(baris), style=f"italic {ABU}" if self.hidup_gaya else ""))
        if self.grup:
            hasil.append(Text.assemble((S["jalan"] + " ", aksen()), (potong(self.teks_grup(False), lebar - 2), ABU)))
        a = self.alat
        if a:
            judul = Text.assemble((S["ai"] + " ", aksen()), ("Menjalankan ", ""), (a["nama"], "bold"),
                                  (f" {S['titik']} {cl.lama_teks(int(time.time() - a['t0']))}", ABU))
            isi = [judul]
            if a["cmd"]:
                isi.append(Text("$ " + potong(" ".join(a["cmd"].split()), lebar * 2), style="bold"))
            elif a["sasaran"]:
                isi.append(Text(potong(a["sasaran"], lebar - 4), style=ABU))
            ekor = list(a["output"])[-muat:]
            if ekor:
                isi.append(Text("\n".join(potong(x, lebar - 4) for x in ekor), style=ABU))
            hasil.append(Panel(Group(*isi), box=kotak_rich(), border_style=aksen(), padding=(0, 1)))
        if self.tasks and not self.dialog and not self.overlay:
            baris = self.baris_tasks(self.tasks)
            if baris:
                batas = max(3, rows // 4)
                aktif = next((i for i, b in enumerate(baris[1:], 1) if b[2] != "x"), len(baris) - 1)
                mulai = max(1, min(aktif - 1, len(baris) - batas))
                isi = [Text(potong(t, lebar - 4), style=w) for t, w, _ in baris[:1] + baris[mulai:mulai + batas]]
                hasil.append(Panel(Group(*isi), box=kotak_rich(), border_style="#5a2a2c", padding=(0, 1)))
        return hasil

    def isi_chat(self, width, height):
        lebar = max(16, width - 1)
        tetap, milik = self.baris_tetap(lebar)
        hidup = []
        for x in self.bagian_hidup(lebar):
            hidup += ke_baris(self.render(x, lebar=lebar))
        n, total = len(tetap), len(tetap) + len(hidup)
        if self.jangkar is not None:             # abis buka/tutup blok: baris judulnya diam di tempat
            self.gulir, self.jangkar = total - height - self.jangkar, None
        elif self.gulir > 0 and total > self.total_lama:
            self.gulir += total - self.total_lama  # lagi baca ke atas: jangan ikut kegeser
        self.total_lama, self.tinggi_chat = total, height
        self.gulir = max(0, min(self.gulir, total - height))
        mulai = self.mulai_lama = max(0, total - height - self.gulir)
        akhir = min(total, mulai + height)
        baris = [tetap[i] if i < n else hidup[i - n] for i in range(mulai, akhir)]
        self.peta = [milik[i] if i < n else None for i in range(mulai, akhir)]
        self.layar_chat = ["".join(x[1] for x in b) for b in baris]
        if total > height:                       # penanda posisi scroll di tepi kanan
            tinggi = max(1, height * height // total)
            atas = round((height - tinggi) * mulai / max(1, total - height))
            for i, b in enumerate(baris):
                tanda = ("fg:#6b6e76", "▐" if S is UNICODE else "|") if atas <= i < atas + tinggi else ("", " ")
                baris[i] = b + [("", " " * max(0, lebar - lebar_teks(b))), tanda]
        if self.gulir and baris:
            teks = f" {'↓' if S is UNICODE else 'v'} {self.gulir} baris di bawah {S['titik']} End "
            baris[-1] = [("class:pilihan", potong(teks, lebar))]
            self.peta[-1] = "bawah"
        return baris

    def gulir_chat(self, n):
        self.gulir = max(0, self.gulir + n)
        self.segarkan()

    def toggle(self, b):
        self.jangkar = self.mulai_lama
        b["buka"] = not b["buka"]
        self.sentuh(b)

    def ketuk_baris(self, y):
        x = self.peta[y] if 0 <= y < len(self.peta) else None
        if x == "bawah":
            self.gulir = 0
            self.segarkan()
        elif x and x[1]:
            self.toggle(x[0])

    def toggle_terakhir(self):
        """Ctrl+O: buka/tutup blok paling bawah yang lagi keliatan."""
        for x in reversed(self.peta):
            if isinstance(x, tuple) and x[1]:
                return self.toggle(x[0])
        self.toast("Gak ada blok di layar (/logs buat semua)")

    def segarkan(self):
        if getattr(self, "app", None):
            self.app.invalidate()

    def di_loop(self, fungsi, *a):
        loop = getattr(self, "loop", None)
        if loop and not loop.is_closed():
            loop.call_soon_threadsafe(fungsi, *a)

    def bersihkan_layar(self):
        with self.kunci:
            self.blok, self.gulir = [], 0
            self.versi += 1
        self.segarkan()

    def toast(self, teks, jenis="info"):
        lama = self.pesan_toast
        jml = lama[3] + 1 if lama and lama[0] == teks and lama[2] > time.time() else 1
        self.pesan_toast = (teks, jenis, time.time() + 3.5, jml)
        self.segarkan()

    # ---------- grup baca & task ----------
    def teks_grup(self, lampau=True):
        if not self.grup:
            return ""
        jenis = collections.Counter(x[0] for x in self.grup)
        bagian = []
        for n, j in jenis.items():
            pertama = next(x[1] for x in self.grup if x[0] == n)
            if n == "read_file":
                bagian.append(f"{j} file" if j > 1 else pertama)
            elif n == "list_dir":
                bagian.append(f"{j} folder" if j > 1 else "folder " + (pertama or "."))
            elif n == "read_skill":
                bagian.append(f"{j} skill" if j > 1 else "skill " + pertama)
            else:
                bagian.append(f"cari {j}x" if j > 1 else "cari: " + pertama)
        return ("Baca " if lampau else "Membaca ") + ", ".join(bagian)

    def tutup_grup(self):
        if not self.grup:
            return
        teks, grup, self.grup = self.teks_grup(), self.grup, []
        isi = []
        for _, sasaran, keluar in grup:
            isi.append(Text(sasaran or ".", style="bold"))
            baris = keluar.splitlines()
            isi.append(Text("\n".join(x[:300] for x in baris[:15])
                            + (f"\n{S['lagi']} {len(baris) - 15} baris lagi (/logs)" if len(baris) > 15 else ""), style=ABU))
        self.tambah_lipat(Text(f"{S['ok']} ", style=HIJAU) + Text(teks, style=ABU), isi, bool(self.cfg.get("verbose")))

    def muat_tasks(self):
        self.tasks = cl.baca(cl.TASKS)
        self.segarkan()

    def baris_tasks(self, isi):
        semua = [b for b in cl.bersih(isi).splitlines() if re.match(r"\[.\]", b)]
        if not semua:
            return []
        beres = sum(b.startswith("[x]") for b in semua)
        lebar = 20 if not self.sempit() else 10
        penuh = round(lebar * beres / len(semua))
        hasil = [(f"Tasks {beres}/{len(semua)} completed  {S['penuh'] * penuh}{S['kosong'] * (lebar - penuh)} "
                  f"{round(100 * beres / len(semua))}%", "bold", "class:judul")]
        tanda = {"x": (S["ok"], HIJAU), "~": (S["jalan"], MERAH), "!": (S["gagal"], ERROR), "-": (S["titik"], ABU)}
        for b in semua:
            t, warna = tanda.get(b[1], (S["tunggu"], ""))
            hasil.append((f"{t} {b[3:].strip()}", warna, b[1]))
        return hasil


    def cetak_tasks(self, isi):
        baris = self.baris_tasks(isi)
        if not baris:
            return self.cetak(Text("Belum ada task.", style=ABU))
        self.cetak(Text("\n".join([baris[0][0]] + ["  " + x[0] for x in baris[1:]])))

    def commit_tasks(self):
        if self.tasks:
            isi, self.tasks = self.tasks, ""
            baris = self.baris_tasks(isi)
            if baris:
                beres = sum(x[2] == "x" for x in baris[1:])
                gagal = sum(x[2] == "!" for x in baris[1:])
                tanda, warna = ((S["silang"], SALAH) if gagal else
                                (S["ok"] if beres == len(baris) - 1 else S["tunggu"], HIJAU))
                self.tambah_lipat(Text(f"{tanda} ", style=warna)
                                  + Text(f"Task {beres}/{len(baris) - 1} selesai" + (f" {S['titik']} {gagal} gagal" if gagal else ""),
                                         style=SALAH if gagal else ABU),
                                  [Text(t, style=w) for t, w, _ in baris[1:]])

    def simpan_kode(self, bahasa, isi):
        self.logs.append({"nama": "kode", "sasaran": f"{bahasa or 'kode'}, {len(isi.splitlines())} baris", "ok": True,
                          "durasi": 0, "args": {}, "output": samarkan(isi)[:40000], "diff": []})


    # ---------- dialog ----------
    def _tunggu(self, d):
        """Dipanggil dari thread kerja: tampilkan dialog, tunggu keputusan."""
        cek_batal()
        d["event"], d["hasil"], d["muncul"] = threading.Event(), None, time.time()
        d.setdefault("gulir", 0)
        self.dialog = d
        label_lama, self.status.label = self.status.label, d["status"]
        if self.sibuk and time.time() - self.mulai_giliran > 10:
            cl.beri_tahu("ClawLite butuh jawaban lo")

        def fokus():
            self.overlay = None
            if d["jenis"] == "jawab":
                self.app.layout.focus(self.jendela_input)
            else:
                self.app.layout.focus(self.jendela_dialog)
            self.app.invalidate()
        self.di_loop(fokus)
        d["event"].wait()
        self.dialog, self.status.label = None, label_lama
        self.di_loop(lambda: (self.app.layout.focus(self.jendela_input), self.app.invalidate()))
        cek_batal()
        return d["hasil"]

    def selesaikan_dialog(self, hasil):
        d = self.dialog
        if d and not d["event"].is_set():
            if d["jenis"] == "jawab":
                self.input.set_document(Document(d["draft"], len(d["draft"])), bypass_readonly=True)
                self.input.reset() if not d["draft"] else None   # isian rahasia jangan nyisa di undo
                if d["draft"]:
                    self.input.set_document(Document(d["draft"], len(d["draft"])))
            d["hasil"] = hasil
            d["event"].set()

    def dialog_izin(self, judul, alat, target, baris, awas):
        self.tutup_grup()
        d = {"jenis": "izin", "judul": judul, "alat": alat, "target": target, "baris": baris, "awas": awas,
             "pilihan": ["Allow once", "Deny"], "posisi": 1, "gulir": 0, "status": "Waiting for approval"}
        boleh = self._tunggu(d) == 0
        if not boleh:
            self.toast("Permission denied", "warn")
        return boleh

    def dialog_tanya(self, pertanyaan, opsi, multi=False):
        if opsi:
            d = {"jenis": "tanya", "judul": pertanyaan, "pilihan": opsi + ["Lainnya" + S["lagi"]], "posisi": 0,
                 "status": "Waiting for user response"}
            if multi:
                d["centang"] = set()
            n = self._tunggu(d)
            if n is None:
                return ""
            if multi and isinstance(n, list):
                return ", ".join(opsi[i] for i in n)
            if n < len(opsi):
                return opsi[n]
        return (self.dialog_isian(pertanyaan) or "").strip()

    def dialog_isian(self, judul, sandi=False):
        """Minta teks bebas (atau rahasia) lewat kolom ketik. None = batal."""
        d = {"jenis": "jawab", "judul": judul, "sandi": sandi, "draft": self.input.text,
             "status": "Waiting for user response"}
        self.di_loop(lambda: self.input.set_document(Document(""), bypass_readonly=True))
        return self._tunggu(d)

    def dialog_daftar(self, judul, opsi, posisi=0, bebas=False):
        """Pop-up daftar panjang yang bisa dicari. Return nomor (atau teks ketikan kalau bebas), None = batal."""
        cek_batal()
        ev, hasil = threading.Event(), [None]

        def pilih(nilai):
            hasil[0] = nilai
            self.tutup_overlay()

        def buka():
            item = [(o, o, i) for i, o in enumerate(opsi)]
            self.buka_overlay(judul, item, pilih, "Gak ada yang cocok" + (" · enter = pakai ketikan" if bebas else ""))
            self.overlay.update(posisi=posisi, tutup=ev.set, bebas=bebas)
        self.di_loop(buka)
        ev.wait()
        cek_batal()
        return hasil[0]

    def dialog_model(self, daftar, aktif):
        n = self.dialog_daftar("Pilih model", [cl.bersih(m) for m in daftar],
                               daftar.index(aktif) if aktif in daftar else 0, bebas=True)
        if n is None:
            return ""
        return n if isinstance(n, str) else daftar[n]

    def teks_dialog(self):
        d = self.dialog
        if not d or d["jenis"] == "jawab":
            return []
        rows, kolom = self.ukuran()
        dalam = max(12, kolom - 4)
        isi = []

        def tulis(teks, gaya=""):
            isi.extend([(gaya, x)] for x in lipat_teks(teks, dalam))

        def pilih(i):
            def jalankan():
                if self.dialog is d and time.time() - d["muncul"] >= 0.6:
                    if "centang" in d and i < len(d["pilihan"]) - 1:
                        d["centang"].symmetric_difference_update({i})
                        d["posisi"] = i
                        self.segarkan()
                    else:
                        self.selesaikan_dialog(sorted(d["centang"]) if "centang" in d and i < len(d["pilihan"]) - 1 else i)
            return ketuk(jalankan)

        ruang = max(3, rows - 8 - len(d["pilihan"]))
        if d["jenis"] == "izin":
            judul = "Permission Required"
            tulis(d["judul"])
            if d["target"]:
                isi.append([("class:redup", f"{d['alat']} {S['titik']} {d['target']}")])
            lipat = []
            for teks, warna in d["baris"]:
                for i in range(0, max(1, len(teks)), dalam - 2):
                    lipat.append((teks[i:i + dalam - 2], f"fg:{warna}" if warna else "bold"))
            tinggi = max(2, ruang - 4)
            d["gulir"] = max(0, min(d["gulir"], len(lipat) - tinggi))
            for teks, gaya in lipat[d["gulir"]:d["gulir"] + tinggi]:
                isi.append([(gaya, "  " + teks)])
            if len(lipat) > tinggi:
                tulis(f"  baris {d['gulir'] + 1}-{d['gulir'] + tinggi} dari {len(lipat)} (pgup/pgdn)", "class:awas")
            if d["awas"]:
                tulis(f"{S['awas']} {d['awas']}", "class:awas")
            if not self.sempit():
                tulis("Berlaku sekali ini aja.", "class:redup")
        else:
            judul = "Pilih"
            semua = lipat_teks(d["judul"], dalam)
            d["gulir"] = max(0, min(d["gulir"], len(semua) - ruang))
            isi += [[("bold" if i == 0 and not d["gulir"] else "", x)]
                    for i, x in enumerate(semua[d["gulir"]:d["gulir"] + ruang])]
            if len(semua) > ruang:
                isi.append([("class:awas", f"baris {d['gulir'] + 1}-{d['gulir'] + ruang} dari {len(semua)} (pgup/pgdn/usap)")])
        for i, label in enumerate(d["pilihan"]):
            aktif = i == d["posisi"]
            warna = ""
            if d["jenis"] == "izin":
                warna = f"fg:{HIJAU}" if i == 0 else f"fg:{ERROR}"
            elif aktif:
                warna = "class:aksen"
            kotak_c = ""
            if "centang" in d and i < len(d["pilihan"]) - 1:
                kotak_c = "[x] " if i in d["centang"] else "[ ] "
            isi.append([(warna + (" bold reverse" if aktif else ""),
                         f"{S['prompt'] if aktif else ' '} {i + 1}. {kotak_c}{label}", pilih(i))])
        bantu = "spasi/angka centang, enter kirim" if "centang" in d else "ketuk/angka/enter pilih"
        isi.append([("class:redup", bantu + ", esc " + ("tolak" if d["jenis"] == "izin" else "batal"))])
        return kotak(judul, isi, kolom)

    # ---------- overlay (log, sesi, riwayat, lihat) ----------
    def buka_overlay(self, judul, item, pilih, kosong="(kosong)"):
        """item: [(label, teks buat dicari, nilai)]."""
        self.overlay = {"judul": judul, "item": item, "pilih": pilih, "posisi": 0, "detail": None, "gulir": 0,
                        "kosong": kosong}
        self.cari.set_document(Document(""))
        self.popup = []
        self.app.layout.focus(self.jendela_cari)
        self.app.invalidate()

    def buka_lihat(self, judul, daftar):
        """Pop-up baca-saja (help, memory, dll). Ditutup pakai q / Esc."""
        def buka():
            self.buka_overlay(judul, [], None)
            self.overlay.update(lihat=daftar, detail=[])
        self.di_loop(buka)

    def tutup_overlay(self):
        o, self.overlay = self.overlay, None
        self.app.layout.focus(self.jendela_input)
        self.app.invalidate()
        if o and o.get("tutup"):
            o["tutup"]()

    def item_tersaring(self):
        o = self.overlay
        kata = self.cari.text.lower()
        return [x for x in o["item"] if kata in x[1].lower()]

    def gulir_popup(self, n):
        o = self.overlay
        if o:
            o["gulir" if o["detail"] is not None else "posisi"] += n
        elif self.dialog:
            self.dialog["gulir"] = self.dialog.get("gulir", 0) + n
        self.segarkan()

    def teks_overlay(self):
        o = self.overlay
        if not o:
            return []
        rows, kolom = self.ukuran()
        tinggi, dalam = max(3, rows - 11), max(12, kolom - 4)
        isi = []
        if o["detail"] is not None:
            if o.get("lihat") is not None:
                baris = []
                for apa, kw in o["lihat"]:
                    baris += ke_baris(self.render(*apa, lebar=dalam, **kw))
            else:
                baris = []
                for teks, gaya in o["detail"]:
                    for i in range(0, max(1, len(teks)), dalam):
                        baris.append([(gaya, teks[i:i + dalam])])
            o["gulir"] = max(0, min(o["gulir"], len(baris) - tinggi))
            isi = baris[o["gulir"]:o["gulir"] + tinggi]
            tutup = ketuk(self.esc_overlay)
            isi.append([("class:redup", f"{o['gulir'] + 1}-{min(len(baris), o['gulir'] + tinggi)}/{len(baris)} "
                                        f"{S['titik']} usap/panah gulir {S['titik']} "),
                        ("class:aksen bold", "[ q tutup ]", tutup)])
            return kotak(o["judul"], isi, kolom)
        item = self.item_tersaring()
        o["posisi"] = max(0, min(o["posisi"], len(item) - 1))
        awal_i = max(0, min(o["posisi"] - tinggi // 2, len(item) - tinggi))

        def pilih(nilai):
            return ketuk(lambda: self.overlay is o and o["pilih"](nilai))
        for i in range(awal_i, min(len(item), awal_i + tinggi)):
            aktif = i == o["posisi"]
            isi.append([("class:pilihan" if aktif else "", potong(f"{S['prompt'] if aktif else ' '} {item[i][0]}", dalam),
                         pilih(item[i][2]))])
        if not item:
            isi.append([("class:redup", o["kosong"])])
        isi.append([("class:redup", f"{len(item)} item, ketik buat nyaring {S['titik']} "),
                    ("class:aksen bold", "[ tutup ]", ketuk(self.esc_overlay))])
        return kotak(o["judul"], isi, kolom)

    def esc_overlay(self):
        o = self.overlay
        if not o:
            return
        if o["detail"] is not None and o.get("lihat") is None:
            o["detail"] = None
            self.segarkan()
        else:
            self.tutup_overlay()

    def buka_log(self):
        item = []
        for e in reversed(self.logs):
            label = f"{S['ok'] if e['ok'] else S['silang']} {e['nama']} {e['sasaran']}"
            item.append((label, label + " " + e["output"][:2000], e))
        self.buka_overlay("Log tool", item, self.detail_log, "Belum ada tool yang dipakai.")

    def detail_log(self, e):
        baris = [(f"{e['nama']} {S['titik']} {'berhasil' if e['ok'] else 'GAGAL'} {S['titik']} {cl.lama_teks(e['durasi']) if e['durasi'] >= 60 else format(e['durasi'], '.2f') + 's'}", "bold")]
        for k, v in e["args"].items():
            if k in ("content", "old", "new") and e["diff"]:
                continue
            for i, b in enumerate(v.split("\n")[:200]):
                baris.append(((f"{k}: " if i == 0 else "    ") + b, "class:redup"))
        if e["diff"]:
            baris.append(("", ""))
            baris += [(b, f"fg:{gaya_diff(b)}") for b in e["diff"]]
        baris.append(("", ""))
        baris += [(b, "") for b in e["output"].split("\n")]
        self.overlay["detail"], self.overlay["gulir"] = baris, 0
        self.segarkan()

    def buka_sesi(self):
        item = []
        if os.path.isdir(cl.SESI_DIR):
            dec = json.JSONDecoder()
            for n in os.listdir(cl.SESI_DIR):
                if not n.endswith(".json"):
                    continue
                try:                         # metadata ada di awal file, gak usah baca semuanya
                    with open(os.path.join(cl.SESI_DIR, n), errors="replace") as f:
                        kepala = f.read(4096)
                    meta = {}
                    for k in ("id", "judul", "waktu", "model"):
                        m = re.search(f'"{k}": ', kepala)
                        meta[k] = str(dec.raw_decode(kepala, m.end())[0]) if m else ""
                except (OSError, ValueError):
                    continue
                aktif = meta["id"] == self.st["sesi"]["id"]
                label = f"{S['ai'] if aktif else ' '} {meta['waktu']}  {cl.bersih(meta['judul']) or '(tanpa judul)'}"
                if not self.sempit():
                    label += f"  {S['titik']} {cl.bersih(meta['model'])}"
                item.append((meta["waktu"], label, meta))
        item = [(label, label + meta["id"], meta) for _, label, meta in sorted(item, key=lambda x: x[0], reverse=True)]
        self.buka_overlay("Pilih sesi", item, self.pilih_sesi, "Belum ada sesi tersimpan.")

    def pilih_sesi(self, meta):
        self.tutup_overlay()
        for n, s in enumerate(cl.daftar_sesi(), 1):
            if s["id"] == meta["id"]:
                for b in s.get("log", []):
                    if b.startswith("User: "):
                        self.ingat([b[6:]], simpan=False)
                return self.antrekan(f"/resume {n}", tampil=False)
        self.toast("Sesi gak ketemu", "err")

    def buka_cari_riwayat(self):
        item = []
        for seg in reversed(self.riwayat):
            label = " ".join("".join(label_tempel(x["p"]) if isinstance(x, dict) else x for x in seg).split())
            cari = "".join(x["p"] if isinstance(x, dict) else x for x in seg)
            item.append((label, cari, seg))
        self.buka_overlay("Cari riwayat", item, self.pakai_riwayat, "Belum ada riwayat.")

    def pakai_riwayat(self, seg):
        self.tutup_overlay()
        self.taruh(self.tempel.dari_segmen(seg))

    # ---------- riwayat input ----------
    def file_riwayat(self):
        return os.path.join(cl.BASE, ".input_history.json")

    def muat_riwayat(self):
        try:
            with open(self.file_riwayat(), encoding="utf-8") as f:
                data = json.load(f)
            self.riwayat = [x for x in data if isinstance(x, list)][-200:]
        except (OSError, ValueError):
            self.riwayat = []

    def ingat(self, segmen, simpan=True):
        if not segmen or (self.riwayat and self.riwayat[-1] == segmen):
            return
        self.riwayat = (self.riwayat + [segmen])[-200:]
        if not simpan:
            return
        aman, total = [], 0
        for seg in reversed(self.riwayat):   # yang ada key/token atau kegedean gak ditulis ke disk
            penuh = "".join(x["p"] if isinstance(x, dict) else x for x in seg)
            total += len(penuh)
            if total > 500_000:
                break
            if not cl.bocor(penuh) and not re.search(r"\b(sk-|tvly-|ghp_|AIza)[\w-]{12,}|\b\d{8,}:[\w-]{30,}", penuh):
                aman.append(seg)
        try:
            fd = os.open(self.file_riwayat(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(aman[::-1], f)
        except OSError:
            pass

    def taruh(self, teks):
        self.input.set_document(Document(teks, len(teks)))

    def jelajah_riwayat(self, arah):
        if not self.riwayat:
            return
        if self.posisi_riwayat is None:
            if arah > 0:
                return
            self.draft, self.posisi_riwayat = self.input.text, len(self.riwayat)
        baru = self.posisi_riwayat + arah
        if baru >= len(self.riwayat):
            self.posisi_riwayat = None
            return self.taruh(self.draft)
        self.posisi_riwayat = max(0, baru)
        posisi = self.posisi_riwayat
        self.taruh(self.tempel.dari_segmen(self.riwayat[posisi]))
        self.posisi_riwayat, self.popup = posisi, []

    # ---------- popup autocomplete ----------
    def file_workspace(self):
        if time.time() - self.cache_file[0] > 5:
            self.cache_file = (time.time(), indeks_file())
        return self.cache_file[1]

    def hitung_popup(self, _=None):
        teks, depan = self.input.text, self.input.document.text_before_cursor
        self.posisi_riwayat = None
        baru = []
        if self.dialog or teks == self.popup_mati:
            pass
        elif teks.startswith("/") and "\n" not in teks and " " not in depan:
            baru = [("cmd", n, d) for n, d in self.perintah.items() if n.startswith(depan)]
        else:
            m = re.search(r'(?:^|\s)@("?[^\s"]*)$', depan)
            if m:
                baru = [("file", p, "folder" if p.endswith("/") else "file")
                        for p in saring_file(self.file_workspace(), m.group(1))]
        if [x[1] for x in baru] != [x[1] for x in self.popup]:
            self.pilih_popup = 0
        self.popup = baru

    def terima_popup(self):
        jenis, nilai, _ = self.popup[self.pilih_popup]
        depan, belakang = self.input.document.text_before_cursor, self.input.document.text_after_cursor
        if jenis == "cmd":
            depan = nilai + " "
        else:
            awal = re.search(r'@"?[^\s"]*$', depan).start()
            ref = f'@"{nilai}"' if " " in nilai else "@" + nilai
            depan = depan[:awal] + ref + (" " if not nilai.endswith("/") else "")
        self.popup = []
        self.input.set_document(Document(depan + belakang, len(depan)))
        if jenis == "cmd" or not nilai.endswith("/"):
            self.popup = []

    def teks_popup(self):
        if not self.popup:
            return []
        rows, kolom = self.ukuran()
        tinggi = max(3, min(8, rows // 4))
        awal = max(0, min(self.pilih_popup - tinggi // 2, len(self.popup) - tinggi))
        keluar = []
        lebar_nama = min(12, max((len(n) for j, n, _ in self.popup if j == "cmd"), default=0))
        for i in range(awal, min(len(self.popup), awal + tinggi)):
            jenis, nama, ket = self.popup[i]
            aktif = i == self.pilih_popup
            if jenis == "cmd":
                teks = f"{nama:<{lebar_nama}}  {ket}"
            else:
                teks = ("▸ " if ket == "folder" and S is UNICODE else "> " if ket == "folder" else "  ") + nama
                while get_cwidth(teks) > kolom - 3:
                    teks = S["lagi"] + teks[len(S["lagi"]) + 2:]
            keluar.append(("class:pilihan" if aktif else "class:redup", f"{S['prompt'] if aktif else ' '} {teks[:kolom - 3]}\n"))
        sisa = len(self.popup) - tinggi
        keluar.append(("class:redup", "  tab/enter pilih, esc tutup" + (f", {sisa} lagi" if sisa > 0 else "")))
        return keluar


    # ---------- header, status, transisi ----------
    def tinggi_kepala(self):
        rows = self.ukuran()[0]
        return 1 if rows < 20 or (rows < 30 and (self.dialog or self.overlay)) else 3

    def teks_kepala(self):
        i = self.info
        if not i:
            return []
        kolom = self.ukuran()[1]
        effort = "max" if cl.ULTRA else i["effort"]
        nama = [("class:aksen bold", "Claw"), ("class:putih bold", "Lite")]
        lencana = ([("", "  ")] + awal.teks_kosmik(("✦ " if S is UNICODE else "* ") + "ULTRADEEP")) if cl.ULTRA else []
        model = f"{i['model']} {S['titik']} {effort}"
        auto = f" {S['titik']} auto {i['auto']}"
        if self.tinggi_kepala() == 1:
            awalan = nama + lencana + [("", " ")]
            return awalan + [("class:redup", potong(model + (auto if i["auto"] != "off" else ""),
                                                    max(4, kolom - 1 - lebar_teks(awalan))))]
        kepiting = awal.kepiting_mini(cl.ULTRA)
        sisa = max(8, kolom - 12)
        samping = [nama + lencana, [("class:redup", potong(model + auto, sisa))],
                   [("class:redup", potong(i["folder"], sisa))]]
        hasil = []
        for n in range(3):
            hasil += [("", " ")] + kepiting[n] + [("", "  ")] + samping[n] + [("", "\n" if n < 2 else "")]
        return hasil

    def teks_sibuk(self):
        keluar = []
        if self.sibuk and not self.overlay:
            putar = S["putar"][int(time.time() * 8) % len(S["putar"])]
            lama = int(time.time() - self.mulai_giliran)
            label = "Stopping" if self.batal_flag else self.status.label or "Working"
            keluar.append(("class:aksen", f"{putar} {label}{S['lagi']} "))
            keluar.append(("class:redup", cl.lama_teks(lama)))
            if not self.dialog:
                keluar.append(("class:redup", f" {S['titik']} "))
                keluar.append(("class:aksen", "[Esc 3x stop]", ketuk(self.esc_stop)))
            keluar.append(("", "\n"))
            if self.antrian:
                keluar.append(("class:awas", f"  {len(self.antrian)} pesan ngantri (panah atas buat ambil lagi)\n"))
        t = self.pesan_toast
        if t and t[2] > time.time() and not self.dialog:
            warna = {"ok": HIJAU, "warn": KUNING, "err": ERROR, "info": ABU}[t[1]]
            tanda = {"ok": S["ok"], "warn": S["awas"], "err": S["gagal"], "info": S["info"]}[t[1]]
            keluar.append((f"fg:{warna}", f"{tanda} {t[0]}" + (f" x{t[3]}" if t[3] > 1 else "") + "\n"))
        if keluar:
            gaya, teks, *lain = keluar[-1]
            keluar[-1] = (gaya, teks.rstrip("\n"), *lain)
        return keluar

    def hitung_info(self):
        cfg = self.cfg
        p = cl.provider(cfg)
        try:
            pesan = self.st["messages"]
            if len(pesan) != self.alir_pesan:        # balesan udah masuk riwayat, jangan dihitung dobel
                self.alir_pesan, self.alir = len(pesan), 0
            pakai = cl.perkiraan_token(cl.system_prompt(p["model"], cfg["aktif"]), pesan) + self.alir // 4
        except (OSError, RuntimeError, ValueError):      # riwayat lagi diubah thread kerja
            pakai = self.info.get("token", 0)
        folder = cl.WORKSPACE.replace(os.path.expanduser("~"), "~", 1)
        if len(folder) > 40:
            folder = S["lagi"] + folder[-38:]
        self.info = {"model": p["model"] or "(belum pilih model)", "provider": cfg["aktif"], "auto": cfg.get("auto", "off"),
                     "effort": cfg.get("effort", "medium"), "token": pakai,
                     "pct": min(999, round(100 * pakai / max(1, cfg.get("budget", cl.BUDGET)))),
                     "sesi": cl.bersih(self.st["sesi"]["judul"]) or "baru", "folder": folder}
        self.segarkan()

    def teks_status(self):
        i = self.info
        if not i:
            return []
        kolom = self.ukuran()[1]
        effort = "max" if cl.ULTRA else i["effort"]
        kanan = f"ctx {i['pct']}% {S['titik']} {awal.angka(i['token'])}"
        kiri = potong(f"{i['model']} {S['titik']} {effort}" + (f" {S['titik']} auto {i['auto']}" if i["auto"] != "off" else ""),
                      max(4, kolom - len(kanan) - 3))
        if cl.ULTRA:
            depan = ("✦ " if S is UNICODE else "* ") + "UltraDeep "
            kiri = potong(f"{S['titik']} max {S['titik']} {i['model']}", max(4, kolom - len(kanan) - len(depan) - 3))
            kiri_f = awal.teks_kosmik(depan) + [("class:redup", kiri)]
        else:
            kiri_f = [("class:putih", kiri)]
        return [("", " ")] + kiri_f + [("", " " * max(1, kolom - 2 - lebar_teks(kiri_f) - get_cwidth(kanan))),
                                       ("class:redup", kanan)]

    def tinggi_input(self):
        rows, kolom = self.ukuran()
        lebar = max(8, kolom - 4)
        teks = self.tempel.ringkas(self.input.text)
        n = sum(get_cwidth(b) // lebar + 1 for b in teks.split("\n"))
        return max(1, min(n, max(3, rows // 4)))

    def animasi(self, nyala):
        rows = self.ukuran()[0]
        def huruf(gaya, x):     # versi teks polos: sel berwarna latar harus tetap kelihatan
            return "█" if gaya.startswith("bg:") else "▀" if "reverse" in gaya else x
        kepala = ["".join(huruf(*x) for x in b) for b in awal.kepiting_mini(False)] if rows >= 20 else ["ClawLite"]
        d = {"nyala": nyala, "t0": None, "event": threading.Event(),
             "layar": kepala + [S["garis"] * 30] + list(self.layar_chat)}
        self.anim = d

        def mulai():
            d["t0"] = time.time()
            self.app.layout.focus(self.jendela_anim)
            self.app.invalidate()
        self.di_loop(mulai)
        d["event"].wait((LAMA_NYALA if nyala else LAMA_MATI) + 2)
        self.anim = None
        self.hitung_info()
        self.di_loop(lambda: (self.app.layout.focus(self.jendela_input), self.app.invalidate()))

    def teks_anim(self):
        d = self.anim
        if not d or d["t0"] is None:
            return []
        t = time.time() - d["t0"]
        if t >= (LAMA_NYALA if d["nyala"] else LAMA_MATI):
            d["event"].set()
            return []
        rows, kolom = self.ukuran()
        hasil = []
        for i, baris in enumerate(bingkai_transisi(t, d["nyala"], d["layar"], rows, kolom)):
            hasil += ([("", "\n")] if i else []) + [(f[0], f[1], ketuk(d["event"].set)) for f in baris]
        return hasil

    def gaya(self):
        # objek Style HARUS sama selama tema gak ganti: kalau baru tiap dipanggil,
        # prompt_toolkit gambar ulang seluruh layar di tiap ketikan (input & output jadi telat)
        ultra = bool(cl.ULTRA)
        if ultra not in self.cache_gaya:
            self.cache_gaya[ultra] = Style.from_dict({
                "aksen": aksen(), "redup": ABU, "awas": KUNING, "putih": "#f5f5f5",
                "garis": "#4a3f7a" if ultra else "#5f5f5f", "pikir": f"{ABU} italic",
                "pilihan": f"bg:{UNGU_TOMBOL if ultra else MERAH} #ffffff bold", "tempel": f"bg:#3a3a3a {KUNING}"})
        return self.cache_gaya[ultra]

    # ---------- layout & tombol ----------
    def bangun(self):
        self.input = Buffer(multiline=True, on_text_changed=self.hitung_popup)
        self.cari = Buffer(multiline=False, on_text_changed=self.cari_berubah)

        def awalan(baris, lipatan):
            if baris == 0 and lipatan == 0:
                jawab = self.dialog and self.dialog["jenis"] == "jawab"
                return [("class:aksen bold", ("jawab " if jawab else "") + S["prompt"] + " ")]
            return [("", "  ")]

        rahasia_aktif = Condition(lambda: bool(self.dialog) and bool(self.dialog.get("sandi")))
        self.jendela_input = Window(
            BufferControl(self.input, focusable=True, input_processors=[
                TampilTempel(self.tempel), ConditionalProcessor(PasswordProcessor(), rahasia_aktif)]),
            wrap_lines=True, get_line_prefix=awalan)
        self.jendela_dialog = Window(KontrolPopup(self.teks_dialog, self.gulir_popup, focusable=True, show_cursor=False),
                                     dont_extend_height=True, always_hide_cursor=True)
        self.jendela_cari = Window(BufferControl(self.cari, focusable=True), height=1,
                                   get_line_prefix=lambda a, b: [("class:aksen bold", "cari " + S["prompt"] + " ")])
        self.jendela_anim = Window(FormattedTextControl(self.teks_anim, focusable=True, show_cursor=False),
                                   always_hide_cursor=True, style="bg:#0f1012")
        chat = Window(KontrolChat(self), always_hide_cursor=True, height=D(min=1, weight=1))
        tidak_modal = Condition(lambda: not self.overlay and not (self.dialog and self.dialog["jenis"] != "jawab"))

        def saat(syarat, jendela):
            return ConditionalContainer(jendela, filter=Condition(syarat))

        def teks(fungsi, **kw):
            return Window(FormattedTextControl(fungsi), dont_extend_height=True, wrap_lines=True, **kw)

        sudut = ("╭", "╮", "╰", "╯") if S is UNICODE else ("+", "+", "+", "+")

        def garis_input(kiri, kanan):
            return Window(FormattedTextControl(
                lambda: [("class:aksen", kiri + S["garis"] * max(0, self.ukuran()[1] - 2) + kanan)]), height=1)

        def sisi():
            return Window(width=1, char=S["tepi"], style="class:aksen")

        kotak_input = HSplit([
            garis_input(sudut[0], sudut[1]),
            VSplit([sisi(), self.jendela_input, sisi()], height=lambda: D.exact(self.tinggi_input())),
            garis_input(sudut[2], sudut[3])])

        utama = HSplit([
            Window(FormattedTextControl(self.teks_kepala), height=lambda: D.exact(self.tinggi_kepala()),
                   always_hide_cursor=True),
            Window(height=1, char=S["garis"], style="class:garis"),
            chat,
            saat(lambda: bool(self.btw), teks(self.teks_btw)),
            saat(lambda: bool(self.dialog) and self.dialog["jenis"] != "jawab", self.jendela_dialog),
            saat(lambda: bool(self.dialog) and self.dialog["jenis"] == "jawab",
                 teks(lambda: [("class:aksen bold", self.dialog["judul"] if self.dialog else ""),
                               ("class:redup", "  (esc batal)")])),
            saat(lambda: bool(self.overlay) and self.overlay.get("lihat") is None, self.jendela_cari),
            saat(lambda: bool(self.overlay) and self.overlay.get("lihat") is not None,
                 Window(height=0)),
            saat(lambda: bool(self.overlay),
                 Window(KontrolPopup(self.teks_overlay, self.gulir_popup), dont_extend_height=True)),
            saat(lambda: bool(self.teks_sibuk()), teks(self.teks_sibuk)),
            ConditionalContainer(kotak_input, filter=tidak_modal),
            saat(lambda: bool(self.popup) and not self.overlay, teks(self.teks_popup)),
            ConditionalContainer(Window(FormattedTextControl(self.teks_status), height=1),
                                 filter=tidak_modal & Condition(lambda: not self.popup)),
        ])
        berjalan = Condition(lambda: bool(self.anim) and self.anim["t0"] is not None)
        layout = HSplit([ConditionalContainer(utama, filter=~berjalan),
                         ConditionalContainer(self.jendela_anim, filter=berjalan)])
        truecolor = os.environ.get("COLORTERM", "") in ("truecolor", "24bit")
        self.app = Application(layout=Layout(layout, focused_element=self.jendela_input), key_bindings=self.tombol(),
                               style=DynamicStyle(self.gaya), full_screen=True,
                               mouse_support=not os.environ.get("CLAWLITE_NO_MOUSE"), erase_when_done=True,
                               color_depth=ColorDepth.TRUE_COLOR if truecolor else None)
        self.app.ttimeoutlen, self.app.timeoutlen = 0.05, 0.1   # Esc langsung kerasa

    def cari_berubah(self, _):
        if self.overlay:
            self.overlay["posisi"] = 0

    def tempelkan(self, data):
        data = data.replace("\r\n", "\n").replace("\r", "\n")
        if "\n" in data.rstrip("\n") or len(data) > BATAS_TEMPEL:
            self.input.insert_text(self.tempel.simpan(data))
        elif data:
            self.input.insert_text(POLA_TEMPEL.sub("", data))

    def bentang_tempel(self):
        """Buka placeholder terdekat di kiri kursor (atau yang pertama) jadi teks biasa buat diedit."""
        teks, pos = self.input.text, self.input.cursor_position
        cocok = [m for m in POLA_TEMPEL.finditer(teks) if m.group(0) in self.tempel.isi]
        if not cocok:
            return False
        m = next((m for m in reversed(cocok) if m.start() < pos), cocok[0])
        isi = self.tempel.isi[m.group(0)]
        self.input.set_document(Document(teks[:m.start()] + isi + teks[m.end():], m.start() + len(isi)))
        return True

    def tombol(self):
        kb = KeyBindings()
        di_input = Condition(lambda: self.app.layout.has_focus(self.jendela_input))
        di_dialog = Condition(lambda: self.app.layout.has_focus(self.jendela_dialog) and bool(self.dialog))
        di_cari = Condition(lambda: self.app.layout.has_focus(self.jendela_cari) and bool(self.overlay))
        di_anim = Condition(lambda: bool(self.anim))
        lihat = Condition(lambda: bool(self.overlay) and self.overlay.get("lihat") is not None)
        kosong = Condition(lambda: not self.input.text)
        jawab = Condition(lambda: bool(self.dialog) and self.dialog["jenis"] == "jawab")

        @kb.add(Keys.Any, filter=di_anim, eager=True)
        @kb.add("escape", filter=di_anim, eager=True)
        @kb.add("enter", filter=di_anim, eager=True)
        def lewati(e):
            self.anim["event"].set()

        @kb.add("c-c")
        def ctrl_c(e):
            if self.anim:
                return self.anim["event"].set()
            if self.overlay:
                return self.tutup_overlay()
            if self.sibuk:
                return self.batalkan()
            if jawab():
                return self.selesaikan_dialog(None)
            if self.input.text:
                self.input.reset()
            else:
                self.toast("Ctrl+D atau /exit buat keluar")

        @kb.add("c-d", filter=di_input)
        def ctrl_d(e):
            if not self.input.text and not self.sibuk:
                self.selesai_app("exit")
            else:
                self.input.delete()

        @kb.add("c-o", filter=Condition(lambda: not self.dialog))
        def ctrl_o(e):
            self.tutup_overlay() if self.overlay else self.toggle_terakhir()

        @kb.add(Keys.ScrollUp)
        def roda_atas(e):
            self.gulir_chat(3)

        @kb.add(Keys.ScrollDown)
        def roda_bawah(e):
            self.gulir_chat(-3)

        @kb.add("pageup", filter=di_input)
        def pg_atas(e):
            self.gulir_chat(max(1, self.tinggi_chat - 2))

        @kb.add("pagedown", filter=di_input)
        def pg_bawah(e):
            self.gulir_chat(-max(1, self.tinggi_chat - 2))

        @kb.add("end", filter=di_input & kosong)
        def ke_bawah(e):
            self.gulir = 0

        @kb.add("home", filter=di_input & kosong)
        def ke_atas(e):
            self.gulir = 10 ** 9

        @kb.add(Keys.BracketedPaste, filter=di_input)
        def paste(e):
            self.tempelkan(e.data)

        @kb.add(Keys.BracketedPaste, filter=di_cari)
        def paste_cari(e):
            self.cari.insert_text(" ".join(e.data.split()))

        @kb.add("enter", filter=di_input)
        def enter(e):
            if e.app.key_processor.input_queue:          # paste tanpa bracketed paste: jangan kirim
                return self.input.insert_text("\n")
            if self.popup:
                jenis, nilai, _ = self.popup[self.pilih_popup]
                if not (jenis == "cmd" and self.input.text in self.perintah):
                    return self.terima_popup()
            doc = self.input.document
            if doc.char_before_cursor == "\\" and doc.is_cursor_at_the_end:
                self.input.delete_before_cursor()
                return self.input.insert_text("\n")
            self.kirim_input()

        @kb.add("c-j", filter=di_input)
        @kb.add("escape", "enter", filter=di_input)
        def baris_baru(e):
            self.input.insert_text("\n")

        milih_btw = di_input & Condition(lambda: bool(self.btw and self.btw.get("pilih") is not None
                                                     and not self.popup and not self.input.text))

        @kb.add("up", filter=milih_btw, eager=True)
        @kb.add("down", filter=milih_btw, eager=True)
        def btw_geser(e):
            self.btw["pilih"] = 1 - self.btw["pilih"]

        @kb.add("enter", filter=milih_btw, eager=True)
        def btw_ok(e):
            self.pilih_btw(self.btw["pilih"])

        @kb.add("escape", filter=di_input)
        def esc(e):
            if self.btw and not self.popup:             # Esc pertama cuma nutup panel btw
                self.btw = None
            elif self.popup:
                self.popup, self.popup_mati = [], self.input.text
            elif jawab():
                self.selesaikan_dialog(None)
            elif self.sibuk:
                self.esc_stop()

        @kb.add("tab", filter=di_input)
        def tab(e):
            if self.popup:
                self.terima_popup()
            else:
                self.input.insert_text("    ")

        @kb.add("up", filter=di_input)
        def atas(e):
            if self.popup:
                self.pilih_popup = (self.pilih_popup - 1) % len(self.popup)
            elif self.input.document.cursor_position_row > 0:
                self.input.cursor_up()
            elif not self.input.text and self.antrian and self.sibuk:
                self.ambil_antrian()
            elif not jawab():
                self.jelajah_riwayat(-1)

        @kb.add("down", filter=di_input)
        def bawah(e):
            if self.popup:
                self.pilih_popup = (self.pilih_popup + 1) % len(self.popup)
            elif self.input.document.cursor_position_row < self.input.document.line_count - 1:
                self.input.cursor_down()
            elif not jawab():
                self.jelajah_riwayat(1)

        @kb.add("c-r", filter=di_input & ~jawab)
        def cari_riwayat(e):
            self.buka_cari_riwayat()

        @kb.add("c-e", filter=di_input)
        def ctrl_e(e):
            if not self.bentang_tempel():
                self.input.cursor_position += self.input.document.get_end_of_line_position()

        # ----- dialog -----
        def siap():
            """Abaikan tombol yang masih kebawa dari ngetik, biar gak kepencet Allow."""
            d = self.dialog
            if time.time() - d["muncul"] < 0.6:
                d["muncul"] = time.time()
                return False
            return True

        def geser(n):
            d = self.dialog
            d["posisi"] = (d["posisi"] + n) % len(d["pilihan"])

        @kb.add("up", filter=di_dialog)
        def d_atas(e):
            geser(-1)

        @kb.add("down", filter=di_dialog)
        @kb.add("tab", filter=di_dialog)
        def d_bawah(e):
            geser(1)

        @kb.add("pageup", filter=di_dialog)
        def d_pgup(e):
            self.gulir_popup(-6)

        @kb.add("pagedown", filter=di_dialog)
        def d_pgdn(e):
            self.gulir_popup(6)

        def centang(i):
            self.dialog["centang"].symmetric_difference_update({i})

        @kb.add("enter", filter=di_dialog)
        def d_enter(e):
            if not siap():
                return
            d = self.dialog
            if "centang" in d and d["posisi"] < len(d["pilihan"]) - 1:
                self.selesaikan_dialog(sorted(d["centang"]) or [d["posisi"]])
            else:
                self.selesaikan_dialog(d["posisi"])

        @kb.add("escape", filter=di_dialog, eager=True)
        def d_esc(e):
            if self.btw:
                self.btw = None
                return
            self.selesaikan_dialog(None)

        @kb.add(Keys.Any, filter=di_dialog)
        def d_huruf(e):
            d = self.dialog
            if not siap():
                return
            h = e.data.lower()
            if "centang" in d:
                i = d["posisi"] if h == " " else int(h) - 1 if h.isdigit() else -1
                if 0 <= i < len(d["pilihan"]) - 1:
                    d["posisi"] = i
                    return centang(i)
                if h == " ":
                    return
            if h.isdigit() and 0 < int(h) <= len(d["pilihan"]):
                self.selesaikan_dialog(int(h) - 1)
            elif d["jenis"] == "izin" and h in ("y", "n"):
                self.selesaikan_dialog(0 if h == "y" else 1)

        @kb.add(Keys.BracketedPaste, filter=di_dialog)
        def d_paste(e):
            pass

        # ----- overlay -----
        @kb.add("escape", filter=di_cari, eager=True)
        def o_esc(e):
            self.esc_overlay()

        @kb.add("q", filter=di_cari & lihat)
        def o_q(e):
            self.tutup_overlay()

        @kb.add(Keys.Any, filter=di_cari & lihat)
        def o_abaikan(e):
            pass

        def gulir(n):
            self.gulir_popup(n)

        @kb.add("up", filter=di_cari)
        def o_atas(e):
            gulir(-1)

        @kb.add("down", filter=di_cari)
        @kb.add("c-r", filter=di_cari)
        def o_bawah(e):
            gulir(1)

        @kb.add("pageup", filter=di_cari)
        def o_pgup(e):
            gulir(-10)

        @kb.add("pagedown", filter=di_cari)
        def o_pgdn(e):
            gulir(10)

        @kb.add("enter", filter=di_cari)
        def o_enter(e):
            o = self.overlay
            if o.get("lihat") is not None:
                return self.tutup_overlay()
            item = self.item_tersaring()
            if o["detail"] is None and item:
                o["pilih"](item[max(0, min(o["posisi"], len(item) - 1))][2])
            elif o["detail"] is None and o.get("bebas") and self.cari.text.strip():
                o["pilih"](self.cari.text.strip())
        return kb

    # ---------- kirim & antrian ----------
    def kirim_input(self):
        teks = self.input.text
        if self.dialog and self.dialog["jenis"] == "jawab":
            self.selesaikan_dialog(self.tempel.utuh(teks))   # boleh kosong (= gak diubah)
            return
        if not teks.strip():
            return
        self.input.reset()
        self.popup, self.popup_mati, self.posisi_riwayat = [], None, None
        self.ingat(self.tempel.segmen(teks.strip()))
        self.gulir = 0
        perintah = teks.strip()
        if perintah.split()[0] == "/btw" and len(perintah.split()) > 1:
            return self.mulai_btw(self.tempel.utuh(perintah[4:].strip()))
        if perintah == "/logs":
            return self.buka_log()
        if perintah == "/sessions" or perintah == "/resume":
            return self.buka_sesi()
        self.antrekan(teks.strip())

    def mulai_btw(self, tanya):
        """Pertanyaan sampingan jalan di thread sendiri, kerjaan utama gak keganggu."""
        if self.sibuk:            # agent lagi kerja: tanya dulu mau dikirim ke mana
            self.btw = {"tanya": tanya, "jawab": "", "pilih": 0}
            return self.segarkan()
        self.tanya_btw(tanya)

    def pilih_btw(self, n):
        d = self.btw
        if not d or d.get("pilih") is None:
            return
        if n == 1:
            return self.tanya_btw(d["tanya"])
        self.btw = None
        if self.sibuk and not self.batal_flag:
            cl.MASUKAN.append(d["tanya"])
            self.toast("Masukan dikirim, dibaca setelah langkah ini", "ok")
        else:                     # keburu selesai: jalan sebagai pesan biasa
            self.antrekan(d["tanya"])
        self.segarkan()

    def tanya_btw(self, tanya):
        d = self.btw = {"tanya": tanya, "jawab": ""}
        kerjaan = self.status.label if self.sibuk else "lagi nganggur"
        if self.sibuk and self.alat:
            kerjaan = f"{self.alat['nama']}: {self.alat['sasaran'][:80]}"

        def isi(t):
            d["jawab"] = t
            self.segarkan()

        def jalan():
            try:
                isi(cl.fitur.btw(self.cfg, self.st["sesi"], tanya, kerjaan, isi))
            except BaseException as e:
                isi(f"Gagal: {type(e).__name__}: {cl.bersih(e)[:200]}")
        threading.Thread(target=jalan, daemon=True, name="btw").start()
        self.segarkan()

    def teks_btw(self):
        d = self.btw
        if not d:
            return []
        rows, kolom = self.ukuran()
        lebar = max(16, kolom - 4)
        if d.get("pilih") is not None:
            def ketuk(n):
                def tangani(ev):
                    if ev.event_type == MouseEventType.MOUSE_UP:
                        return self.pilih_btw(n)
                    return NotImplemented
                return tangani
            hasil = [("class:aksen", "╭─ btw " + "─" * max(0, min(lebar, 56) - 6) + "\n"), ("class:aksen", "│ "),
                     ("bold", cl.bersih(" ".join(d["tanya"].split()))[:lebar] + "\n")]
            for n, label in enumerate(("Kirim ke sesi utama", "Tanya aja (ga ganggu)")):
                aktif = d["pilih"] == n
                hasil += [("class:aksen", "│ "),
                          ("class:aksen bold reverse" if aktif else "", (" ❯ " if aktif else "   ") + label + " ", ketuk(n)),
                          ("", "\n")]
            return hasil + [("class:aksen", "╰ "), ("class:redup", "↑↓ pilih · enter · esc batal")]
        baris = []
        for b in (d["jawab"] or "mikir" + S["lagi"]).split("\n"):
            baris += textwrap.wrap(b, lebar) or [""]
        tinggi = max(3, rows // 3)
        hasil = [("class:aksen", "╭─ btw " + "─" * max(0, min(lebar, 56) - 6) + "\n"), ("class:aksen", "│ "),
                 ("bold", ("? " + cl.bersih(d["tanya"]))[:lebar] + "\n")]
        for b in baris[-tinggi:]:
            hasil += [("class:aksen", "│ "), ("", b + "\n")]
        hasil += [("class:aksen", "╰ "), ("class:redup", "Esc tutup · kerja lanjut")]
        return hasil

    def antrekan(self, teks, tampil=True):
        with self.ada:
            self.antrian.append((teks, tampil))
            self.ada.notify()
        self.segarkan()

    def ambil_antrian(self):
        with self.ada:
            if not self.antrian:
                return
            teks, _ = self.antrian.pop()
        self.taruh(teks)

    def esc_stop(self):
        """Stop butuh 3x Esc (atau ketuk), jeda maksimal 3 detik."""
        if not self.sibuk or self.batal_flag:
            return
        kini = time.time()
        if kini - self.esc_waktu > 3:
            self.esc_n = 0
        self.esc_n, self.esc_waktu = self.esc_n + 1, kini
        if self.esc_n >= 3:
            self.esc_n = 0
            return self.batalkan()
        self.toast(f"Esc {3 - self.esc_n}x lagi buat stop", "warn")

    def batalkan(self):
        if not self.sibuk or self.batal_flag:
            return
        self.batal_flag = True
        with self.ada:                       # yang ngantri balik ke composer, gak jalan sendiri
            sisa = [t for t, tampil in self.antrian if tampil]
            self.antrian.clear()
        if sisa:
            self.taruh("\n".join(([self.input.text] if self.input.text else []) + sisa))
        self.selesaikan_dialog(None)
        if self.overlay and self.overlay.get("tutup"):
            self.tutup_overlay()
        cl.hentikan_shell()
        try:
            if self.soket:
                self.soket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.toast("Task cancelled", "warn")

    def cetak_pesan(self, teks):
        baris = self.tempel.ringkas(cl.bersih(teks)).split("\n")
        if len(baris) > 12:
            baris = baris[:10] + [f"{S['lagi']} {len(baris) - 10} baris lagi"]
        self.cetak("")
        isi = Text.assemble((S["prompt"] + " ", f"bold {aksen()}"), ("\n".join(baris), "#f5f5f5"))
        self.cetak(Padding(isi, (0, 1), style="on #1c1d21"))

    def cuma_baca(self, utuh):
        k, _, a = utuh.strip().partition(" ")
        a = a.strip()
        return (k in ("/help", "/files") or (k in ("/tasks", "/memory", "/pref") and a != "clear")
                or (k in ("/skills", "/plugins") and not a.startswith("hapus")) or (k in ("/context", "/harga") and not a))

    def proses(self, teks, tampil):
        utuh = self.tempel.utuh(teks)
        perintah = teks.startswith("/") and "\n" not in teks and not POLA_TEMPEL.match(teks)
        kata = utuh.split()[0] if utuh.split() else ""
        bawaan = perintah and re.search(rf"(?m)^{re.escape(kata)}(?![\w-])", cl.BANTUAN) is not None
        if tampil and not bawaan:                # command menu gak ninggalin jejak di chat
            self.cetak_pesan(teks)
        lama = dict(self.cfg)
        lama_model = cl.provider(self.cfg)["model"]
        pesan_akhir = self.st["messages"][-1] if self.st["messages"] else None
        sesi_lama = self.st["sesi"]["id"]
        if perintah and self.cuma_baca(utuh):
            self.tangkap = []
        try:
            hasil = cl.jalankan_baris(utuh, self.cfg, self.st, perintah=perintah,
                                      catatan="" if perintah else catatan_mention(utuh))
        finally:
            tangkap, self.tangkap = self.tangkap, None
        if tangkap:
            self.buka_lihat(kata, tangkap)
        if hasil in ("exit", "gateway", "dashboard", "setup"):
            return self.di_loop(self.selesai_app, hasil)

        def satu_baris(pesan):
            self.cetak(Text(f"{S['ok']} ", style=HIJAU) + Text(pesan, style=ABU))
        if self.cfg["aktif"] != lama.get("aktif"):
            satu_baris(f"Provider diganti: {self.cfg['aktif']} {S['titik']} {cl.provider(self.cfg)['model']} {S['titik']} obrolan baru")
        elif cl.provider(self.cfg)["model"] != lama_model:
            satu_baris(f"Model diganti: {cl.provider(self.cfg)['model']} {S['titik']} obrolan baru")
        elif kata in ("/clear", "/new"):
            satu_baris("Sesi baru")
        elif kata == "/resume" and self.st["sesi"]["id"] != sesi_lama:
            self.cetak_sesi_lama()
        elif kata in ("/key", "/tavily", "/github") and perintah:
            self.toast("Settings updated", "ok")
        elif (not perintah and (not self.st["messages"] or self.st["messages"][-1] is pesan_akhir)
              and self.st["sesi"]["id"] == sesi_lama and not self.batal_flag):
            self.toast("Gagal, cek pesan error di atas", "err")

    def pekerja(self):
        self.utas_kerja = threading.current_thread()
        while True:
            with self.ada:
                while not self.antrian and self.keluar is None:
                    self.ada.wait()
                if self.keluar is not None:
                    return
                teks, tampil = self.antrian.popleft()
            self.sibuk, self.batal_flag, self.mulai_giliran = True, False, time.time()
            self.status.label, self.soket = "", None
            self.segarkan()
            try:
                self.proses(teks, tampil)
            except (KeyboardInterrupt, EOFError):
                self.cetak(Text("(dibatalkan)", style="bold"))
            except BaseException as e:
                self.cetak(Text(f"{S['gagal']} Error tampilan: {type(e).__name__}: {cl.bersih(e)}", style=ERROR))
            finally:
                self.batal_flag_akhir = self.batal_flag
                self.sibuk, self.batal_flag, self.tangkap = False, False, None
                self.hidup, self.pikir, self.alat, self.ultra = "", None, None, None
                self.esc_n = 0
                self.args_kini, self.status.label = None, ""
                sisa = []
                while cl.MASUKAN:             # masukan yang belum sempat kebaca
                    sisa.append(cl.MASUKAN.popleft())
                if sisa and self.batal_flag_akhir:
                    self.taruh("\n".join(([self.input.text] if self.input.text else []) + sisa))
                elif sisa:
                    self.antrekan("\n".join(sisa))
                try:
                    self.tutup_grup()
                    self.commit_tasks()
                    self.perintah = daftar_perintah()
                    self.hitung_info()
                except Exception:
                    pass
                self.segarkan()

    def selesai_app(self, alasan):
        if self.keluar is None:
            self.keluar = alasan
            self.selesaikan_dialog(None)
            if self.overlay and self.overlay.get("tutup"):
                self.tutup_overlay()
            with self.ada:
                self.ada.notify_all()
            if self.app.is_running:
                self.app.exit()

    def cetak_sesi_lama(self):
        """Abis milih sesi di dashboard: tampilin ringkasan obrolan terakhirnya."""
        log = self.st["sesi"].get("log", [])
        if not log:
            return
        self.cetak(Text(f"Lanjut sesi: {cl.bersih(self.st['sesi']['judul'])}", style="bold"))
        for b in [b for b in log if b.startswith(("User: ", "AI: "))][-6:]:
            saya = b.startswith("User: ")
            isi = " ".join(cl.bersih(b.partition(": ")[2]).split())[:200]
            self.cetak(Text((S["prompt"] if saya else S["ai"]) + " ", style=f"bold {aksen()}") + Text(isi, style="" if saya else ABU))
        for b in log:
            if b.startswith("User: "):
                self.ingat([b[6:]], simpan=False)

    async def detak(self):
        while True:
            aktif = self.sibuk or (self.pesan_toast and self.pesan_toast[2] > time.time() - 1)
            await asyncio.sleep(0.05 if self.anim else 0.12 if aktif else 0.5)
            if self.sibuk and time.time() - self.ctx_waktu >= 1:
                self.ctx_waktu = time.time()
                self.hitung_info()
            if aktif or self.anim:
                self.app.invalidate()

    async def utama(self):
        self.loop = asyncio.get_running_loop()
        try:
            self.loop.add_signal_handler(signal.SIGTERM, self.selesai_app, "exit")
        except (NotImplementedError, RuntimeError, ValueError):
            pass
        kerja = threading.Thread(target=self.pekerja, daemon=True)

        def mulai():
            self.app.create_background_task(self.detak())
            kerja.start()

        self.hitung_info()
        self.cetak_sesi_lama()
        self.cetak(Text(f"enter kirim {S['titik']} / command {S['titik']} @ file {S['titik']} ketuk baris "
                        f"{'▸' if S is UNICODE else '>'} atau ctrl+o buat buka {S['titik']} pgup/pgdn atau usap "
                        "buat scroll", style=ABU))
        with patch_stdout(raw=True):
            await self.app.run_async(pre_run=mulai)
        try:
            self.loop.remove_signal_handler(signal.SIGTERM)
        except (NotImplementedError, RuntimeError, ValueError):
            pass

HOOK = ("console", "spin", "Layar", "pakai_tool", "tanya_user", "izin", "izin_tulis", "info", "tanya_pilihan",
        "tampil_tasks", "segarkan_tasks", "ringkasan", "sse", "DIBATALKAN", "padatkan", "konfirmasi_auto_all",
        "pilih_menu", "pilih_model", "konfirmasi_ultra", "animasi_ultra", "ultra_spawn", "ultra_progres",
        "tulis_mentah", "keluaran_live", "prompt", "banner", "set_api")

def jalan(modul, cfg, sesi=None):
    """Return "gateway", "dashboard", "setup", atau None."""
    global cl, UI, S
    cl = modul
    S = pilih_simbol()
    for urutan in ("\x1b[13;2u", "\x1b[27;2;13~"):       # Shift+Enter di terminal yang bisa bedain
        ANSI_SEQUENCES[urutan] = Keys.ControlJ
    asli = {n: getattr(cl, n) for n in HOOK}
    pembuka = urllib.request._opener
    ui = UI = Tampilan(cfg)
    if sesi:
        ui.st = {"messages": cl.muat_sesi(cfg, sesi), "sesi": sesi}
    sse_asli = asli["sse"]

    def sse(res):
        sampingan = threading.current_thread().name == "btw"      # /btw gak ikut kebatalin
        for ev in sse_asli(res):
            if not sampingan:
                cek_batal()
            yield ev
        if not sampingan:
            cek_batal()                      # koneksi diputus jangan dianggap jawaban selesai

    cl.console, cl.spin, cl.Layar = ui.konsol, ui.status, Layar
    cl.pakai_tool, cl.tanya_user, cl.izin, cl.izin_tulis, cl.info = pakai_tool, tanya_user, izin, izin_tulis, info
    cl.segarkan_tasks = lambda: ui.muat_tasks()
    cl.tampil_tasks, cl.ringkasan, cl.sse, cl.DIBATALKAN = tampil_tasks, ringkasan, sse, lambda: ui.batal_flag
    cl.padatkan = bungkus_padatkan(asli["padatkan"])
    cl.konfirmasi_auto_all, cl.tanya_pilihan = konfirmasi_auto_all, tanya_pilihan
    cl.pilih_menu, cl.pilih_model, cl.konfirmasi_ultra = pilih_menu, pilih_model, konfirmasi_ultra
    cl.animasi_ultra, cl.ultra_spawn, cl.ultra_progres = animasi_ultra, ultra_spawn, ultra_progres
    cl.tulis_mentah, cl.keluaran_live, cl.prompt, cl.banner = tulis_mentah, keluaran_live, tanya_teks, banner
    cl.set_api = bungkus_set_api(asli["set_api"])
    urllib.request.install_opener(urllib.request.build_opener(BukaHTTP, BukaHTTPS))
    try:
        asyncio.run(ui.utama())
    finally:
        for n, v in asli.items():
            setattr(cl, n, v)
        urllib.request.install_opener(pembuka)
        UI = None
        # jaga-jaga terminal balik normal (kursor, mouse, bracketed paste)
        sys.__stdout__.write("\x1b[0m\x1b[?25h\x1b[?2004l\x1b[?1000l\x1b[?1003l\x1b[?1006l\x1b[?1015l")
        sys.__stdout__.flush()
    return ui.keluar if ui.keluar in ("gateway", "dashboard", "setup") else None
