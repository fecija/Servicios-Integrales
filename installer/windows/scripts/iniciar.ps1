$ErrorActionPreference = "SilentlyContinue"
$Base = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $Base "app\backend\.env"
$Puerto = 8765
foreach ($l in Get-Content $envFile) { if ($l -match '^PUERTO=(\d+)') { $Puerto = [int]$Matches[1] } }
$url = "http://localhost:$Puerto"
$check = "http://127.0.0.1:$Puerto/api/"

function Responde { try { (Invoke-WebRequest $check -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { $false } }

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
    for ($i = 0; $i -lt 90; $i++) { Start-Sleep -Seconds 1; if (Responde) { $ok = $true; break } }
    if (-not $ok) {
        $detalle = ""
        if (Test-Path $err) { $detalle = ((Get-Content $err -Tail 6) -join "`n") }
        Aviso "No se ha podido arrancar la aplicación. Revise que el servicio MongoDB esté en marcha y consulte $err`n`n$detalle"
        exit 1
    }
}
Start-Process "http://127.0.0.1:$Puerto"
