#!/usr/bin/env python3
"""
06 — [LEFTRARU] Libera cuota en sqm_pipeline:
  1. Borra out/<RUN> de las muestras cuya copia en Ubuntu ya fue verificada (marca exportados/<RUN>,
     escrita por 05_exportar_sqm.sh). Nunca borra una muestra sin esa marca.
  2. Muestras EXCLUIDAS por la compuerta de QC (QC_AUTO.txt dice REVISAR y el lanzador las cerró con
     estado/<RUN>.ERROR_A): borra sus lecturas crudas (reads/) y limpias (out/<RUN>/00_trimming/reads) y
     CONSERVA out/<RUN> con los reportes de QC, que documentan la exclusión. Otros errores no se tocan.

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


def excluidas_qc(sqm):
    """Runs cerrados por la compuerta de QC (no por tiempo, cuota ni memoria)."""
    for qc in sorted((sqm / "out").glob("*/00_trimming/qc/QC_AUTO.txt")):
        run = qc.parents[2].name
        if "REVISAR" in qc.read_text(errors="replace") and (sqm / "estado" / f"{run}.ERROR_A").exists():
            yield run


def limpiar_excluidas(sqm, si):
    total, n = 0.0, 0
    for run in excluidas_qc(sqm):
        objetivos = [p for p in (sqm / "reads").glob(f"{run}_[12].fastq.gz")]
        limpias = sqm / "out" / run / "00_trimming" / "reads"
        gb = sum(p.stat().st_size for p in objetivos) / 1e9 + (tam_gb(limpias) if limpias.is_dir() else 0)
        if gb == 0:
            continue
        n += 1; total += gb
        print(f"  excluida por QC {run}: lecturas {gb:.1f} GB" + ("" if si else "  (se borrarían)"))
        if si:
            for p in objetivos:
                p.unlink()
            shutil.rmtree(limpias, ignore_errors=True)
    if n:
        print(f"{'Liberados' if si else 'Se liberarían'}: {total:.1f} GB de {n} excluidas por QC (se conservan sus reportes)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--si", action="store_true", help="borrar de verdad")
    a = ap.parse_args()

    sqm = sqm_dir()
    limpiar_excluidas(sqm, a.si)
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
