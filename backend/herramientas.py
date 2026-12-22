"""Herramientas de mantenimiento local: python herramientas.py copia|listar|verificar|restaurar"""
import asyncio
import sys
from pathlib import Path

import routes_backup as rb
from core import client
from verifactu import log_evento

SISTEMA = {"id": "sistema", "username": "mantenimiento", "nombre": "Mantenimiento local", "rol": "admin"}


async def main(args: list[str]) -> int:
    cmd = args[0] if args else ""
    if cmd == "copia":
        tipo = args[1] if len(args) > 1 else "manual"
        if not await rb.db.usuarios.count_documents({}):
            print("Sin datos todavia: no se necesita copia.")
            return 0
        rec = await rb.create_backup(tipo, SISTEMA, " ".join(args[2:]))
        print(f"Copia creada: {Path(rec['carpeta'], rec['archivo'])}")
        return 0
    if cmd == "listar":
        folder = await rb.backup_dir()
        for p in sorted(folder.glob("copia_*.zip"), reverse=True):
            print(p)
        return 0
    if cmd in ("verificar", "restaurar") and len(args) > 1:
        path = Path(args[1])
        if not path.is_file():
            print(f"No existe el archivo {path}")
            return 1
        res = rb.verify_zip(path)
        if not res["ok"]:
            print("La copia NO supera la verificacion de integridad:", "; ".join(res["errores"]))
            return 1
        print(f"Copia integra. Colecciones: {len(res['colecciones'])}")
        if cmd == "restaurar":
            if await rb.db.usuarios.count_documents({}):
                previa = await rb.create_backup("pre_restauracion", SISTEMA, f"Antes de restaurar {path.name}")
                print(f"Copia previa de seguridad: {previa['archivo']}")
            await rb.restore_zip(path, res, SISTEMA)
            await log_evento("restauracion_copia", f"Restaurada desde archivo {path.name} (herramienta local)", SISTEMA)
            print("Restauracion completada.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    code = asyncio.run(main(sys.argv[1:]))
    client.close()
    sys.exit(code)
