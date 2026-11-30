"""Lectura del estado de las muestras en sqm_pipeline (pipeline de la profesora, ~/microbiota_depresion/sqm/sqm_pipeline).

Marcas que deja sqm_pipeline por muestra (RUN):
    reads/RUN.done            descarga completa y verificada (md5)
    out/RUN/A_OK              etapa A terminada (fastp + compuerta QC + metaSPAdes)
    out/RUN/LISTO             etapas B y postproceso terminadas (también estado/RUN.LISTO)
    out/RUN/PARA_REVISAR      la muestra se apartó; el archivo dice el motivo
"""
from datetime import datetime
from pathlib import Path

from fiu_utils import REPO, escribir_tsv, leer_tsv, ruta

EN_CURSO = ("enviado", "descargado", "ensamblado")
TERMINADOS = ("listo", "revisar")


def sqm_dir():
    d = ruta("sqm_pipeline")
    if not (d / "iniciar.sh").exists():
        raise SystemExit(f"ERROR: {d} no parece ser sqm_pipeline (falta iniciar.sh). Revisa paths.ini")
    return d


def estado_sqm(sqm, run):
    """(estado, detalle) según las marcas de sqm_pipeline; None si no hay rastro de la muestra."""
    out = sqm / "out" / run
    if (out / "PARA_REVISAR").exists():
        motivo = (out / "PARA_REVISAR").read_text(errors="replace").strip().splitlines()
        return "revisar", (motivo[0] if motivo else "")[:200]
    if (out / "LISTO").exists() or (sqm / "estado" / f"{run}.LISTO").exists():
        return "listo", ""
    if (out / "A_OK").exists():
        return "ensamblado", ""
    if (sqm / "reads" / f"{run}.done").exists() or out.exists():
        return "descargado", ""
    return None, ""


def tabla_path(dataset):
    return REPO / "03_data" / "b_accessions" / dataset / f"{dataset}_runs.tsv"


def cargar_tabla(dataset):
    t = tabla_path(dataset)
    if not t.exists():
        raise SystemExit(f"ERROR: no existe {t}. Corre primero 01_metadata.py {dataset}")
    filas = leer_tsv(t)
    for c in ("estado", "fecha_estado", "parcela", "detalle"):  # tablas creadas con la versión anterior
        for f in filas:
            f.setdefault(c, "")
            if c == "estado" and not f[c]:
                f[c] = "pendiente"
    filas.sort(key=lambda f: int(f["orden"]))
    columnas = list(dict.fromkeys(["orden", "run_accession", "grupo", "estado", "fecha_estado",
                                   "parcela", "detalle"] + list(filas[0].keys())))
    columnas = [c for c in columnas if c not in ("estado_descarga", "fecha_descarga", "archivos")]
    return t, filas, columnas


def sincronizar(dataset, sqm, filas):
    """Actualiza el estado de las muestras ya enviadas. Devuelve cuántas cambiaron."""
    cambios = 0
    for f in filas:
        if f["estado"] == "pendiente":
            continue
        nuevo, detalle = estado_sqm(sqm, f["run_accession"])
        if nuevo is None:  # enviada pero sin rastro aún (iniciar.sh no corrido o en espera)
            continue
        if nuevo != f["estado"] or detalle != f["detalle"]:
            f["estado"], f["detalle"] = nuevo, detalle
            f["fecha_estado"] = f"{datetime.now():%F %T}"
            cambios += 1
    return cambios


def resumen(filas):
    orden = ["pendiente", "enviado", "descargado", "ensamblado", "listo", "revisar"]
    lineas = []
    for g in ("HC", "MDD"):
        c = {e: sum(f["grupo"] == g and f["estado"] == e for f in filas) for e in orden}
        lineas.append(f"  {g:4s} " + "  ".join(f"{e}={c[e]}" for e in orden))
    return "\n".join(lineas)


__all__ = ["EN_CURSO", "TERMINADOS", "sqm_dir", "estado_sqm", "cargar_tabla", "sincronizar",
           "resumen", "escribir_tsv", "tabla_path"]
