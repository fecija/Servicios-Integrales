$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "Gestión Integral - Recuperar copia de seguridad"
$Base = Split-Path -Parent $PSScriptRoot
$py = Join-Path $Base "venv\Scripts\python.exe"
$backend = Join-Path $Base "app\backend"

Write-Host "RECUPERAR UNA COPIA DE SEGURIDAD" -ForegroundColor Cyan
Write-Host "Use esta herramienta si no puede entrar en la aplicación o si va a recuperar los datos en un ordenador nuevo."
Write-Host "Si puede entrar, es preferible restaurar desde 'Usuarios y copias' dentro de la aplicación."
Write-Host ""
Push-Location $backend
$lista = & $py herramientas.py listar
Pop-Location
if ($lista) {
    Write-Host "Copias encontradas en la carpeta configurada:"
    $i = 1; foreach ($c in $lista) { Write-Host ("  {0}. {1}" -f $i, $c); $i++ }
}
Write-Host ""
$sel = Read-Host "Escriba el número de la copia o la ruta completa de un archivo .zip (por ejemplo de un disco externo)"
if ($sel -match '^\d+$' -and $lista) { $zip = @($lista)[[int]$sel - 1] } else { $zip = $sel.Trim('"') }
if (-not $zip -or -not (Test-Path $zip)) { Write-Host "Archivo no encontrado." -ForegroundColor Red; Read-Host "Intro para cerrar"; exit 1 }

Push-Location $backend
& $py herramientas.py verificar "$zip"
if ($LASTEXITCODE -ne 0) { Pop-Location; Read-Host "Intro para cerrar"; exit 1 }
Write-Host ""
Write-Host "ATENCIÓN: los datos actuales se sustituirán por los de la copia." -ForegroundColor Yellow
Write-Host "Antes se hará una copia de seguridad de la situación actual."
Write-Host "Las facturas emitidas después de la fecha de la copia desaparecerían: revise el registro VERI*FACTU tras restaurar."
$conf = Read-Host "Escriba RESTAURAR para continuar"
if ($conf -ne "RESTAURAR") { Pop-Location; Write-Host "Cancelado."; Read-Host "Intro para cerrar"; exit 0 }
& (Join-Path $PSScriptRoot "detener.ps1") -Silencioso
& $py herramientas.py restaurar "$zip"
$code = $LASTEXITCODE
Pop-Location
if ($code -eq 0) { Write-Host "Listo. Abra de nuevo la aplicación desde el escritorio." -ForegroundColor Green }
Read-Host "Intro para cerrar"
