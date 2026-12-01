#!/usr/bin/env python3
"""
02 — Arma el siguiente lote para sqm_pipeline: los primeros N runs pendientes de HC y los primeros
N de MDD (orden de runs.txt). La lista para iniciar.sh incluye además las muestras de lotes
anteriores que siguen en curso, para que no se pierdan al reiniciar el pipeline.

Uso (en Leftraru, desde la raíz del repo):
    python3 04_scripts/2_shotgun/02_lote_sqm.py chongqing_wgs --dry-run
    python3 04_scripts/2_shotgun/02_lote_sqm.py chongqing_wgs              # N = n_por_grupo de descarga.tsv
    python3 04_scripts/2_shotgun/02_lote_sqm.py chongqing_wgs --reiniciar  # antes, devuelve a "pendiente"
                                                                           # lo enviado que aún no empezó

Escribe:
    <sqm_pipeline>/listas/<dataset>_lote_NN.txt          lista para iniciar.sh
    <sqm_pipeline>/listas/.ultimo_<dataset>              ruta de esa lista (la usa 07_ciclo_lote.sh)
    03_data/b_accessions/<dataset>/lotes/lote_NN.txt     copia en el repo
    03_data/b_accessions/<dataset>/<dataset>_runs.tsv    runs nuevos → "enviado", lote NN
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from fiu_utils import REPO, config_descarga  # noqa: E402
from sqm_utils import EN_CURSO, cargar_tabla, escribir_tsv, resumen, sincronizar, sqm_dir  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset")
    ap.add_argument("--n", type=int, help="runs por grupo (por defecto: n_por_grupo de descarga.tsv)")
    ap.add_argument("--reiniciar", action="store_true",
                    help="devuelve a pendiente los runs enviados que no tienen carpeta en out/")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    n = a.n or int(config_descarga(a.dataset)["n_por_grupo"])
    sqm = sqm_dir()
    tabla, filas, columnas = cargar_tabla(a.dataset)

    if a.reiniciar:
        vueltos = [f for f in filas if f["estado"] in ("enviado", "descargado")
                   and not (sqm / "out" / f["run_accession"]).exists()]
        for f in vueltos:
            f["estado"], f["lote"], f["detalle"], f["fecha_estado"] = "pendiente", "", "", ""
        print(f"Reiniciados a pendiente: {len(vueltos)} runs")
    else:
        sincronizar(sqm, filas)

    en_curso = [f for f in filas if f["estado"] in EN_CURSO]
    nuevos = []
    for g in ("HC", "MDD"):
        nuevos += [f for f in filas if f["grupo"] == g and f["estado"] == "pendiente"][:n]

    previos = [int(f["lote"]) for f in filas if str(f.get("lote", "")).isdigit()]
    num = max(previos, default=0) + 1
    gb = sum(int(b) for f in nuevos for b in f.get("fastq_bytes", "").split(";") if b) / 1e9
    print(f"Estado actual:\n{resumen(filas)}\n")
    if not nuevos and not en_curso:
        print("No quedan runs pendientes ni en curso. Dataset terminado.")
        if a.reiniciar and not a.dry_run:
            escribir_tsv(tabla, filas, columnas)
        return
    print(f"Lote {num:02d}: {len(nuevos)} runs nuevos ({gb:.1f} GB crudos)")
    for f in nuevos:
        print(f"  {f['run_accession']}  {f['grupo']}")
    if en_curso:
        print(f"+ {len(en_curso)} en curso de lotes anteriores (se repiten en la lista): "
              + " ".join(f["run_accession"] for f in en_curso))
    if a.dry_run:
        return

    lista = [f["run_accession"] for f in en_curso + nuevos]
    nombre = f"{a.dataset}_lote_{num:02d}.txt"
    cab = f"# {a.dataset} lote {num:02d} — {datetime.now():%F %T} — generado por 02_lote_sqm.py\n"
    destino_sqm = sqm / "listas" / nombre
    for destino in (destino_sqm, REPO / "03_data" / "b_accessions" / a.dataset / "lotes" / f"lote_{num:02d}.txt"):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(cab + "\n".join(lista) + "\n")
    (sqm / "listas" / f".ultimo_{a.dataset}").write_text(f"listas/{nombre}\n")

    ahora = f"{datetime.now():%F %T}"
    for f in nuevos:
        f["estado"], f["lote"], f["fecha_estado"], f["detalle"] = "enviado", str(num), ahora, ""
    escribir_tsv(tabla, filas, columnas)
    print(f"\nLista: {destino_sqm}")


if __name__ == "__main__":
    main()
