#!/usr/bin/env python3
"""
04 — Copia al repo los resultados livianos de las muestras terminadas en sqm_pipeline
(reportes de QC, estadísticas, tablas de calidad de MAGs, tablas de SqueezeMeta) y escribe RUN_INFO.txt.

Uso:
    python3 04_scripts/2_shotgun/04_recoger_sqm.py PRJNA762199           # solo muestras no recogidas antes
    python3 04_scripts/2_shotgun/04_recoger_sqm.py PRJNA762199 --todo    # vuelve a copiar todas

Salida: 05_results/2_shotgun/<proyecto>_sqm_resumen/   (una sola carpeta por proyecto; se va llenando)
    <RUN>/...                     archivos ≤ 5 MB (sin fasta/fastq/bam); el resto se lista en OMITIDOS.tsv
    qc_fastp_resumen.tsv          una fila por muestra desde el json de fastp
    muestras.tsv                  run, grupo, lote, estado
    recursos.conf                 copia de la configuración de sqm_pipeline usada
    RUN_INFO.txt                  un bloque por cada corrida de este script: fecha, commit, huella de sqm_pipeline
Las carpetas antiguas YYYY-MM-DD_<proyecto>_sqm se fusionan solas en la carpeta única.
Los MAGs (.fa) y las lecturas quedan en Leftraru: ver OMITIDOS.tsv para su ubicación.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from fiu_utils import REPO, escribir_tsv, leer_tsv  # noqa: E402
from sqm_utils import TERMINADOS, cargar_tabla, sincronizar, sqm_dir  # noqa: E402

MAX_MB = 5
EXCLUIR = {".fa", ".fna", ".fasta", ".fastq", ".fq", ".gz", ".bam", ".sam", ".bai", ".gfa",
           ".fastg", ".db", ".dmnd", ".pkl", ".bz2", ".zip", ".tar"}
# (subcarpeta dentro de out/RUN, recursivo?)
QUE_COPIAR = [(".", False), ("00_trimming/qc", True), ("01_assembly", False),
              ("squeezemeta/results", False), ("squeezemeta/results/tables", True), ("xx_metawrap", True)]


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def fastp_fila(run, js):
    d = json.loads(js.read_text())
    a, b = d["summary"]["before_filtering"], d["summary"]["after_filtering"]
    fr = d.get("filtering_result", {})
    return {"run_accession": run, "lecturas_antes": a["total_reads"], "lecturas_despues": b["total_reads"],
            "pct_retenido": round(100 * b["total_reads"] / a["total_reads"], 2),
            "q30_antes": round(100 * a["q30_rate"], 2), "q30_despues": round(100 * b["q30_rate"], 2),
            "largo_medio_r1": b.get("read1_mean_length", ""),
            "pct_baja_calidad": round(100 * fr.get("low_quality_reads", 0) / a["total_reads"], 2),
            "pct_cortas": round(100 * fr.get("too_short_reads", 0) / a["total_reads"], 2),
            "pct_baja_complejidad": round(100 * fr.get("low_complexity_reads", 0) / a["total_reads"], 2),
            "pct_duplicacion": round(100 * d.get("duplication", {}).get("rate", 0), 2),
            "json": js.name}


def acumular(path, filas_nuevas, columnas, clave=("run_accession",)):
    """Agrega filas a un TSV existente; una fila nueva reemplaza a la anterior con la misma clave."""
    viejas = leer_tsv(path) if path.exists() else []
    k = lambda f: tuple(f.get(c, "") for c in clave)
    nuevas = {k(f) for f in filas_nuevas}
    cols = list(dict.fromkeys(columnas + [c for f in viejas for c in f]))
    escribir_tsv(path, [f for f in viejas if k(f) not in nuevas] + list(filas_nuevas), cols)


def migrar_antiguas(base, dest, proyecto):
    """Fusiona las carpetas antiguas YYYY-MM-DD_<proyecto>_sqm en la carpeta única y las elimina."""
    for vieja in sorted(base.glob(f"????-??-??_{proyecto}_sqm")):
        dest.mkdir(parents=True, exist_ok=True)
        for item in vieja.iterdir():
            if item.is_dir():
                if not (dest / item.name).exists():
                    shutil.move(str(item), dest / item.name)
            elif item.suffix == ".tsv":
                acumular(dest / item.name, leer_tsv(item), list(leer_tsv(item)[0].keys()) if leer_tsv(item) else [],
                         clave=("run_accession", "archivo") if item.name == "OMITIDOS.tsv" else ("run_accession",))
            elif item.name == "RUN_INFO.txt":
                with open(dest / "RUN_INFO.txt", "a") as ri:
                    ri.write(f"=== corrida (de {vieja.name}) ===\n" + item.read_text() + "\n")
            elif item.name == "recursos.conf" and not (dest / item.name).exists():
                shutil.copy2(item, dest / item.name)
        shutil.rmtree(vieja)
        print(f"  fusionada {vieja.name} → {dest.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("proyecto")
    ap.add_argument("--todo", action="store_true")
    a = ap.parse_args()

    sqm = sqm_dir()
    _, filas, _ = cargar_tabla(a.proyecto)
    sincronizar(sqm, filas)
    terminadas = [f for f in filas if f["estado"] in TERMINADOS and (sqm / "out" / f["run_accession"]).is_dir()]

    base = REPO / "05_results" / "2_shotgun"
    dest = base / f"{a.proyecto}_sqm_resumen"
    migrar_antiguas(base, dest, a.proyecto)
    ya = {p.name for p in dest.iterdir() if p.is_dir()} if dest.exists() else set()
    sel = terminadas if a.todo else [f for f in terminadas if f["run_accession"] not in ya]
    if not sel:
        print("No hay muestras terminadas nuevas para recoger.")
        return

    dest.mkdir(parents=True, exist_ok=True)
    omitidos, qc = [], []
    for f in sel:
        run = f["run_accession"]
        out = sqm / "out" / run
        n = 0
        for sub, rec in QUE_COPIAR:
            src = out / sub
            if not src.is_dir():
                continue
            for p in (src.rglob("*") if rec else src.iterdir()):
                if not p.is_file():
                    continue
                rel = p.relative_to(out)
                mb = p.stat().st_size / 1e6
                if p.suffix.lower() in EXCLUIR or mb > MAX_MB:
                    omitidos.append({"run_accession": run, "archivo": str(rel), "MB": round(mb, 1),
                                     "ubicacion_leftraru": str(p)})
                    continue
                t = dest / run / rel
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, t)
                n += 1
                if p.suffix == ".json" and "00_trimming" in str(rel):
                    try:
                        qc.append(fastp_fila(run, p))
                    except (KeyError, ValueError):
                        pass
        print(f"  {run} ({f['grupo']}, {f['estado']}): {n} archivos")

    acumular(dest / "muestras.tsv", sel, ["run_accession", "grupo", "lote", "estado", "detalle"])
    if qc:
        acumular(dest / "qc_fastp_resumen.tsv", qc, list(qc[0].keys()))
    if omitidos:
        acumular(dest / "OMITIDOS.tsv", omitidos, ["run_accession", "archivo", "MB", "ubicacion_leftraru"], clave=("run_accession", "archivo"))
    if (sqm / "recursos.conf").exists():
        shutil.copy2(sqm / "recursos.conf", dest / "recursos.conf")

    commit = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or "sin git"
    sucio = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                           capture_output=True, text=True).stdout.strip()
    huellas = "\n".join(f"  {p.name}  {md5(p)}" for p in sorted(sqm.glob("*.sh")) + sorted(sqm.glob("*.py")))
    tars = sorted(sqm.parent.glob("sqm_leftraru*.tar.gz")) + sorted(Path.home().glob("sqm_leftraru*.tar.gz"))
    tar = tars[-1] if tars else Path("/no/existe")
    with open(dest / "RUN_INFO.txt", "a") as ri:
        ri.write(f"""=== corrida {datetime.now():%F %T} ===
fecha: {datetime.now():%F %T}
proyecto: {a.proyecto}
repo_commit: {commit}{' (con cambios sin commit)' if sucio else ''}
pipeline: sqm_pipeline (SqueezeMeta 1.8.0 parchado) en {sqm}
instalacion_squeezemeta: {sqm.parent / 'sqm180'}
paquete: {tar.name + '  md5 ' + md5(tar) if tar.exists() else 'no encontrado'}
configuracion: recursos.conf (copia en esta carpeta)
equipo: Leftraru (NLHPC)
muestras: {len(sel)} (ver muestras.tsv)
comando_recoleccion: python3 04_scripts/2_shotgun/04_recoger_sqm.py {a.proyecto}{' --todo' if a.todo else ''}
no_incluido: archivos > {MAX_MB} MB y secuencias (ver OMITIDOS.tsv)
huellas_md5_scripts_sqm_pipeline:
{huellas}

""")
    print(f"\nResultados: {dest.relative_to(REPO)}  ({len(omitidos)} archivos omitidos por tamaño/tipo)")


if __name__ == "__main__":
    main()
