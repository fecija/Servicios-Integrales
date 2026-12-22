# Ejecutar en un ordenador con Internet para preparar una instalación 100 % sin conexión.
# Descarga en la carpeta "requisitos" las librerías de Python para Windows 64 bits.
# Los instaladores de Python 3.11 (python-3.11.x-amd64.exe) y MongoDB Community (mongodb-windows-x86_64-*.msi)
# se descargan a mano desde python.org y mongodb.com y se copian en la misma carpeta "requisitos".
$Origen = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $Origen "requisitos\wheels"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
py -3.11 -m pip download -r (Join-Path $Origen "requirements-local.txt") -d $dest --platform win_amd64 --python-version 3.11 --only-binary=:all:
Write-Host "Librerías descargadas en $dest"
Read-Host "Intro para cerrar"
