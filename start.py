"""Titik masuk buat panel Pterodactyl (Gateway doang, tanpa input di console)."""
import os, signal, sys, time

os.environ["CLAWLITE_PANEL"] = "1"
os.environ["TZ"] = os.environ.get("CLAWLITE_TZ", "WIB-7")      # UTC+7 (WIB), gak butuh tzdata
time.tzset()
sys.stdout.reconfigure(line_buffering=True)

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)

def berhenti(*_):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, berhenti)

try:
    import clawlite
except ImportError as e:
    raise SystemExit(f"Paket belum keinstall ({e.name}). Jalanin: pip install -r requirements.txt")

clawlite.mulai_gateway()
