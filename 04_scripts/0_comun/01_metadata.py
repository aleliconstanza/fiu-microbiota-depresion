#!/usr/bin/env python3
"""
01 — Paso 0 de cualquier proyecto: a partir de su ID (PRJNA…, PRJEB…) arma la lista de runs,
descarga la metadata de ENA y crea la tabla de trabajo con el grupo (HC/MDD) y el estado.

Uso (desde cualquier carpeta):
    python3 04_scripts/0_comun/01_metadata.py PRJNA762199

Entradas
    <proyecto>                                    ID del proyecto en ENA/SRA (lo único que cambia)
    03_data/b_accessions/<proyecto>/runs.txt     se crea solo la primera vez (corridas pareadas WGS de
                                                 metagenoma del proyecto); se puede editar a mano
    02_config/descarga.tsv                       patrones HC/MDD: fila del proyecto si existe, si no "default"
    03_data/a_metadata/b_curated/<proyecto>_grupos.tsv   OPCIONAL: tabla id<TAB>grupo (HC/MDD) para
                                                 proyectos sin grupo en ENA; id = run, muestra o alias
Salidas
    03_data/a_metadata/a_raw/<proyecto>/ena_run/<RUN>.tsv        tal como lo entrega ENA (no se edita)
    03_data/a_metadata/a_raw/<proyecto>/ena_sample/<SAMPLE>.xml  BioSample tal como lo entrega ENA
    03_data/b_accessions/<proyecto>/<proyecto>_runs.tsv           tabla de trabajo (grupo + estado)

Es incremental: solo consulta ENA por los runs nuevos y conserva el estado
de los que ya estaban en la tabla.
"""
import csv
import io
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from fiu_utils import REPO, config_descarga, escribir_tsv, leer_runs_txt, leer_tsv  # noqa: E402

ENA_RUN = ("https://www.ebi.ac.uk/ena/portal/api/filereport?accession={acc}&result=read_run"
           "&format=tsv&fields=" + ",".join([
               "run_accession", "sample_accession", "secondary_sample_accession",
               "experiment_accession", "study_accession", "sample_alias", "sample_title",
               "library_name", "library_layout", "library_strategy", "instrument_model",
               "read_count", "base_count", "fastq_ftp", "fastq_md5", "fastq_bytes", "first_public"]))
ENA_SAMPLE = "https://www.ebi.ac.uk/ena/browser/api/xml/{acc}"
ESTADO = ["estado", "fecha_estado", "lote", "detalle", "exportado", "fecha_exportacion", "detalle_exportacion"]


def bajar(url, intentos=4):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read().decode()
        except Exception as e:  # red inestable: reintentar con espera creciente
            if i == intentos - 1:
                raise
            print(f"  reintento {i + 1} ({e})")
            time.sleep(5 * (i + 1))


def leer_muestra(xml_txt):
    """description + atributos de la BioSample como diccionario plano."""
    s = ET.fromstring(xml_txt).find("SAMPLE")
    d = {"sample_description": (s.findtext("DESCRIPTION") or "").strip()}
    for a in s.iter("SAMPLE_ATTRIBUTE"):
        tag = re.sub(r"\W+", "_", (a.findtext("TAG") or "").strip()).strip("_").lower()
        if tag and not tag.startswith(("ena_", "insdc")):
            d[f"attr_{tag}"] = (a.findtext("VALUE") or "").strip()
    return d


ENA_PROYECTO = ("https://www.ebi.ac.uk/ena/portal/api/filereport?accession={acc}&result=read_run&format=tsv"
                "&fields=run_accession,library_layout,library_strategy,library_source")


def crear_runs_txt(proyecto, destino):
    """runs.txt con las corridas pareadas WGS de metagenoma del proyecto (orden por accession)."""
    filas = list(csv.DictReader(io.StringIO(bajar(ENA_PROYECTO.format(acc=proyecto))), delimiter="\t"))
    if not filas:
        raise SystemExit(f"ERROR: ENA no devolvió corridas para {proyecto}. ¿Está bien escrito el ID?")
    ok = [f["run_accession"] for f in filas if f["library_layout"] == "PAIRED"
          and f["library_strategy"] in ("WGS", "WGA") and f["library_source"] in ("METAGENOMIC", "GENOMIC")]
    print(f"{proyecto}: {len(filas)} corridas en ENA → {len(ok)} pareadas WGS de metagenoma (las demás se omiten)")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(f"# Runs de {proyecto} (generado {datetime.now():%F} desde ENA). Un run por línea; "
                       "se pueden quitar o agregar.\n" + "\n".join(sorted(ok)) + "\n")


def grupos_manual(proyecto):
    """Tabla opcional id→grupo para proyectos sin grupo en ENA."""
    p = REPO / "03_data" / "a_metadata" / "b_curated" / f"{proyecto}_grupos.tsv"
    if not p.exists():
        return None, p
    m = {}
    for linea in p.read_text().splitlines():
        partes = linea.split("\t")
        if len(partes) >= 2 and not linea.startswith("#") and partes[0].strip().lower() != "id":
            m[partes[0].strip()] = partes[1].strip().upper()
    return m, p


def detectar_grupo(filas, cfg):
    """Devuelve la columna cuyo contenido calza con los patrones de control y caso."""
    pc = re.compile(cfg["patron_control"], re.I)
    pm = re.compile(cfg["patron_caso"], re.I)
    if cfg["columna_grupo"] != "auto":
        return cfg["columna_grupo"]
    mejor, mejor_n = None, 0
    for col in filas[0]:
        if col in ESTADO or col in ("grupo", "orden"):
            continue
        vals = [f.get(col, "").strip() for f in filas]
        n_c = sum(bool(pc.fullmatch(v)) for v in vals)
        n_m = sum(bool(pm.fullmatch(v)) for v in vals)
        if n_c and n_m and n_c + n_m > mejor_n:
            mejor, mejor_n = col, n_c + n_m
    if mejor is None:
        print("\nERROR: ninguna columna calza con los patrones de 02_config/descarga.tsv.")
        print("Columnas con pocos valores distintos (candidatas):")
        for col in filas[0]:
            u = {f.get(col, "") for f in filas}
            if 1 < len(u) <= 6:
                print(f"  {col}: {sorted(u)}")
        sys.exit(1)
    return mejor


def main(proyecto):
    cfg = config_descarga(proyecto)
    acc_dir = REPO / "03_data" / "b_accessions" / proyecto
    raw = REPO / "03_data" / "a_metadata" / "a_raw" / proyecto
    (raw / "ena_run").mkdir(parents=True, exist_ok=True)
    (raw / "ena_sample").mkdir(parents=True, exist_ok=True)
    tabla = acc_dir / f"{proyecto}_runs.tsv"
    log = raw / "consultas.log"

    if not (acc_dir / "runs.txt").exists():
        crear_runs_txt(proyecto, acc_dir / "runs.txt")
    runs = leer_runs_txt(acc_dir / "runs.txt")
    previas = {f["run_accession"]: f for f in leer_tsv(tabla)} if tabla.exists() else {}
    print(f"{proyecto}: {len(runs)} runs en runs.txt ({len(previas)} ya en la tabla)")

    filas = []
    for i, acc in enumerate(runs, 1):
        f_run = raw / "ena_run" / f"{acc}.tsv"
        if not f_run.exists():  # solo lo nuevo se consulta
            txt = bajar(ENA_RUN.format(acc=acc))
            if len(txt.strip().splitlines()) < 2:
                print(f"  AVISO: ENA no devolvió datos para {acc}; se omite")
                continue
            f_run.write_text(txt)
            with open(log, "a") as lg:
                lg.write(f"{datetime.now():%F %T}\t{acc}\t{ENA_RUN.format(acc=acc)}\n")
        run = next(csv.DictReader(io.StringIO(f_run.read_text()), delimiter="\t"))

        samn = run["sample_accession"]
        f_smp = raw / "ena_sample" / f"{samn}.xml"
        if not f_smp.exists():
            f_smp.write_text(bajar(ENA_SAMPLE.format(acc=samn)))
            with open(log, "a") as lg:
                lg.write(f"{datetime.now():%F %T}\t{samn}\t{ENA_SAMPLE.format(acc=samn)}\n")
        fila = {"orden": i, **run, **leer_muestra(f_smp.read_text())}

        prev = previas.get(acc, {})  # conservar el estado de descarga
        if "parcela" in prev and not prev.get("lote"):  # tablas de la versión anterior
            prev["lote"] = prev["parcela"]
        for c in ESTADO:
            fila[c] = prev.get(c, "")
        fila["estado"] = fila["estado"] or "pendiente"
        fila["exportado"] = fila["exportado"] or "FALSE"
        filas.append(fila)
        if i % 10 == 0:
            print(f"  {i}/{len(runs)}")

    manual, ruta_manual = grupos_manual(proyecto)
    if manual is not None:
        col = f"tabla manual {ruta_manual.name}"
        for f in filas:
            ids = [f.get(k, "") for k in ("run_accession", "sample_accession", "sample_alias", "sample_title")]
            g = next((manual[i] for i in ids if i in manual), "NA")
            f["grupo"] = g if g in ("HC", "MDD") else "NA"
    else:
        try:
            col = detectar_grupo(filas, cfg)
        except SystemExit:
            print(f"\nOpciones: (1) poner columna_grupo y patrones en una fila '{proyecto}' de 02_config/descarga.tsv, o")
            print(f"          (2) crear {ruta_manual.relative_to(REPO)} con columnas id<TAB>grupo (HC/MDD).")
            base = ["orden", "run_accession"] + ESTADO
            escribir_tsv(tabla, filas, base + sorted({c for f in filas for c in f} - set(base)))
            raise
        pc = re.compile(cfg["patron_control"], re.I)
        pm = re.compile(cfg["patron_caso"], re.I)
        for f in filas:
            v = f.get(col, "").strip()
            f["grupo"] = "HC" if pc.fullmatch(v) else "MDD" if pm.fullmatch(v) else "NA"

    base = ["orden", "run_accession", "grupo"] + ESTADO
    resto = sorted({c for f in filas for c in f} - set(base))
    escribir_tsv(tabla, filas, base + resto)

    n = {g: sum(f["grupo"] == g for f in filas) for g in ("HC", "MDD", "NA")}
    est = {}
    for f in filas:
        est[f["estado"]] = est.get(f["estado"], 0) + 1
    print(f"\nColumna de grupo: '{col}'  →  HC={n['HC']}  MDD={n['MDD']}  NA={n['NA']}")
    print(f"Estado: {est}")
    print(f"Tabla: {tabla.relative_to(REPO)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
