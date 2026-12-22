$ErrorActionPreference = "SilentlyContinue"
$Base = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $Base "app\backend\.env"
$Puerto = 8765
foreach ($l in Get-Content $envFile) { if ($l -match '^PUERTO=(\d+)') { $Puerto = [int]$Matches[1] } }
$url = "http://localhost:$Puerto"

function Responde { try { (Invoke-WebRequest "$url/api/" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch { $false } }

function Aviso($t) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($t, "Gestión Integral", "OK", "Error") | Out-Null
}

if (-not (Responde)) {
    $svc = Get-Service -Name MongoDB
    if ($svc -and $svc.Status -ne "Running") { Start-Service MongoDB; Start-Sleep -Seconds 3 }
    $log = Join-Path $Base "registros\servidor.log"
    $err = Join-Path $Base "registros\servidor_errores.log"
    Start-Process -FilePath (Join-Path $Base "venv\Scripts\python.exe") `
        -ArgumentList "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "$Puerto" `
        -WorkingDirectory (Join-Path $Base "app\backend") -WindowStyle Hidden `
        -RedirectStandardOutput $log -RedirectStandardError $err
    $ok = $false
    for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Milliseconds 750; if (Responde) { $ok = $true; break } }
    if (-not $ok) {
        Aviso "No se ha podido arrancar la aplicación. Revise que el servicio MongoDB esté en marcha y consulte $err"
        exit 1
    }
}
Start-Process $url
