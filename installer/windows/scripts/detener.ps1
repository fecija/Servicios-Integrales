param([switch]$Silencioso)
$ErrorActionPreference = "SilentlyContinue"
$Base = Split-Path -Parent $PSScriptRoot
$py = (Join-Path $Base "venv\Scripts\python.exe")
$procs = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "*uvicorn*server:app*" -and $_.CommandLine -like "*$Base*" -or ($_.ExecutablePath -eq $py -and $_.CommandLine -like "*uvicorn*") }
foreach ($p in $procs) { Stop-Process -Id $p.ProcessId -Force }
if (-not $Silencioso) {
    if ($procs) { Write-Host "Gestión Integral detenida." } else { Write-Host "Gestión Integral no estaba en marcha." }
    Start-Sleep -Seconds 2
}
