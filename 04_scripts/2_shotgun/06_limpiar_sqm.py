#!/usr/bin/env python3
"""
06 — [LEFTRARU] Borra de sqm_pipeline/out/ las muestras cuya copia en Ubuntu ya fue verificada
(marca exportados/<RUN>, escrita por 05_exportar_sqm.sh). Nunca borra una muestra sin esa marca.

Uso:
    python3 04_scripts/2_shotgun/06_limpiar_sqm.py            # muestra qué borraría
    python3 04_scripts/2_shotgun/06_limpiar_sqm.py --si       # borra
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from sqm_utils import sqm_dir  # noqa: E402


def tam_gb(p):
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink()) / 1e9


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--si", action="store_true", help="borrar de verdad")
    a = ap.parse_args()

    sqm = sqm_dir()
    exp = sqm / "exportados"
    marcados = sorted(p.name for p in exp.iterdir()) if exp.is_dir() else []
    borrar = [r for r in marcados if (sqm / "out" / r).is_dir() and (sqm / "out" / r / "LISTO").exists()]
    if not borrar:
        print("Nada que limpiar (no hay muestras exportadas que sigan en out/).")
        return
    total = 0.0
    for r in borrar:
        g = tam_gb(sqm / "out" / r)
        total += g
        print(f"  {r}: {g:.1f} GB" + ("" if a.si else "  (se borraría)"))
        if a.si:
            shutil.rmtree(sqm / "out" / r)
            for f in (sqm / "reads").glob(f"{r}_*.f*q.gz"):  # crudas que hubieran quedado
                f.unlink()
    print(f"{'Liberados' if a.si else 'Se liberarían'}: {total:.1f} GB en {len(borrar)} muestras")
    if not a.si:
        print("Para borrar: agrega --si")


if __name__ == "__main__":
    main()
