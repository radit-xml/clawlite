# Installer ClawLite untuk Windows (PowerShell)
& {
    $ErrorActionPreference = 'Continue'
    $repo = 'https://github.com/radit-xml/clawlite'
    $dir = Join-Path $HOME 'ClawLite'

    function Langkah($n, $teks) { Write-Host ""; Write-Host "* $teks ($n/3)" -ForegroundColor Red }
    function Beres($teks) { Write-Host "  [OK] $teks" -ForegroundColor White }
    function Muat-Path {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                    [Environment]::GetEnvironmentVariable('Path', 'User')
    }
    function Ada-Python { try { & python --version *> $null; return $LASTEXITCODE -eq 0 } catch { return $false } }
    function Pasang($id) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "winget tidak ada. Pasang $id secara manual." }
        winget install -e --id $id --accept-source-agreements --accept-package-agreements
        Muat-Path
    }

    Write-Host ""
    Write-Host "  Claw" -ForegroundColor Red -NoNewline
    Write-Host "Lite installer" -ForegroundColor White
    Write-Host "  Lokasi pasang: $dir"
    if ((Read-Host "  Mulai instalasi? [Y/n]") -match '^[nNtT]') { return }

    try {
        Langkah 1 "Program yang dibutuhkan"
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Pasang 'Git.Git' }
        if (-not (Ada-Python)) { Pasang 'Python.Python.3.13' }
        if (-not (Get-Command git -ErrorAction SilentlyContinue) -or -not (Ada-Python)) {
            throw "git atau python belum terbaca. Tutup PowerShell, buka lagi, lalu ulangi perintah instalasi."
        }
        Beres "git dan Python siap"

        Langkah 2 "ClawLite"
        $file = '/*.py', '/AGENTS.md', '/PANDUAN.md', '/requirements.txt', '/version.json'
        if (Test-Path (Join-Path $dir '.git')) {
            git -C $dir sparse-checkout set --no-cone $file
            git -C $dir pull --ff-only
            if ($LASTEXITCODE -ne 0) { Write-Host "  Pembaruan dilewati, versi yang ada tetap dipakai." }
        } else {
            if ((Test-Path $dir) -and (Get-ChildItem -Force $dir)) { throw "Folder $dir sudah berisi file. Ganti namanya dulu." }
            git clone --filter=blob:none --no-checkout $repo $dir
            if ($LASTEXITCODE -ne 0) { throw "Unduhan gagal. Cek koneksi." }
            git -C $dir sparse-checkout set --no-cone $file
            git -C $dir checkout
            if ($LASTEXITCODE -ne 0) { throw "Gagal menyalin file." }
        }
        Beres "ClawLite terpasang"

        Langkah 3 "Pintasan"
        $pintasan = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\clawlite.cmd'
        "@echo off`r`npython `"$dir\clawlite.py`" %*" | Set-Content -Path $pintasan -Encoding Default
        Beres "Ketik 'clawlite' di terminal untuk menjalankan"
    } catch {
        Write-Host ""
        Write-Host "Gagal: $($_.Exception.Message)" -ForegroundColor Red
        return
    }

    Write-Host ""
    Write-Host "Instalasi selesai. Hasil kerja ada di $dir\Workspace" -ForegroundColor White
    if (-not ((Read-Host "Jalankan ClawLite sekarang? [Y/n]") -match '^[nNtT]')) { python (Join-Path $dir 'clawlite.py') }
}
