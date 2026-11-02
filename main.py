#!/usr/bin/env python3
"""Punto de entrada del proyecto FIU microbiota-depresión.

Por ahora solo verifica que el repositorio esté listo para trabajar:
estructura de carpetas, archivo de rutas, datasets y estado de Git.
Se irán agregando comandos a medida que se construyan los pasos.

Uso:
    python3 main.py check
"""
import argparse
import configparser
import csv
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
LINEAS = ["0_comun", "1_16S", "2_shotgun", "3_ml", "4_metabolitos", "9_integracion"]
CARPETAS = (
    ["00_admin/a_informes_VRIIC", "00_admin/b_reuniones",
     "01_docs/a_review", "01_docs/b_propuestas", "01_docs/c_protocolos",
     "02_config", "03_data/a_metadata/a_raw", "03_data/a_metadata/b_curated",
     "03_data/b_accessions", "03_data/c_raw_reads", "03_data/d_clean_reads",
     "03_data/e_reference_db", "04_scripts/00_utils",
     "07_reports/a_semestre_2026-2", "07_reports/b_tesis", "07_reports/c_manuscritos"]
    + [f"{c}/{l}" for c in ("04_scripts", "05_results", "06_figures") for l in LINEAS]
)
# Clave de paths.ini -> carpeta por defecto dentro del repo
RUTAS_DATOS = {"raw_reads": "03_data/c_raw_reads",
               "clean_reads": "03_data/d_clean_reads",
               "reference_db": "03_data/e_reference_db"}


def leer_rutas():
    """Devuelve las rutas de datos: las de paths.ini o, si están vacías, las del repo."""
    ini = RAIZ / "02_config/paths.ini"
    cfg = configparser.ConfigParser()
    if ini.exists():
        cfg.read(ini)
    rutas = {}
    for clave, defecto in RUTAS_DATOS.items():
        valor = cfg.get("data", clave, fallback="").strip()
        rutas[clave] = Path(valor).expanduser() if valor else RAIZ / defecto
    work = cfg.get("compute", "work_dir", fallback="").strip()
    rutas["work_dir"] = Path(work).expanduser() if work else None
    return rutas, ini.exists()


def check():
    ok = True
    print("== Estructura")
    faltan = [c for c in CARPETAS if not (RAIZ / c).is_dir()]
    print("   completa" if not faltan else "   FALTAN: " + ", ".join(faltan))
    ok &= not faltan

    print("== Configuración")
    rutas, hay_ini = leer_rutas()
    if not hay_ini:
        print("   falta 02_config/paths.ini -> cp 02_config/paths.example.ini 02_config/paths.ini")
        ok = False
    for clave, ruta in rutas.items():
        if ruta is None:
            print(f"   {clave:13s} (sin definir)")
            continue
        if ruta.is_dir():
            libre = shutil.disk_usage(ruta).free / 1e9
            print(f"   {clave:13s} {ruta}  [{libre:,.0f} GB libres]")
        else:
            print(f"   {clave:13s} {ruta}  NO EXISTE")
            ok = False

    print("== Datasets (02_config/datasets.tsv)")
    with open(RAIZ / "02_config/datasets.tsv") as fh:
        for d in csv.DictReader(fh, delimiter="\t"):
            print(f"   {d['id']:15s} {d['accession']:13s} {d['tecnica']:8s} {d['linea']}")

    print("== Git")
    try:
        rama = subprocess.run(["git", "-C", str(RAIZ), "branch", "--show-current"],
                              capture_output=True, text=True, check=True).stdout.strip()
        commit = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "--short", "HEAD"],
                                capture_output=True, text=True).stdout.strip() or "sin commits"
        cambios = subprocess.run(["git", "-C", str(RAIZ), "status", "--porcelain"],
                                 capture_output=True, text=True).stdout.strip()
        print(f"   rama {rama} | commit {commit} | "
              f"{'cambios sin commitear' if cambios else 'sin cambios pendientes'}")
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("   no es un repositorio Git")
        ok = False

    print("\nTodo listo." if ok else "\nHay puntos por resolver (ver arriba).")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="verifica estructura, rutas, datasets y Git")
    args = ap.parse_args()
    if args.cmd == "check":
        check()


if __name__ == "__main__":
    main()
