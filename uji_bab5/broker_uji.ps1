<#
Pengelola broker MQTT untuk uji Bab 5 (Opsi 1: broker terbatas, hanya 127.0.0.1 dan hotspot 192.168.137.1).

Skrip ini TIDAK mengubah apa pun kecuali operator menjalankan aksi 'siapkan' atau 'pulihkan'
di PowerShell "Run as Administrator". Konfigurasi service (D:\Mosquitto\mosquitto.conf) TIDAK PERNAH diubah;
yang diubah sementara hanya status service (Stop) dan jenis start (Manual), lalu dikembalikan oleh 'pulihkan'.

  powershell -ExecutionPolicy Bypass -File uji_bab5\broker_uji.ps1 cek              # hanya memeriksa
  powershell -ExecutionPolicy Bypass -File uji_bab5\broker_uji.ps1 siapkan          # ADMIN: backup + stop + Manual
  powershell -ExecutionPolicy Bypass -File uji_bab5\broker_uji.ps1 jalankan         # broker uji (jendela tetap terbuka)
  powershell -ExecutionPolicy Bypass -File uji_bab5\broker_uji.ps1 pulihkan         # ADMIN: kembali persis seperti backup
Tambahkan -Coba pada 'siapkan' / 'pulihkan' untuk melihat rencana tanpa mengubah apa pun.
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('cek', 'siapkan', 'jalankan', 'pulihkan')]
    [string]$Aksi,
    [switch]$Coba
)
$ErrorActionPreference = 'Stop'

$DirUji     = $PSScriptRoot
$Conf       = Join-Path $DirUji 'mosquitto_uji.conf'
$DirHasil   = Join-Path $DirUji 'hasil'
$FileBackup = Join-Path $DirHasil 'backup_service_mosquitto.json'
$NamaSvc    = 'mosquitto'
$IpHotspot  = '192.168.137.1'
$ExeDefault = 'D:\Mosquitto\mosquitto.exe'

function Tulis([string]$teks, [string]$warna = 'Gray') { Write-Host $teks -ForegroundColor $warna }
function Ok([string]$teks)    { Tulis "  [OK]    $teks" 'Green' }
function Awas([string]$teks)  { Tulis "  [AWAS]  $teks" 'Yellow' }
function Salah([string]$teks) { Tulis "  [GAGAL] $teks" 'Red' }

function Test-Admin {
    $p = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-InfoSvc {
    $c = Get-CimInstance Win32_Service -Filter "Name='$NamaSvc'" -ErrorAction SilentlyContinue
    if (-not $c) { return $null }
    $exe = ($c.PathName -replace '^"([^"]+)".*$', '$1')
    return [pscustomobject]@{
        Status = $c.State; StartMode = $c.StartMode; Delayed = [bool]$c.DelayedAutoStart
        PathName = $c.PathName; Exe = $exe; ConfSvc = (Join-Path (Split-Path $exe) 'mosquitto.conf')
    }
}

function Get-Pendengar {
    @(Get-NetTCPConnection -LocalPort 1883 -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object {
            $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
            [pscustomobject]@{ Alamat = $_.LocalAddress; PID = $_.OwningProcess; Proses = $p.ProcessName }
        })
}

function Test-Tcp([string]$ip) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { return ($c.ConnectAsync($ip, 1883).Wait(1000) -and $c.Connected) }
    catch { return $false }
    finally { $c.Close() }
}

function Get-Hash([string]$path) {
    if (Test-Path $path) { return (Get-FileHash -Algorithm SHA256 $path).Hash }
    return $null
}

function Get-ExeMosquitto {
    $s = Get-InfoSvc
    if ($s -and (Test-Path $s.Exe)) { return $s.Exe }
    return $ExeDefault
}

# ------------------------------------------------------------------ cek (hanya membaca)
function Invoke-Cek {
    Tulis "=== Pemeriksaan broker & jaringan ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) ===" 'Cyan'

    $s = Get-InfoSvc
    if ($s) {
        $mode = $s.StartMode + $(if ($s.Delayed) { ' (delayed)' } else { '' })
        Tulis "Service '$NamaSvc': status $($s.Status), start $mode"
        Tulis "  exe : $($s.Exe)"
        if (Test-Path $s.ConfSvc) {
            $aktif = (Get-Content $s.ConfSvc | Where-Object { $_ -match '^\s*[^#\s]' }) -join ' | '
            Tulis "  conf service: $($s.ConfSvc) -> $aktif"
        }
    } else { Awas "Service '$NamaSvc' tidak ditemukan" }

    if (Test-Path $FileBackup) {
        $b = Get-Content $FileBackup -Raw | ConvertFrom-Json
        Tulis "Backup kondisi awal: ADA (dibuat $($b.Waktu): status $($b.Status), start $($b.StartMode))"
    } else { Tulis "Backup kondisi awal: belum ada (dibuat otomatis oleh 'siapkan')" }

    $hs = Get-NetIPAddress -IPAddress $IpHotspot -ErrorAction SilentlyContinue
    if ($hs) { Ok "Mobile Hotspot aktif ($IpHotspot di '$($hs.InterfaceAlias)')" }
    else { Awas "Mobile Hotspot BELUM aktif ($IpHotspot tidak ada)" }

    foreach ($p in Get-NetConnectionProfile -ErrorAction SilentlyContinue) {
        Tulis "Jaringan: '$($p.Name)' lewat $($p.InterfaceAlias), profil $($p.NetworkCategory)"
    }
    $fw = (Get-NetFirewallProfile | ForEach-Object { "$($_.Name)=$(if ($_.Enabled) { 'aktif' } else { 'NONAKTIF' })" }) -join ', '
    Tulis "Firewall Windows: $fw"

    $pd = Get-Pendengar
    if ($pd.Count -eq 0) {
        Awas "Tidak ada broker yang mendengarkan di port 1883"
    } else {
        foreach ($x in $pd) { Tulis "Port 1883 didengarkan: $($x.Alamat)  (PID $($x.PID) $($x.Proses))" }
        $alamat = $pd | ForEach-Object { $_.Alamat }
        if ($alamat -contains '0.0.0.0' -or $alamat -contains '::') {
            Awas "Broker TERBUKA di semua antarmuka (konfigurasi service). Belum Opsi 1."
        } else {
            Ok "Broker TERBATAS: hanya $($alamat -join ', ') (Opsi 1)"
        }
    }

    if (Test-Tcp '127.0.0.1') { Ok "127.0.0.1:1883 bisa disambung (dipakai GUI & logger)" }
    else { Awas "127.0.0.1:1883 tidak bisa disambung" }
    if ($hs) {
        if (Test-Tcp $IpHotspot) { Ok "${IpHotspot}:1883 bisa disambung (dipakai ESP32 & CV)" }
        else { Awas "${IpHotspot}:1883 tidak bisa disambung" }
    }
    # Alamat laptop di jaringan lain (Wi-Fi UGM, dll.): pada Opsi 1 HARUS menolak
    $lain = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
        $_.IPAddress -notlike '127.*' -and $_.IPAddress -ne $IpHotspot -and $_.IPAddress -notlike '169.254.*' }
    foreach ($a in $lain) {
        if (Test-Tcp $a.IPAddress) { Awas "Broker BISA dijangkau lewat alamat '$($a.InterfaceAlias)' (port 1883 terbuka ke jaringan itu)" }
        else { Ok "Broker TIDAK dapat dijangkau lewat alamat '$($a.InterfaceAlias)'" }
    }
}

# ------------------------------------------------------------------ siapkan (ADMIN)
function Invoke-Siapkan {
    $s = Get-InfoSvc
    if (-not $s) { Salah "Service '$NamaSvc' tidak ditemukan. Opsi 1 tetap bisa: langsung 'jalankan'."; return }
    Tulis "Kondisi sekarang: status $($s.Status), start $($s.StartMode)$(if ($s.Delayed) {' (delayed)'})"
    Tulis "Rencana: (1) simpan backup kondisi awal, (2) Stop-Service $NamaSvc, (3) start = Manual."
    Tulis "         Konfigurasi service $($s.ConfSvc) TIDAK diubah."
    if ($Coba) { Tulis "-Coba: tidak ada yang diubah." 'Cyan'; return }
    if (-not (Test-Admin)) { Salah "Perlu PowerShell 'Run as Administrator'."; exit 1 }

    New-Item -ItemType Directory -Force $DirHasil | Out-Null
    if (Test-Path $FileBackup) {
        Awas "Backup sudah ada, TIDAK ditimpa (agar kondisi paling awal tetap tersimpan): $FileBackup"
    } else {
        [pscustomobject]@{
            Waktu = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); Status = $s.Status; StartMode = $s.StartMode
            Delayed = $s.Delayed; PathName = $s.PathName; ConfSvc = $s.ConfSvc; HashConfSvc = (Get-Hash $s.ConfSvc)
        } | ConvertTo-Json | Set-Content -Encoding UTF8 $FileBackup
        Copy-Item $s.ConfSvc (Join-Path $DirHasil 'backup_mosquitto_service.conf') -Force
        Ok "Backup disimpan: $FileBackup (+ salinan conf service)"
    }
    if ($s.Status -eq 'Running') { Stop-Service $NamaSvc; Ok "Service dihentikan" }
    Set-Service $NamaSvc -StartupType Manual
    Start-Sleep -Seconds 1
    $s2 = Get-InfoSvc
    if ($s2.Status -eq 'Stopped' -and $s2.StartMode -eq 'Manual') { Ok "Service: Stopped, Manual" }
    else { Salah "Service: $($s2.Status), $($s2.StartMode)" }
    if ((Get-Pendengar).Count -eq 0) { Ok "Port 1883 kosong, siap untuk broker uji" }
    else { Salah "Port 1883 masih dipakai: $((Get-Pendengar | ForEach-Object { "$($_.Alamat) $($_.Proses)" }) -join ', ')" }
    Tulis "Berikutnya: nyalakan Mobile Hotspot, lalu jalankan aksi 'jalankan' (PowerShell biasa)." 'Cyan'
}

# ------------------------------------------------------------------ jalankan broker uji
function Invoke-Jalankan {
    $siap = $true
    if (-not (Get-NetIPAddress -IPAddress $IpHotspot -ErrorAction SilentlyContinue)) {
        Salah "Mobile Hotspot belum aktif ($IpHotspot tidak ada). Nyalakan hotspot 'cameliaa' dulu."; $siap = $false
    }
    $pd = Get-Pendengar
    if ($pd.Count -gt 0) {
        Salah "Port 1883 sudah dipakai: $(($pd | ForEach-Object { "$($_.Alamat) $($_.Proses)" }) -join ', '). Jalankan 'siapkan' dulu (Administrator)."
        $siap = $false
    }
    if (-not (Test-Path $Conf)) { Salah "File tidak ada: $Conf"; $siap = $false }
    if (-not $siap) { exit 1 }
    New-Item -ItemType Directory -Force $DirHasil | Out-Null
    $exe = Get-ExeMosquitto
    Tulis "Broker uji berjalan (127.0.0.1 & $IpHotspot). Log: hasil\broker_mosquitto.log" 'Cyan'
    Tulis "Biarkan jendela ini terbuka. Ctrl+C = broker MATI (dipakai juga untuk uji gangguan broker)." 'Cyan'
    & $exe -c $Conf
    Tulis "Broker uji berhenti ($(Get-Date -Format 'HH:mm:ss'))." 'Yellow'
}

# ------------------------------------------------------------------ pulihkan (ADMIN)
function Invoke-Pulihkan {
    if (-not (Test-Path $FileBackup)) {
        Salah "Backup tidak ditemukan ($FileBackup)."
        Tulis "Kondisi awal yang tercatat di audit 15-11-2026: Running, Automatic. Pulihkan manual (Administrator):"
        Tulis "  Set-Service mosquitto -StartupType Automatic; Start-Service mosquitto"
        exit 1
    }
    $b = Get-Content $FileBackup -Raw | ConvertFrom-Json
    $jenis = switch ($b.StartMode) { 'Auto' { 'Automatic' } 'Manual' { 'Manual' } 'Disabled' { 'Disabled' } default { 'Automatic' } }
    Tulis "Backup ($($b.Waktu)): status $($b.Status), start $($b.StartMode)$(if ($b.Delayed) {' (delayed)'})"
    Tulis "Rencana: start = $jenis$(if ($b.Delayed) {' (delayed-auto)'}), $(if ($b.Status -eq 'Running') {'Start-Service'} else {'service dibiarkan berhenti'})."
    $lain = Get-Pendengar | Where-Object { $_.Proses -eq 'mosquitto' }
    if ($lain.Count -gt 0) {
        $svcPid = (Get-CimInstance Win32_Service -Filter "Name='$NamaSvc'").ProcessId
        if ($lain | Where-Object { $_.PID -ne $svcPid }) {
            Salah "Broker uji masih berjalan. Tekan Ctrl+C di jendela broker uji dulu."; exit 1
        }
    }
    if ($Coba) { Tulis "-Coba: tidak ada yang diubah." 'Cyan'; return }
    if (-not (Test-Admin)) { Salah "Perlu PowerShell 'Run as Administrator'."; exit 1 }

    Set-Service $NamaSvc -StartupType $jenis
    if ($b.Delayed) { sc.exe config $NamaSvc start= delayed-auto | Out-Null }
    if ($b.Status -eq 'Running') { Start-Service $NamaSvc; Start-Sleep -Seconds 2 }
    $s = Get-InfoSvc
    if ($s.Status -eq $b.Status -and $s.StartMode -eq $b.StartMode -and $s.Delayed -eq [bool]$b.Delayed) {
        Ok "Service kembali seperti semula: $($s.Status), $($s.StartMode)"
    } else { Salah "Service sekarang: $($s.Status), $($s.StartMode) (backup: $($b.Status), $($b.StartMode))" }
    if ((Get-Hash $s.ConfSvc) -eq $b.HashConfSvc) { Ok "Konfigurasi service tidak berubah (SHA256 sama dengan backup)" }
    else { Salah "Konfigurasi service BERBEDA dari backup. Salinan asli: hasil\backup_mosquitto_service.conf" }
    $arsip = Join-Path $DirHasil ("backup_service_mosquitto_dipulihkan_{0}.json" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    Move-Item $FileBackup $arsip
    Tulis "Backup diarsipkan: $arsip" 'Cyan'
}

switch ($Aksi) {
    'cek'      { Invoke-Cek }
    'siapkan'  { Invoke-Siapkan }
    'jalankan' { Invoke-Jalankan }
    'pulihkan' { Invoke-Pulihkan }
}
