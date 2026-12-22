#!/usr/bin/env bash
# Installer ClawLite untuk Termux.

warna() {
    M=$'\033[38;2;229;56;59m'; P=$'\033[38;2;245;245;245m'; A=$'\033[38;2;139;141;148m'
    BM=$'\033[48;2;229;56;59m'; BP=$'\033[48;2;245;245;245m'; B=$'\033[1m'; N=$'\033[0m'
}

kepiting() {
    local baris
    if [ "$1" = 1 ]; then
        baris=(
        "     ${N}${M}█${N}          ${N}${M}█${N} ${N}"
        "    ${N}${M}▀██${N}        ${N}${M}██▀${N}"
        "     ${N}${M}▀▀█${N}${M}${BP}▀▀${N}${M}██${N}${M}${BP}▀▀${N}${M}█▀▀${N} ${N}"
        "       ${N}${M}█${N}${P}${BM}▀${N}${P}${BM}▀${N}${M}██${N}${P}${BM}▀${N}${P}${BM}▀${N}${M}█${N}   ${N}"
        "      ${N}${M}█${N} ${N}${M}█${N}    ${N}${M}█${N} ${N}${M}█${N}  ${N}"
        )
    else
        baris=(
        "    ${N}${M}█${N} ${N}${M}█${N}        ${N}${M}█${N} ${N}${M}█${N}"
        "    ${N}${M}▀██${N}        ${N}${M}██▀${N}"
        "     ${N}${M}▀▀█${N}${M}${BP}▀▀${N}${M}██${N}${M}${BP}▀▀${N}${M}█▀▀${N} ${N}"
        "       ${N}${M}█${N}${P}${BM}▀${N}${P}${BM}▀${N}${M}██${N}${P}${BM}▀${N}${P}${BM}▀${N}${M}█${N}   ${N}"
        "      ${N}${M}█${N} ${N}${M}█${N}    ${N}${M}█${N} ${N}${M}█${N}  ${N}"
        )
    fi
    printf '%s\033[K\n' "${baris[@]}"
}

banner() {
    local tinggi=5 f
    [ "$TTY" = 1 ] && printf '\033[2J\033[H'
    echo
    kepiting 0
    if [ "$TTY" = 1 ]; then
        for f in 1 0 1 0; do
            sleep 0.18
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

# jalan "keterangan" perintah... : animasi selagi perintah berjalan, keluaran masuk log
jalan() {
    local ket="$1" pid i=0 mulai=$SECONDS putar=('·' '✢' '✳' '✶' '✻' '✽')
    shift
    printf '\n=== %s ===\n' "$ket" >>"$LOG"
    "$@" </dev/null >>"$LOG" 2>&1 &
    pid=$!
    if [ "$TTY" = 1 ]; then
        while kill -0 "$pid" 2>/dev/null; do
            printf '\r  %s%s%s %s %s%ss%s\033[K' "$M" "${putar[i % 6]}" "$N" "$ket" "$A" "$((SECONDS - mulai))" "$N"
            i=$((i + 1))
            sleep 0.15
        done
    fi
    wait "$pid" || { echo; return 1; }
    beres "$ket"
}

ambil_kode() {
    git config --global --get-all safe.directory 2>/dev/null | grep -qxF "$DIR" \
        || git config --global --add safe.directory "$DIR"
    if [ -d "$DIR/.git" ]; then
        jalan "Memperbarui ClawLite" git -C "$DIR" pull --ff-only \
            || echo "  Pembaruan dilewati, versi yang ada tetap dipakai."
    elif [ -d "$DIR" ] && [ -n "$(ls -A "$DIR")" ]; then
        : >"$LOG"
        gagal "Folder $DIR sudah berisi file. Ganti namanya dulu agar data tidak tertimpa, lalu ulangi."
    else
        jalan "Mengunduh ClawLite" git clone "$REPO" "$DIR" || gagal "Unduhan gagal. Cek koneksi."
    fi
}

buat_pintasan() {
    local rc="$HOME/.bashrc"
    grep -qF "alias clawlite=" "$rc" 2>/dev/null && return 0
    tanya "Buat pintasan 'clawlite'?" || return 0
    printf "\nalias clawlite='cd %s && python clawlite.py'\n" "$DIR" >>"$rc"
    beres "Pintasan dibuat"
    PINTASAN=1
}

main() {
    REPO="https://github.com/radit-xml/clawlite"
    STORAGE="${CLAWLITE_STORAGE:-/storage/emulated/0}"
    DIR="$STORAGE/ClawLite"
    LOG="$HOME/clawlite-install.log"
    PINTASAN=0
    TTY=0
    (: </dev/tty) 2>/dev/null && [ -t 1 ] && TTY=1
    warna
    command -v pkg >/dev/null 2>&1 || { echo "Installer ini khusus Termux. Untuk OS lain lihat README."; exit 1; }
    : >"$LOG"

    banner
    printf '  Lokasi pasang:\n  %s%s%s\n' "$B" "$DIR" "$N"
    tanya "Mulai instalasi?" || { echo "Dibatalkan."; exit 0; }

    langkah 1 "Akses penyimpanan"
    if [ ! -w "$STORAGE" ]; then
        echo "  Pilih IZINKAN pada jendela yang muncul."
        termux-setup-storage </dev/tty >>"$LOG" 2>&1 || true
        for _ in $(seq 1 60); do [ -w "$STORAGE" ] && break; sleep 2; done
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

    echo
    garis
    printf '%s✓ Instalasi selesai%s\n\n' "$B$P" "$N"
    printf '  Hasil kerja:\n  %s/Workspace\n\n' "$DIR"
    if [ "$PINTASAN" = 1 ]; then
        printf '  Jalankan (setelah Termux dibuka ulang):\n  %sclawlite%s\n' "$M" "$N"
    else
        printf '  Jalankan:\n  %scd %s\n  python clawlite.py%s\n' "$M" "$DIR" "$N"
    fi
    printf '\n  Di layar setup: pilih provider, isi\n  API key, lalu pilih model.\n'
    garis
    if [ "$TTY" = 1 ] && tanya "Jalankan ClawLite sekarang?"; then
        cd "$DIR" && exec python clawlite.py </dev/tty
    fi
}
main "$@"
