#!/usr/bin/env bash
# Genera el paquete de instalación para Windows: installer/dist/GestionIntegral-Windows-<version>.zip
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VER="$(tr -d '[:space:]' < "$ROOT/installer/windows/VERSION")"
NAME="GestionIntegral-Windows-$VER"
OUT="$ROOT/installer/dist/$NAME"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "==> Compilando la interfaz (sin servicios externos)"
rsync -a --exclude node_modules --exclude build --exclude .env --exclude public/descargas "$ROOT/frontend/" "$TMP/front/"
ln -s "$ROOT/frontend/node_modules" "$TMP/front/node_modules"
cp "$ROOT/installer/build/index.local.html" "$TMP/front/public/index.html"
printf 'REACT_APP_BACKEND_URL=\nGENERATE_SOURCEMAP=false\n' > "$TMP/front/.env"
(cd "$TMP/front" && REACT_APP_BACKEND_URL="" GENERATE_SOURCEMAP=false NODE_ENV=production yarn build >/dev/null)

if grep -rqE "https?://[a-z0-9.-]*(emergent|googleapis|gstatic|posthog)" "$TMP/front/build" --include=*.html --include=*.js --include=*.css; then
  echo "AVISO: la compilación contiene referencias a servicios externos" >&2
fi

echo "==> Montando el paquete $NAME"
rm -rf "$OUT" "$OUT.zip"
mkdir -p "$OUT/app/backend" "$OUT/requisitos"
cp -r "$TMP/front/build" "$OUT/app/frontend"
(cd "$ROOT/backend" && cp *.py "$OUT/app/backend/")
cp -r "$ROOT/installer/windows/scripts" "$OUT/scripts"
cp "$ROOT/installer/windows/"{INSTALAR.bat,ACTUALIZAR.bat,LEEME.txt,VERSION,requirements-local.txt,requirements-ia.txt} "$OUT/"
printf 'Copie aqui, si quiere instalar sin Internet, los instaladores de Python 3.11 y MongoDB y la carpeta wheels.\r\n' > "$OUT/requisitos/LEEME.txt"

python3 - "$OUT" <<'PY'
import pathlib, sys
out = pathlib.Path(sys.argv[1])
for p in out.rglob("*"):
    if p.suffix.lower() in (".ps1", ".bat", ".vbs", ".txt") and p.is_file():
        text = p.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
        if p.suffix.lower() == ".ps1":
            p.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        elif p.suffix.lower() == ".txt":
            p.write_bytes(text.encode("cp1252", errors="replace"))
        else:
            p.write_bytes(text.encode("ascii", errors="replace"))
PY

(cd "$ROOT/installer/dist" && zip -qr "$NAME.zip" "$NAME")
echo "==> Paquete listo: $ROOT/installer/dist/$NAME.zip ($(du -h "$ROOT/installer/dist/$NAME.zip" | cut -f1))"
