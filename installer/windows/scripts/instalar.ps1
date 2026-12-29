param(
    [Parameter(Mandatory = $true)][string]$Origen,
    [string]$Destino = "C:\GestionIntegral",
    [int]$Puerto = 8765,
    [switch]$Actualizar
)
$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "Gestión Integral - Instalación"

function Paso($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Fallo($t) { Write-Host ""; Write-Host "ERROR: $t" -ForegroundColor Red; Read-Host "Pulse Intro para cerrar"; exit 1 }

$Origen = (Resolve-Path $Origen).Path
$Req = Join-Path $Origen "requisitos"
$version = (Get-Content (Join-Path $Origen "VERSION") -Raw).Trim()
Write-Host "Gestión Integral $version" -ForegroundColor Green
Write-Host "Carpeta de instalación: $Destino"

function Buscar-Python {
    $cands = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        try { $p = (& py -3.11 -c "import sys;print(sys.executable)") 2>$null; if ($p) { $cands += $p.Trim() } } catch {}
    }
    $cands += "$env:ProgramFiles\Python311\python.exe", "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
    foreach ($c in $cands) { if ($c -and (Test-Path $c)) { return $c } }
    return $null
}

# 1. Python 3.11
Paso "Comprobando Python 3.11"
$python = Buscar-Python
if (-not $python) {
    $inst = Get-ChildItem $Req -Filter "python-3.11*.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($inst) {
        Write-Host "Instalando Python desde $($inst.Name) (sin Internet)..."
        Start-Process $inst.FullName -ArgumentList "/quiet InstallAllUsers=1 PrependPath=1 Include_test=0" -Wait
    } elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Descargando e instalando Python 3.11 (necesita Internet solo esta vez)..."
        winget install -e --id Python.Python.3.11 --scope machine --silent --accept-package-agreements --accept-source-agreements
    } else { Fallo "No se encuentra Python 3.11. Copie el instalador python-3.11.x-amd64.exe en la carpeta 'requisitos' y vuelva a ejecutar." }
    $python = Buscar-Python
    if (-not $python) { Fallo "Python no se ha instalado correctamente." }
}
Write-Host "Python: $python"

# 2. MongoDB
Paso "Comprobando la base de datos (MongoDB)"
$svc = Get-Service -Name MongoDB -ErrorAction SilentlyContinue
if (-not $svc) {
    $msi = Get-ChildItem $Req -Filter "mongodb*.msi" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($msi) {
        Write-Host "Instalando MongoDB desde $($msi.Name) (sin Internet)..."
        Start-Process msiexec.exe -ArgumentList "/i `"$($msi.FullName)`" /qn ADDLOCAL=`"ServerService`" SHOULD_INSTALL_COMPASS=`"0`"" -Wait
    } elseif (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Descargando e instalando MongoDB Community (necesita Internet solo esta vez)..."
        winget install -e --id MongoDB.Server --silent --accept-package-agreements --accept-source-agreements
    } else { Fallo "No se encuentra MongoDB. Copie el instalador mongodb-windows-x86_64-*.msi en la carpeta 'requisitos' y vuelva a ejecutar." }
    Start-Sleep -Seconds 5
    $svc = Get-Service -Name MongoDB -ErrorAction SilentlyContinue
    if (-not $svc) { Fallo "El servicio MongoDB no se ha instalado." }
}
Set-Service -Name MongoDB -StartupType Automatic
if ($svc.Status -ne "Running") { Start-Service MongoDB }
Write-Host "MongoDB en marcha."

# 3. Parar la aplicación y copia previa si ya estaba instalada
$yaInstalada = Test-Path (Join-Path $Destino "app\backend\server.py")
if ($yaInstalada) {
    Paso "Deteniendo la aplicación"
    & (Join-Path $Destino "scripts\detener.ps1") -Silencioso
    Paso "Copia de seguridad previa a la actualización (obligatoria)"
    Push-Location (Join-Path $Destino "app\backend")
    & (Join-Path $Destino "venv\Scripts\python.exe") herramientas.py copia pre_actualizacion "Antes de instalar la version $version"
    $ok = $LASTEXITCODE
    Pop-Location
    if ($ok -ne 0) { Fallo "No se pudo hacer la copia previa. No se ha cambiado nada." }
} elseif ($Actualizar) { Write-Host "No había instalación previa: se instala desde cero." }

# 4. Copiar el programa (los datos y la configuración se conservan)
Paso "Copiando el programa"
New-Item -ItemType Directory -Force -Path "$Destino\app", "$Destino\datos", "$Destino\registros", "$Destino\scripts" | Out-Null
$envFile = Join-Path $Destino "app\backend\.env"
$envBackup = $null
if (Test-Path $envFile) { $envBackup = Get-Content $envFile -Raw }
if (Test-Path "$Destino\app\backend") { Remove-Item "$Destino\app\backend" -Recurse -Force }
if (Test-Path "$Destino\app\frontend") { Remove-Item "$Destino\app\frontend" -Recurse -Force }
Copy-Item (Join-Path $Origen "app\backend") "$Destino\app\backend" -Recurse
Copy-Item (Join-Path $Origen "app\frontend") "$Destino\app\frontend" -Recurse
Copy-Item (Join-Path $Origen "scripts\*") "$Destino\scripts" -Recurse -Force
Copy-Item (Join-Path $Origen "LEEME.txt"), (Join-Path $Origen "VERSION"), (Join-Path $Origen "requirements-local.txt"), (Join-Path $Origen "requirements-ia.txt") $Destino -Force

if ($envBackup) {
    Set-Content -Path $envFile -Value $envBackup -NoNewline -Encoding ASCII
} else {
    $bytes = New-Object byte[] 48; [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $secret = [Convert]::ToBase64String($bytes) -replace '[+/=]', 'x'
    $lines = @(
        "MONGO_URL=mongodb://127.0.0.1:27017",
        "DB_NAME=gestion_integral",
        "DATA_DIR=$Destino\datos",
        "JWT_SECRET=$secret",
        "CORS_ORIGINS=http://localhost:$Puerto,http://127.0.0.1:$Puerto",
        "FRONTEND_BUILD=$Destino\app\frontend",
        "PUERTO=$Puerto"
    )
    Set-Content -Path $envFile -Value ($lines -join "`r`n") -Encoding ASCII
}

# 5. Entorno de Python y librerías
Paso "Preparando las librerías (puede tardar unos minutos)"
if (-not (Test-Path "$Destino\venv\Scripts\python.exe")) { & $python -m venv "$Destino\venv" }
$vpy = "$Destino\venv\Scripts\python.exe"
$wheels = Join-Path $Req "wheels"
if (Test-Path $wheels) {
    & $vpy -m pip install --no-index --find-links $wheels -r "$Destino\requirements-local.txt"
} else {
    & $vpy -m pip install --disable-pip-version-check -q -r "$Destino\requirements-local.txt"
}
if ($LASTEXITCODE -ne 0) { Fallo "No se pudieron instalar las librerías. Compruebe la conexión o use la carpeta requisitos\wheels." }
# Componente opcional de lectura de facturas con IA (no impide la instalación si falla)
if (Test-Path "$Destino\requirements-ia.txt") {
    & $vpy -m pip install --disable-pip-version-check -q -r "$Destino\requirements-ia.txt" 2>$null
    if ($LASTEXITCODE -ne 0) { Write-Host "  Aviso: no se instaló el componente de IA (requiere Internet). La lectura local de facturas funciona igualmente." -ForegroundColor Yellow }
}

# 6. Accesos directos
Paso "Creando accesos directos"
$sh = New-Object -ComObject WScript.Shell
function Acceso($ruta, $destino, $argumentos, $icono, $desc) {
    $l = $sh.CreateShortcut($ruta); $l.TargetPath = $destino; $l.Arguments = $argumentos; $l.WorkingDirectory = $Destino
    $l.IconLocation = $icono; $l.Description = $desc; $l.Save()
}
$icono = "$env:SystemRoot\System32\shell32.dll,165"
$escritorio = [Environment]::GetFolderPath("CommonDesktopDirectory")
Acceso "$escritorio\Gestión Integral.lnk" "$env:SystemRoot\System32\wscript.exe" "`"$Destino\scripts\iniciar.vbs`"" $icono "Abrir Gestión Integral"
$menu = Join-Path ([Environment]::GetFolderPath("CommonPrograms")) "Gestión Integral"
New-Item -ItemType Directory -Force -Path $menu | Out-Null
Acceso "$menu\Gestión Integral.lnk" "$env:SystemRoot\System32\wscript.exe" "`"$Destino\scripts\iniciar.vbs`"" $icono "Abrir Gestión Integral"
Acceso "$menu\Detener Gestión Integral.lnk" "powershell.exe" "-NoProfile -ExecutionPolicy Bypass -File `"$Destino\scripts\detener.ps1`"" "$env:SystemRoot\System32\shell32.dll,27" "Detener el servidor local"
Acceso "$menu\Recuperar una copia de seguridad.lnk" "powershell.exe" "-NoProfile -ExecutionPolicy Bypass -File `"$Destino\scripts\recuperar.ps1`"" "$env:SystemRoot\System32\shell32.dll,238" "Restaurar una copia de seguridad"
Acceso "$menu\Léame.lnk" "$Destino\LEEME.txt" "" "$env:SystemRoot\System32\shell32.dll,23" "Instrucciones"

# 7. Arrancar
Paso "Arrancando la aplicación"
Start-Process "$env:SystemRoot\System32\wscript.exe" -ArgumentList "`"$Destino\scripts\iniciar.vbs`""
Write-Host ""
Write-Host "Instalación terminada (versión $version)." -ForegroundColor Green
Write-Host "Use el acceso directo 'Gestión Integral' del escritorio. Dirección: http://localhost:$Puerto"
Read-Host "Pulse Intro para cerrar"
