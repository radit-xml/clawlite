#!/usr/bin/env bash
# Installer ClawLite untuk Termux, Linux, dan macOS.

warna() {
    M=$'\033[38;2;229;56;59m'; P=$'\033[38;2;245;245;245m'; A=$'\033[38;2;139;141;148m'
    BM=$'\033[48;2;229;56;59m'; BP=$'\033[48;2;245;245;245m'; B=$'\033[1m'; R=$'\033[7m'; N=$'\033[0m'
}

kepiting() {
    local baris
    if [ "$1" = 1 ]; then
        baris=(
        "     ${N}${BM} ${N}          ${N}${BM} ${N} "
        "    ${N}${M}${R}▄${N}${BM}  ${N}        ${N}${BM}  ${N}${M}${R}▄${N}"
        "     ${N}${M}${R}▄▄${N}${BM} ${N}${M}${BP}▀▀${N}${BM}  ${N}${M}${BP}▀▀${N}${BM} ${N}${M}${R}▄▄${N} "
        "       ${N}${BM} ${N}${P}${BM}▀▀${N}${BM}  ${N}${P}${BM}▀▀${N}${BM} ${N}   "
        "      ${N}${BM} ${N} ${N}${BM} ${N}    ${N}${BM} ${N} ${N}${BM} ${N}  "
        )
    else
        baris=(
        "    ${N}${BM} ${N} ${N}${BM} ${N}        ${N}${BM} ${N} ${N}${BM} ${N}"
        "    ${N}${M}${R}▄${N}${BM}  ${N}        ${N}${BM}  ${N}${M}${R}▄${N}"
        "     ${N}${M}${R}▄▄${N}${BM} ${N}${M}${BP}▀▀${N}${BM}  ${N}${M}${BP}▀▀${N}${BM} ${N}${M}${R}▄▄${N} "
        "       ${N}${BM} ${N}${P}${BM}▀▀${N}${BM}  ${N}${P}${BM}▀▀${N}${BM} ${N}   "
        "      ${N}${BM} ${N} ${N}${BM} ${N}    ${N}${BM} ${N} ${N}${BM} ${N}  "
        )
    fi
    printf '%s\033[K\n' "${baris[@]}"
}

# jeda pakai bawaan bash: program 'sleep' bisa hilang sebentar selagi paket di-upgrade
jeda() {
    if [ "$TERMUX" = 1 ]; then read -r -t "$1" -u 9 _ 2>/dev/null || :; else sleep "$1"; fi
}

banner() {
    local tinggi=5 f
    [ "$TTY" = 1 ] && printf '\033[2J\033[H'
    echo
    kepiting 0
    if [ "$TTY" = 1 ]; then
        for f in 1 0 1 0; do
            jeda 0.18
            printf '\033[%dA' "$tinggi"
            kepiting "$f"
        done
    fi
    printf '\n    %s%sClaw%sLite%s  %sinstaller%s\n' "$B" "$M" "$P" "$N" "$A" "$N"
    printf '    %sAI Agent untuk terminal Android%s\n' "$A" "$N"
    garis
}

garis() { printf '%s──────────────────────────────────────%s\n' "$M" "$N"; }
langkah() { printf '\n%s◆%s %s%s%s %s(%s/3)%s\n' "$M" "$N" "$B" "$2" "$N" "$A" "$1" "$N"; }
beres() { printf '\r  %s✓%s %s\033[K\n' "$P" "$N" "$1"; }
gagal() {
    printf '\n%s✗ Gagal:%s %s\n' "$M" "$N" "$1" >&2
    [ -s "$LOG" ] && { echo; tail -n 8 "$LOG" >&2; printf '\n%sLog lengkap: %s%s\n' "$A" "$LOG" "$N" >&2; }
    exit 1
}

# tanya "pertanyaan" -> 0 kalau ya (bawaan: ya)
tanya() {
    local j=""
    [ "$TTY" = 1 ] || return 0
    printf '\n%s❯%s %s %s[Y/n]%s ' "$M" "$N" "$1" "$A" "$N"
    read -r j </dev/tty || j=""
    case "$j" in [nNtT]*) return 1 ;; *) return 0 ;; esac
}

# jalan "keterangan" perintah... : log tampil langsung di bawah judul, lalu diringkas jadi satu centang.
# Sengaja hanya memakai perintah bawaan bash, karena program sistem bisa diganti selagi upgrade.
jalan() {
    local ket="$1" pid i=0 n=0 mulai=$SECONDS baris sisa="" log=() l kode=0
    local putar=('·' '✢' '✳' '✶' '✻' '✽')
    shift
    printf '\n=== %s ===\n' "$ket" >>"$LOG"
    exec 8<"$LOG"
    while IFS= read -r -u 8 baris; do :; done          # lewati log langkah sebelumnya
    "$@" </dev/null >>"$LOG" 2>&1 &
    pid=$!
    if [ "$TTY" = 1 ]; then
        while kill -0 "$pid" 2>/dev/null; do
            while IFS= read -r -u 8 baris; do
                baris="$sisa$baris"; sisa=""
                baris="${baris%$'\r'}"; baris="${baris##*$'\r'}"
                baris="${baris//$'\t'/ }"; baris="${baris//$'\033'/}"
                [ -n "${baris// /}" ] && log+=("$baris")
            done
            sisa="$sisa$baris"
            [ "${#log[@]}" -gt 4 ] && log=("${log[@]: -4}")
            [ "$n" -gt 0 ] && printf '\033[%dA' "$n"
            printf '\r  %s%s%s %s %s%ss%s\033[K\n' "$M" "${putar[i % 6]}" "$N" "$ket" "$A" "$((SECONDS - mulai))" "$N"
            n=1
            for l in "${log[@]}"; do
                printf '  %s│ %s%s\033[K\n' "$A" "${l:0:32}" "$N"
                n=$((n + 1))
            done
            printf '\033[J'
            i=$((i + 1))
            jeda 0.15
        done
        [ "$n" -gt 0 ] && printf '\033[%dA\r\033[J' "$n"      # tutup blok log
    fi
    wait "$pid" || kode=1
    exec 8<&-
    [ "$kode" = 0 ] && beres "$ket"
    return "$kode"
}

# hanya file yang dipakai ClawLite yang ditaruh di HP (README, gambar, installer tidak)
pilih_file() {
    git -C "$DIR" sparse-checkout set --no-cone '/*.py' '/AGENTS.md' '/PANDUAN.md' '/requirements.txt' '/version.json'
}

unduh() {
    git clone --filter=blob:none --no-checkout "$REPO" "$DIR" && pilih_file && git -C "$DIR" checkout
}

ambil_kode() {
    git config --global --get-all safe.directory 2>/dev/null | grep -qxF "$DIR" \
        || git config --global --add safe.directory "$DIR"
    if [ -d "$DIR/.git" ]; then
        pilih_file >>"$LOG" 2>&1 || true
        jalan "Memperbarui ClawLite" git -C "$DIR" pull --ff-only \
            || echo "  Pembaruan dilewati, versi yang ada tetap dipakai."
    elif [ -d "$DIR" ] && [ -n "$(ls -A "$DIR")" ]; then
        : >"$LOG"
        gagal "Folder $DIR sudah berisi file. Ganti namanya dulu agar data tidak tertimpa, lalu ulangi."
    else
        jalan "Mengunduh ClawLite" unduh || gagal "Unduhan gagal. Cek koneksi."
    fi
}

buat_pintasan() {
    local rc="$HOME/.bashrc"
    case "${SHELL:-}" in *zsh) rc="$HOME/.zshrc" ;; esac
    grep -qF "alias clawlite=" "$rc" 2>/dev/null && return 0
    tanya "Buat pintasan 'clawlite'?" || return 0
    printf "\nalias clawlite='cd %s && %s clawlite.py'\n" "$DIR" "$PY" >>"$rc"
    beres "Pintasan dibuat"
    PINTASAN=1
}

# ---------- Linux & macOS ----------
pasang_sistem() {
    local s=""
    [ "$(id -u)" = 0 ] || s="sudo"
    if command -v brew >/dev/null 2>&1; then brew install git python
    elif command -v apt-get >/dev/null 2>&1; then $s apt-get update && $s apt-get install -y git python3 python3-pip
    elif command -v dnf >/dev/null 2>&1; then $s dnf install -y git python3 python3-pip
    elif command -v pacman >/dev/null 2>&1; then $s pacman -S --needed --noconfirm git python python-pip
    else return 1
    fi
}

lengkap() {
    command -v git >/dev/null 2>&1 && git --version >/dev/null 2>&1 \
        && command -v python3 >/dev/null 2>&1 && python3 -m pip --version >/dev/null 2>&1
}

desktop() {
    DIR="${CLAWLITE_DIR:-$HOME/ClawLite}"
    PY=python3
    banner
    printf '  Lokasi pasang:\n  %s%s%s\n' "$B" "$DIR" "$N"
    tanya "Mulai instalasi?" || { echo "Dibatalkan."; exit 0; }

    langkah 1 "Program yang dibutuhkan"
    if ! lengkap; then
        tanya "Pasang git dan Python sekarang?" || gagal "Pasang git, python3, dan pip, lalu ulangi."
        # langsung tampil di layar: bisa jadi meminta kata sandi sudo
        if [ "$TTY" = 1 ]; then pasang_sistem </dev/tty; else pasang_sistem </dev/null; fi \
            || gagal "Pemasangan otomatis gagal. Pasang git, python3, dan pip secara manual."
        lengkap || gagal "git, python3, atau pip masih belum tersedia."
    fi
    beres "git dan Python siap"

    langkah 2 "ClawLite"
    ambil_kode

    langkah 3 "Pintasan"
    buat_pintasan
    selesai
}

selesai() {
    echo
    garis
    printf '%s✓ Instalasi selesai%s\n\n' "$B$P" "$N"
    printf '  Hasil kerja:\n  %s/Workspace\n\n' "$DIR"
    if [ "$PINTASAN" = 1 ]; then
        printf '  Jalankan (tutup & buka lagi terminal):\n  %sclawlite%s\n' "$M" "$N"
    else
        printf '  Jalankan:\n  %scd %s\n  %s clawlite.py%s\n' "$M" "$DIR" "$PY" "$N"
    fi
    printf '\n  Di layar setup: pilih provider, isi\n  API key, lalu pilih model.\n'
    garis
    if [ "$TTY" = 1 ] && tanya "Jalankan ClawLite sekarang?"; then
        # <&1 = terminal asli; macOS menolak input dari /dev/tty
        cd "$DIR" && exec "$PY" clawlite.py <&1
    fi
}

main() {
    REPO="https://github.com/radit-xml/clawlite"
    STORAGE="${CLAWLITE_STORAGE:-/storage/emulated/0}"
    DIR="$STORAGE/ClawLite"
    LOG="$HOME/clawlite-install.log"
    PINTASAN=0
    TTY=0
    (: </dev/tty) 2>/dev/null && [ -t 1 ] && TTY=1
    exec 9<> <(:)
    warna
    : >"$LOG"
    TERMUX=0; PY=python
    command -v pkg >/dev/null 2>&1 && [ -n "${PREFIX:-}" ] && TERMUX=1
    if [ "$TERMUX" = 0 ]; then
        case "$(uname -s)" in
            Linux|Darwin) desktop; return ;;
            *) echo "Di Windows pakai install.ps1, lihat README."; exit 1 ;;
        esac
    fi

    banner
    printf '  Lokasi pasang:\n  %s%s%s\n' "$B" "$DIR" "$N"
    tanya "Mulai instalasi?" || { echo "Dibatalkan."; exit 0; }

    langkah 1 "Akses penyimpanan"
    if [ ! -w "$STORAGE" ]; then
        echo "  Pilih IZINKAN pada jendela yang muncul."
        termux-setup-storage </dev/tty >>"$LOG" 2>&1 || true
        for _ in $(seq 1 60); do [ -w "$STORAGE" ] && break; jeda 2; done
        [ -w "$STORAGE" ] || gagal "Izin penyimpanan belum diberikan. Aktifkan izin file untuk Termux, lalu ulangi."
    fi
    beres "Penyimpanan siap"

    langkah 2 "Paket yang dibutuhkan"
    printf '  %sBisa beberapa menit, jangan tutup Termux.%s\n' "$A" "$N"
    jalan "Memperbarui daftar paket" pkg update -y || gagal "Cek koneksi, atau jalankan: termux-change-repo"
    jalan "Memperbarui paket lama" env DEBIAN_FRONTEND=noninteractive \
        apt-get -y -o Dpkg::Options::=--force-confold upgrade || gagal "Jalankan 'pkg upgrade' lalu ulangi."
    jalan "Memasang git, python, pip" pkg install -y git python python-pip || gagal "Pemasangan paket gagal."

    langkah 3 "ClawLite"
    ambil_kode
    buat_pintasan
    selesai
}
main "$@"
