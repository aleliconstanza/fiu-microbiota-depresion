#!/usr/bin/env python3
"""
02 — Arma el siguiente lote para sqm_pipeline: los primeros N runs pendientes de HC y los primeros
N de MDD (orden de runs.txt). La lista para iniciar.sh incluye además las muestras de lotes
anteriores (de este y de otros proyectos) que siguen en curso, para que no se pierdan al reiniciar.

Uso (en Leftraru, desde la raíz del repo):
    python3 04_scripts/2_shotgun/02_lote_sqm.py PRJNA762199 --dry-run
    python3 04_scripts/2_shotgun/02_lote_sqm.py PRJNA762199              # N = n_por_grupo de descarga.tsv
    python3 04_scripts/2_shotgun/02_lote_sqm.py PRJNA762199 --reiniciar  # antes, devuelve a "pendiente"
                                                                           # lo enviado que aún no empezó

Escribe:
    <sqm_pipeline>/listas/<proyecto>_lote_NN.txt          lista para iniciar.sh
    <sqm_pipeline>/listas/.ultimo_<proyecto>              ruta de esa lista (la usa 07_ciclo_lote.sh)
    03_data/b_accessions/<proyecto>/lotes/lote_NN.txt     copia en el repo
    03_data/b_accessions/<proyecto>/<proyecto>_runs.tsv    runs nuevos → "enviado", lote NN
"""
import argparse
import sys
from itertools import zip_longest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from fiu_utils import REPO, config_descarga  # noqa: E402
from sqm_utils import EN_CURSO, cargar_tabla, proyectos, escribir_tsv, resumen, sincronizar, sqm_dir  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("proyecto")
    ap.add_argument("--n", type=int, help="runs por grupo (por defecto: n_por_grupo de descarga.tsv)")
    ap.add_argument("--reiniciar", action="store_true",
                    help="devuelve a pendiente los runs enviados que no tienen carpeta en out/")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    n = a.n or int(config_descarga(a.proyecto)["n_por_grupo"])
    sqm = sqm_dir()
    tabla, filas, columnas = cargar_tabla(a.proyecto)

    if a.reiniciar:
        vueltos = [f for f in filas if f["estado"] in ("enviado", "descargado")
                   and not (sqm / "out" / f["run_accession"]).exists()]
        for f in vueltos:
            f["estado"], f["lote"], f["detalle"], f["fecha_estado"] = "pendiente", "", "", ""
        print(f"Reiniciados a pendiente: {len(vueltos)} runs")
    else:
        sincronizar(sqm, filas)

    en_curso = [f for f in filas if f["estado"] in EN_CURSO]
    # muestras en curso de OTROS proyectos: también van en la lista, para no perderlas al reiniciar
    otros = {}
    for d in proyectos():
        if d == a.proyecto:
            continue
        t2, f2, c2 = cargar_tabla(d)
        sincronizar(sqm, f2)
        otros[d] = [f["run_accession"] for f in f2 if f["estado"] in EN_CURSO]
        if not a.dry_run:
            escribir_tsv(t2, f2, c2)
    otros_runs = [r for rs in otros.values() for r in rs]
    # intercalados HC, MDD, HC, MDD...: el pipeline procesa en el orden de la lista, así los grupos
    # quedan equilibrados aunque el procesamiento se corte a mitad de camino
    por_grupo = [[f for f in filas if f["grupo"] == g and f["estado"] == "pendiente"][:n] for g in ("HC", "MDD")]
    nuevos = [f for par in zip_longest(*por_grupo) for f in par if f is not None]

    previos = [int(f["lote"]) for f in filas if str(f.get("lote", "")).isdigit()]
    num = max(previos, default=0) + 1
    gb = sum(int(b) for f in nuevos for b in f.get("fastq_bytes", "").split(";") if b) / 1e9
    print(f"Estado actual:\n{resumen(filas)}\n")
    if not nuevos and not en_curso and not otros_runs:
        print("No quedan runs pendientes ni en curso. Proyecto terminado.")
        if a.reiniciar and not a.dry_run:
            escribir_tsv(tabla, filas, columnas)
        return
    print(f"Lote {num:02d}: {len(nuevos)} runs nuevos ({gb:.1f} GB crudos)")
    for f in nuevos:
        print(f"  {f['run_accession']}  {f['grupo']}")
    if en_curso:
        print(f"+ {len(en_curso)} en curso de lotes anteriores (se repiten en la lista): "
              + " ".join(f["run_accession"] for f in en_curso))
    for d, rs in otros.items():
        if rs:
            print(f"+ {len(rs)} en curso de {d} (se repiten en la lista): " + " ".join(rs))
    if a.dry_run:
        return

    lista = otros_runs + [f["run_accession"] for f in en_curso + nuevos]
    nombre = f"{a.proyecto}_lote_{num:02d}.txt"
    cab = f"# {a.proyecto} lote {num:02d} — {datetime.now():%F %T} — generado por 02_lote_sqm.py\n"
    destino_sqm = sqm / "listas" / nombre
    for destino in (destino_sqm, REPO / "03_data" / "b_accessions" / a.proyecto / "lotes" / f"lote_{num:02d}.txt"):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(cab + "\n".join(lista) + "\n")
    (sqm / "listas" / f".ultimo_{a.proyecto}").write_text(f"listas/{nombre}\n")

    ahora = f"{datetime.now():%F %T}"
    for f in nuevos:
        f["estado"], f["lote"], f["fecha_estado"], f["detalle"] = "enviado", str(num), ahora, ""
    escribir_tsv(tabla, filas, columnas)
    print(f"\nLista: {destino_sqm}")


if __name__ == "__main__":
    main()
