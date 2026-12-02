"""Estado de las muestras en sqm_pipeline (pipeline de la profesora, ~/microbiota_depresion/sqm/sqm_pipeline).

Marcas por muestra (RUN):
    reads/RUN.done            descarga completa y verificada (md5)
    out/RUN/A_OK              etapa A terminada (fastp + compuerta QC + metaSPAdes)
    out/RUN/LISTO             etapas B y postproceso terminadas (también estado/RUN.LISTO)
    out/RUN/PARA_REVISAR      la muestra se apartó; el archivo dice el motivo
    exportados/RUN            marca propia del proyecto: copia verificada en Ubuntu (la escribe 05_exportar_sqm.sh)
"""
from datetime import datetime

from fiu_utils import REPO, escribir_tsv, leer_tsv, ruta

EN_CURSO = ("enviado", "descargado", "ensamblado")
TERMINADOS = ("listo", "revisar", "exportado")
ORDEN = ["pendiente", "enviado", "descargado", "ensamblado", "listo", "exportado", "revisar"]


def sqm_dir():
    d = ruta("sqm_pipeline")
    if not (d / "iniciar.sh").exists():
        raise SystemExit(f"ERROR: {d} no parece ser sqm_pipeline (falta iniciar.sh). Revisa paths.ini")
    return d


def estado_sqm(sqm, run):
    """(estado, detalle) según las marcas de sqm_pipeline; None si no hay rastro de la muestra."""
    out = sqm / "out" / run
    if (sqm / "exportados" / run).exists():
        return "exportado", ""
    if (out / "PARA_REVISAR").exists():
        motivo = (out / "PARA_REVISAR").read_text(errors="replace").strip().splitlines()
        return "revisar", (motivo[0] if motivo else "")[:200]
    if (out / "LISTO").exists():
        return "listo", ""
    if (out / "A_OK").exists():
        return "ensamblado", ""
    if (sqm / "reads" / f"{run}.done").exists() or out.exists():
        return "descargado", ""
    return None, ""


def proyectos():
    """Proyectos que ya tienen tabla de runs (03_data/b_accessions/<proyecto>/<proyecto>_runs.tsv)."""
    base = REPO / "03_data" / "b_accessions"
    return sorted(d.name for d in base.iterdir() if (d / f"{d.name}_runs.tsv").exists()) if base.exists() else []


def tabla_path(proyecto):
    return REPO / "03_data" / "b_accessions" / proyecto / f"{proyecto}_runs.tsv"


def cargar_tabla(proyecto):
    t = tabla_path(proyecto)
    if not t.exists():
        raise SystemExit(f"ERROR: no existe {t}. Corre primero 01_metadata.py {proyecto}")
    filas = leer_tsv(t)
    for f in filas:
        if "parcela" in f and not f.get("lote"):  # tablas de la versión anterior
            f["lote"] = f["parcela"]
        for c in ("estado", "fecha_estado", "lote", "detalle"):
            f.setdefault(c, "")
        f["estado"] = f["estado"] or "pendiente"
    filas.sort(key=lambda f: int(f["orden"]))
    quitar = {"parcela", "estado_descarga", "fecha_descarga", "archivos"}
    columnas = list(dict.fromkeys(["orden", "run_accession", "grupo", "estado", "fecha_estado",
                                   "lote", "detalle"] + list(filas[0].keys())))
    return t, filas, [c for c in columnas if c not in quitar]


def sincronizar(sqm, filas):
    """Actualiza el estado de las muestras ya enviadas. Devuelve cuántas cambiaron."""
    cambios = 0
    for f in filas:
        if f["estado"] == "pendiente":
            continue
        nuevo, detalle = estado_sqm(sqm, f["run_accession"])
        if nuevo is None:  # enviada pero sin rastro aún
            continue
        if nuevo != f["estado"] or detalle != f["detalle"]:
            f["estado"], f["detalle"] = nuevo, detalle
            f["fecha_estado"] = f"{datetime.now():%F %T}"
            cambios += 1
    return cambios


def resumen(filas):
    lineas = []
    for g in ("HC", "MDD"):
        c = {e: sum(f["grupo"] == g and f["estado"] == e for f in filas) for e in ORDEN}
        lineas.append(f"  {g:4s} " + "  ".join(f"{e}={c[e]}" for e in ORDEN))
    return "\n".join(lineas)


__all__ = ["proyectos", "EN_CURSO", "TERMINADOS", "sqm_dir", "estado_sqm", "cargar_tabla", "sincronizar",
           "resumen", "escribir_tsv", "tabla_path"]
