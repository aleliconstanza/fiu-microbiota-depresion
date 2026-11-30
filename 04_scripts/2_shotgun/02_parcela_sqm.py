#!/usr/bin/env python3
"""
02 — Arma la siguiente parcela para sqm_pipeline: los primeros N runs pendientes de HC y los
primeros N de MDD (orden de runs.txt). La lista que se entrega a iniciar.sh incluye además las
muestras de parcelas anteriores que siguen en curso, para que no se pierdan al reiniciar.

Uso:
    python3 04_scripts/2_shotgun/02_parcela_sqm.py chongqing_wgs --dry-run   # ver qué entraría
    python3 04_scripts/2_shotgun/02_parcela_sqm.py chongqing_wgs             # N de descarga.tsv
    python3 04_scripts/2_shotgun/02_parcela_sqm.py chongqing_wgs --n 3

Escribe:
    <sqm_pipeline>/listas/<dataset>_parcela_NN.txt              lista para iniciar.sh
    03_data/b_accessions/<dataset>/parcelas/parcela_NN.txt      copia en el repo
    03_data/b_accessions/<dataset>/<dataset>_runs.tsv           runs nuevos → estado "enviado", parcela NN
La descarga, el QC, el ensamblaje y los MAGs los hace sqm_pipeline. Este script no envía nada a Slurm.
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
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    n = a.n or int(config_descarga(a.dataset)["n_por_grupo"])
    sqm = sqm_dir()
    tabla, filas, columnas = cargar_tabla(a.dataset)
    sincronizar(a.dataset, sqm, filas)

    en_curso = [f for f in filas if f["estado"] in EN_CURSO]
    nuevos = []
    for g in ("HC", "MDD"):
        nuevos += [f for f in filas if f["grupo"] == g and f["estado"] == "pendiente"][:n]
    if not nuevos:
        print("No quedan runs pendientes.\n" + resumen(filas))
        return

    previas = [int(f["parcela"]) for f in filas if f["parcela"].isdigit()]
    num = max(previas, default=0) + 1
    gb = sum(int(b) for f in nuevos for b in f.get("fastq_bytes", "").split(";") if b) / 1e9
    print(f"Estado actual:\n{resumen(filas)}\n")
    print(f"Parcela {num:02d}: {len(nuevos)} runs nuevos ({gb:.1f} GB crudos)")
    for f in nuevos:
        print(f"  {f['run_accession']}  {f['grupo']}")
    if en_curso:
        print(f"+ {len(en_curso)} en curso de parcelas anteriores (se repiten en la lista): "
              + " ".join(f["run_accession"] for f in en_curso))
    if a.dry_run:
        return

    lista = [f["run_accession"] for f in en_curso + nuevos]
    nombre = f"{a.dataset}_parcela_{num:02d}.txt"
    cab = f"# {a.dataset} parcela {num:02d} — {datetime.now():%F %T} — generado por 02_parcela_sqm.py\n"
    for destino in (sqm / "listas" / nombre, REPO / "03_data" / "b_accessions" / a.dataset / "parcelas" / f"parcela_{num:02d}.txt"):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(cab + "\n".join(lista) + "\n")

    ahora = f"{datetime.now():%F %T}"
    for f in nuevos:
        f["estado"], f["parcela"], f["fecha_estado"], f["detalle"] = "enviado", str(num), ahora, ""
    escribir_tsv(tabla, filas, columnas)

    print(f"""
Lista: {sqm / 'listas' / nombre}

Siguiente, en Leftraru (en el nodo de login anotado: hostname):
  cd {sqm}
  tmux ls                                   # si existen "descarga" y "lanzador", detenerlos primero:
  touch PARAR PARAR_DESCARGA                #   esperar "detenido por archivo PARAR" en tail -1 lanzador.log descarga.log
  tmux kill-session -t descarga; tmux kill-session -t lanzador
  bash iniciar.sh listas/{nombre} --dry     # revisar
  bash iniciar.sh listas/{nombre}

Seguimiento: python3 04_scripts/2_shotgun/03_estado_sqm.py {a.dataset}""")


if __name__ == "__main__":
    main()
