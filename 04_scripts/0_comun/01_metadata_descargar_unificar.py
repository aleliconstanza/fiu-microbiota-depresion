#!/usr/bin/env python3
"""
01 · Descargar la metadata de los datasets y unificarla en tablas comparables

El código no toma decisiones: las lee de archivos. Así el mismo script sirve para distintas selecciones.

ENTRADAS
  02_config/datasets.tsv                               qué datasets existen (id, accession, tecnica, estudio…)
  02_config/decisiones/metadata_columnas_<nombre>.tsv  qué columnas finales se arman y desde qué columnas originales
  02_config/decisiones/metadata_valores_<nombre>.tsv   cómo se traducen los valores (Healthy → HC, mujer → F…)  [opcional]
  02_config/decisiones/filtros.tsv                     reglas de inclusión por dataset (ej. PRJEB76994 imc < 30)  [opcional]
  03_data/a_metadata/a_raw/<ACC>_<tecnica>_suplementario.tsv   datos del paper que no están en el repositorio  [opcional]

SALIDAS
  A. Descarga (nombres sin fecha; la fecha queda en el registro de cada carpeta)
     03_data/a_metadata/a_raw/<ACC>_<tecnica>_runs.tsv      una fila por run (ENA)
     03_data/a_metadata/a_raw/<ACC>_<tecnica>_samples.tsv   una fila por muestra (BioSample NCBI / ENA)
     03_data/a_metadata/a_raw/registro_descargas.tsv        acumulativo: fecha_hora, archivo, filas, md5, acción
     03_data/b_accessions/<ACC>_<tecnica>_urls.tsv          URLs R1/R2, MD5 y bytes de cada run (lo usa el 02)
     03_data/b_accessions/registro_descargas.tsv            acumulativo
  B. Unificación (03_data/a_metadata/b_curated/)
     metadata_union_completa.tsv        TODAS las columnas de TODOS los datasets (vacío donde no existe)
     catalogo_columnas.tsv              qué columnas tiene cada dataset, cuántas con dato y ejemplos
     metadata_seleccion_<nombre>.tsv    solo las columnas finales de la decisión <nombre>, ya traducidas
     resumen_<nombre>.tsv               una fila por dataset (n, grupos, covariables, técnica, filtro)
     disponibilidad_<nombre>.tsv        % de runs con dato en cada columna final, por dataset
     revision_<nombre>.md               qué quedó sin traducir, sin grupo, sin FASTQ, etc.
     registro_curacion.tsv              acumulativo

USO (desde la raíz del repo, WSL/Ubuntu; solo librería estándar de Python ≥ 3.8)
  python3 04_scripts/0_comun/01_metadata_descargar_unificar.py                        # descarga lo que falte + unifica con 'base'
  python3 04_scripts/0_comun/01_metadata_descargar_unificar.py --decision base piloto
  python3 04_scripts/0_comun/01_metadata_descargar_unificar.py --ids chongqing_wgs PRJNA1190316
  python3 04_scripts/0_comun/01_metadata_descargar_unificar.py --solo-unificar        # sin internet; usa a_raw/
  python3 04_scripts/0_comun/01_metadata_descargar_unificar.py --forzar               # vuelve a consultar y reemplaza si cambió
Opcional: export NCBI_API_KEY=...  (NCBI permite 10 consultas/s en vez de 3)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import operator
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "02_config"
DEC = CFG / "decisiones"
RAW = ROOT / "03_data" / "a_metadata" / "a_raw"
CUR = ROOT / "03_data" / "a_metadata" / "b_curated"
ACC = ROOT / "03_data" / "b_accessions"

ENA_API = "https://www.ebi.ac.uk/ena/portal/api/filereport"
ENA_XML = "https://www.ebi.ac.uk/ena/browser/api/xml/"
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
ENA_CAMPOS = ["run_accession", "sample_accession", "secondary_sample_accession", "experiment_accession",
              "study_accession", "sample_alias", "sample_title", "sample_description", "library_name",
              "instrument_model", "library_strategy", "library_source", "library_layout",
              "read_count", "base_count", "fastq_bytes", "fastq_md5", "fastq_ftp", "first_public"]
NCBI_KEY = os.environ.get("NCBI_API_KEY", "")
PAUSA_NCBI = 0.12 if NCBI_KEY else 0.4
LOTE = 50
VACIO = re.compile(r"^(|-|na|n/a|nan|none|null|missing|not applicable|not collected|not provided|unknown|ud)$", re.I)
CAMPOS_DATASET = ["id", "accession", "tecnica", "estudio", "pais", "ciudad", "poblacion", "linea"]
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge,
       "=": operator.eq, "==": operator.eq, "!=": operator.ne}


# ======================================================================== utilidades
def ahora() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def http(url: str, params: dict | None = None, pausa: float = 0, intentos: int = 5) -> str:
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    err = None
    for i in range(1, intentos + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FIU-USACH/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                txt = r.read().decode("utf-8", errors="replace")
            time.sleep(pausa)
            return txt
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                raise
            err = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
        espera = min(60, 2 ** i)
        print(f"     ! intento {i}/{intentos} falló ({err}); reintento en {espera}s", flush=True)
        time.sleep(espera)
    raise RuntimeError(f"No se pudo descargar {url}")


def leer_tsv(p: Path) -> list[dict]:
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh, delimiter="\t")]


def escribir_tsv(p: Path, filas: list[dict], cols: list[str] | None = None) -> None:
    if cols is None:
        cols = []
        for f in filas:
            cols += [k for k in f if k not in cols]
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for f in filas:
            w.writerow({k: " ".join(str("" if f.get(k) is None else f.get(k)).split()) for k in cols})


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def agregar_registro(p: Path, fila: dict, cols: list[str]) -> None:
    """Registro acumulativo: nunca se borra nada, solo se agregan filas."""
    nuevo = not p.exists()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def commit_git() -> str:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or "sin_git"
    except Exception:
        return "sin_git"


def vacio(v) -> bool:
    return v is None or VACIO.match(str(v).strip()) is not None


def num(v) -> float | None:
    if vacio(v):
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v))
    return float(m.group().replace(",", ".")) if m else None


# ======================================================================== datasets.tsv
def cargar_datasets(ids: list[str] | None) -> list[dict]:
    p = CFG / "datasets.tsv"
    if not p.exists():
        sys.exit("No encuentro 02_config/datasets.tsv")
    filas = [f for f in leer_tsv(p) if f.get("accession") and not f.get("id", "").startswith("#")]
    for f in filas:
        if not f.get("tecnica"):
            sys.exit(f"datasets.tsv: falta 'tecnica' para {f['accession']}")
        f["tecnica"] = f["tecnica"].replace(" ", "")
        f["base"] = f"{f['accession']}_{f['tecnica']}"          # prefijo de todos los archivos
    if ids:
        sel = [f for f in filas if f.get("id") in ids or f["accession"] in ids]
        faltan = set(ids) - {f.get("id") for f in sel} - {f["accession"] for f in sel}
        if faltan:
            sys.exit(f"No están en datasets.tsv: {', '.join(sorted(faltan))}")
        return sel
    return [f for f in filas if f.get("incluir", "si").lower() not in {"no", "0", "false"}]


# ======================================================================== A. descarga
def runs_ena(acc: str) -> list[dict]:
    try:
        txt = http(ENA_API, {"accession": acc, "result": "read_run", "fields": ",".join(ENA_CAMPOS), "format": "tsv"})
    except Exception as e:
        print(f"     ENA no tiene {acc} ({e})")
        return []
    filas = list(csv.DictReader(io.StringIO(txt), delimiter="\t")) if txt.strip() else []
    for f in filas:
        f["fuente_runs"] = "ENA"
    return filas


def runs_ncbi(acc: str) -> list[dict]:
    k = {"api_key": NCBI_KEY} if NCBI_KEY else {}
    r = json.loads(http(EUTILS + "esearch.fcgi", {"db": "sra", "term": acc, "usehistory": "y", "retmax": 0,
                                                  "retmode": "json", **k}, PAUSA_NCBI))["esearchresult"]
    if int(r.get("count", 0)) == 0:
        return []
    txt = http(EUTILS + "efetch.fcgi", {"db": "sra", "query_key": r["querykey"], "WebEnv": r["webenv"],
                                        "rettype": "runinfo", "retmode": "text", **k}, PAUSA_NCBI)
    out = []
    for x in csv.DictReader(io.StringIO(txt.strip())):
        if x.get("Run") and x["Run"] != "Run":
            out.append({"run_accession": x["Run"], "sample_accession": x.get("BioSample", ""),
                        "sample_alias": x.get("SampleName", ""), "library_name": x.get("LibraryName", ""),
                        "instrument_model": x.get("Model", ""), "library_strategy": x.get("LibraryStrategy", ""),
                        "library_layout": x.get("LibraryLayout", ""), "read_count": x.get("spots", ""),
                        "base_count": x.get("bases", ""), "fuente_runs": "NCBI (sin URLs de FASTQ)"})
    return out


def muestras_ncbi(accs: list[str]) -> dict:
    k = {"api_key": NCBI_KEY} if NCBI_KEY else {}
    out = {}
    for i in range(0, len(accs), LOTE):
        raiz = ET.fromstring(http(EUTILS + "efetch.fcgi", {"db": "biosample", "id": ",".join(accs[i:i + LOTE]), **k}, PAUSA_NCBI))
        for b in raiz.iter("BioSample"):
            d = {"sample_accession": b.get("accession", ""), "bs_title": b.findtext("Description/Title") or "",
                 "bs_description": " ".join(p.text or "" for p in b.iter("Paragraph"))}
            for a in b.iter("Attribute"):
                d[a.get("attribute_name") or a.get("harmonized_name") or "atributo"] = a.text or ""
            d["fuente_muestras"] = "NCBI BioSample"
            out[d["sample_accession"]] = d
        print(f"     atributos NCBI {min(i + LOTE, len(accs))}/{len(accs)}", flush=True)
    return out


def muestras_ena(accs: list[str]) -> dict:
    out = {}
    for i in range(0, len(accs), LOTE):
        raiz = ET.fromstring(http(ENA_XML + ",".join(accs[i:i + LOTE])))
        for s in raiz.iter("SAMPLE"):
            ids = [s.get("accession", "")] + [e.text or "" for e in s.iter("EXTERNAL_ID")]
            d = {"sample_accession": next((x for x in ids if x.startswith("SAM")), ids[0]),
                 "bs_title": s.findtext("TITLE") or "", "bs_description": s.findtext("DESCRIPTION") or ""}
            for a in s.iter("SAMPLE_ATTRIBUTE"):
                tag = a.findtext("TAG") or "atributo"
                if not tag.startswith("ENA-"):
                    d[tag] = a.findtext("VALUE") or ""
            d["fuente_muestras"] = "ENA"
            out[d["sample_accession"]] = d
        print(f"     atributos ENA {min(i + LOTE, len(accs))}/{len(accs)}", flush=True)
    return out


def guardar(destino: Path, filas: list[dict], cols, fuente: str, ds: dict, registro: Path) -> None:
    """Escribe en un temporal; solo reemplaza si el contenido cambió. Anota todo en el registro de la carpeta."""
    with tempfile.NamedTemporaryFile("w", delete=False, dir=destino.parent, suffix=".tmp") as t:
        tmp = Path(t.name)
    escribir_tsv(tmp, filas, cols)
    nuevo_md5 = md5(tmp)
    if destino.exists() and md5(destino) == nuevo_md5:
        tmp.unlink()
        accion = "sin_cambios"
    else:
        accion = "reemplazado" if destino.exists() else "nuevo"
        tmp.replace(destino)
    agregar_registro(registro, {"fecha_hora": ahora(), "accession": ds["accession"], "tecnica": ds["tecnica"],
                                "id": ds.get("id", ""), "archivo": destino.name, "filas": len(filas), "md5": nuevo_md5,
                                "accion": accion, "fuente": fuente, "commit": commit_git()},
                     ["fecha_hora", "accession", "tecnica", "id", "archivo", "filas", "md5", "accion", "fuente", "commit"])
    print(f"     {destino.name}: {accion}")


def descargar(ds: dict, forzar: bool) -> None:
    acc, base = ds["accession"], ds["base"]
    if (RAW / f"{base}_runs.tsv").exists() and not forzar:
        print(f"[{base}] ya está en a_raw/ (usa --forzar para volver a consultar)")
        return
    if acc.upper().startswith("CNP"):
        print(f"[{base}] está en CNGB (sin API). Descarga manual: https://db.cngb.org/search/project/{acc}/")
        return
    print(f"[{base}] consultando runs…", flush=True)
    runs = runs_ena(acc) or runs_ncbi(acc)
    if not runs:
        raise RuntimeError(f"sin runs para {acc}")
    sams = sorted({r["sample_accession"] for r in runs if r.get("sample_accession")})
    print(f"     {len(runs)} runs · {len(sams)} muestras", flush=True)
    attrs = {}
    ncbi, ena = [a for a in sams if not a.startswith("SAMEA")], [a for a in sams if a.startswith("SAMEA")]
    if ncbi:
        attrs.update(muestras_ncbi(ncbi))
    if ena:
        attrs.update(muestras_ena(ena))
    faltan = [a for a in sams if a not in attrs]
    if faltan:
        attrs.update(muestras_ena(faltan) if faltan[0].startswith("SAMN") else muestras_ncbi(faltan))
    samples = [attrs.get(a, {"sample_accession": a, "fuente_muestras": "NO ENCONTRADA"}) for a in sams]

    urls = []
    for r in runs:
        ftp = [u for u in r.get("fastq_ftp", "").split(";") if u]
        md, by = r.get("fastq_md5", "").split(";"), r.get("fastq_bytes", "").split(";")
        idx = [i for i, u in enumerate(ftp) if re.search(r"_[12]\.f(ast)?q\.gz$", u)] or list(range(len(ftp)))
        fila = {"accession": acc, "tecnica": ds["tecnica"], "run_accession": r["run_accession"],
                "sample_accession": r.get("sample_accession", ""), "layout": r.get("library_layout", "")}
        for n, i in enumerate(idx[:2], 1):
            fila[f"url_{n}"] = ftp[i] if ftp[i].startswith("http") else "https://" + ftp[i]
            fila[f"md5_{n}"] = md[i] if i < len(md) else ""
            fila[f"bytes_{n}"] = by[i] if i < len(by) else ""
        urls.append(fila)

    fuente_runs = runs[0]["fuente_runs"]
    guardar(RAW / f"{base}_runs.tsv", runs, None, fuente_runs, ds, RAW / "registro_descargas.tsv")
    guardar(RAW / f"{base}_samples.tsv", samples, None, "NCBI BioSample / ENA", ds, RAW / "registro_descargas.tsv")
    guardar(ACC / f"{base}_urls.tsv", urls,
            ["accession", "tecnica", "run_accession", "sample_accession", "layout",
             "url_1", "md5_1", "bytes_1", "url_2", "md5_2", "bytes_2"],
            "ENA fastq_ftp / fastq_md5", ds, ACC / "registro_descargas.tsv")
    sin = sum(1 for u in urls if not u.get("url_1"))
    if sin:
        print(f"     ⚠ {sin} runs sin FASTQ en ENA")


# ======================================================================== B. unión completa
def union_completa(datasets: list[dict]) -> tuple[list[dict], list[dict]]:
    filas, catalogo = [], []
    for ds in datasets:
        base = ds["base"]
        pr, ps = RAW / f"{base}_runs.tsv", RAW / f"{base}_samples.tsv"
        if not pr.exists():
            print(f"⚠ {base}: no hay metadata en a_raw/ (se omite)")
            continue
        runs = leer_tsv(pr)
        samples = {s["sample_accession"]: s for s in leer_tsv(ps)} if ps.exists() else {}
        supl, clave = {}, ""
        psup = RAW / f"{base}_suplementario.tsv"
        if psup.exists():
            sf = leer_tsv(psup)
            clave = next((k for k in ["run_accession", "sample_accession", "sample_alias", "sample_title"] if sf and k in sf[0]), "")
            supl = {r[clave]: r for r in sf if r.get(clave)}
            print(f"   {base}: suplementario unido por '{clave}' ({len(supl)} filas)")
        origen = {}
        filas_ds = []
        for r in runs:
            f = {c: ds.get(c, "") for c in CAMPOS_DATASET}
            for k, v in r.items():
                f[k] = v
                origen.setdefault(k, "run")
            for k, v in samples.get(r.get("sample_accession", ""), {}).items():
                kk = k if k not in f or k == "sample_accession" else f"bs_{k}"
                if kk == "sample_accession":
                    continue
                f[kk] = v
                origen.setdefault(kk, "muestra")
            s = supl.get(f.get(clave, "")) if clave else None
            for k, v in (s or {}).items():
                if k != clave:
                    f[f"supl_{k}"] = v
                    origen.setdefault(f"supl_{k}", "suplementario")
            filas_ds.append(f)
        filas += filas_ds
        for k, o in origen.items():
            vals = [f.get(k, "") for f in filas_ds]
            con = [v for v in vals if not vacio(v)]
            distintos = list(dict.fromkeys(con))
            catalogo.append({"id": ds.get("id", ""), "accession": ds["accession"], "tecnica": ds["tecnica"], "columna": k,
                             "origen": o, "con_dato": len(con), "total": len(vals), "valores_distintos": len(distintos),
                             "ejemplos": " | ".join(x[:40] for x in distintos[:6])})
    return filas, catalogo


# ======================================================================== C. selección (decisiones)
def leer_decision(nombre: str) -> tuple[list[dict], dict]:
    pc = DEC / f"metadata_columnas_{nombre}.tsv"
    if not pc.exists():
        sys.exit(f"No existe {pc.relative_to(ROOT)} (archivo de decisión de columnas)")
    reglas = leer_tsv(pc)
    for r in reglas:
        for c in ("columna_final", "prioridad", "columna_origen"):
            if not r.get(c):
                sys.exit(f"{pc.name}: falta '{c}' en una fila")
    orden = list(dict.fromkeys(r["columna_final"] for r in reglas))
    reglas.sort(key=lambda r: (orden.index(r["columna_final"]), int(r["prioridad"])))
    valores = {}
    pv = DEC / f"metadata_valores_{nombre}.tsv"
    if pv.exists():
        for v in leer_tsv(pv):
            valores.setdefault(v["columna_final"], []).append(v)
    return reglas, valores


def transformar(v: str, t: str) -> str:
    t = (t or "").strip()
    if not t or vacio(v):
        return "" if vacio(v) else v
    if t.startswith("regex:"):
        m = re.search(t[6:], v, re.I)
        return (m.group(1) if m.groups() else m.group(0)) if m else ""
    if t == "suma_gb":
        n = [float(x) for x in v.split(";") if x.strip().replace(".", "", 1).isdigit()]
        return str(round(sum(n) / 1e9, 3)) if n else ""
    if t == "minusculas":
        return v.lower()
    if t == "mayusculas":
        return v.upper()
    sys.exit(f"Transformación desconocida: '{t}' (usa regex:..., suma_gb, minusculas, mayusculas)")


def traducir(v: str, mapa: list[dict]) -> str | None:
    """None = no hay traducción para ese valor."""
    for m in mapa:
        orig, tipo = m.get("valor_original", ""), (m.get("coincidencia") or "exacta").lower()
        if (tipo == "exacta" and v.lower() == orig.lower()) or \
           (tipo == "prefijo" and v.lower().startswith(orig.lower())) or \
           (tipo == "regex" and re.search(orig, v, re.I)):
            return m.get("valor_final", "")
    return None


def aplicar_filtros(f: dict, filtros: list[dict]) -> tuple[str, str]:
    reglas = [x for x in filtros if x.get("accession") in (f.get("accession"), f.get("id"), "*")]
    if not reglas:
        return "si", ""
    for x in reglas:
        col, op, val = x.get("columna", ""), x.get("operador", ""), x.get("valor", "")
        if op not in OPS:
            sys.exit(f"filtros.tsv: operador '{op}' no válido ({' '.join(OPS)})")
        dato = f.get(col, "")
        if vacio(dato):
            if (x.get("si_falta_dato") or "excluir").lower() == "excluir":
                return "no", f"sin dato de {col}"
            continue
        a, b = (num(dato), num(val)) if num(val) is not None else (str(dato).upper(), val.upper())
        if a is None or not OPS[op](a, b):
            return "no", f"{col}={dato} no cumple {op}{val}"
    return "si", ""


def seleccionar(union: list[dict], nombre: str, filtros: list[dict]) -> tuple[list[dict], dict]:
    reglas, valores = leer_decision(nombre)
    finales = list(dict.fromkeys(r["columna_final"] for r in reglas))
    tipos = {r["columna_final"]: (r.get("tipo") or "texto").lower() for r in reglas}
    uso, sin_trad = {}, {}       # (dataset, columna_final) -> {columna_origen: n};  valores no traducidos
    salida = []
    for f in union:
        g = {c: f.get(c, "") for c in CAMPOS_DATASET}
        g["run_accession"], g["sample_accession"] = f.get("run_accession", ""), f.get("sample_accession", "")
        for cf in finales:
            valor, usado, pendientes = "", "", []
            for r in [x for x in reglas if x["columna_final"] == cf]:
                bruto = f.get(r["columna_origen"], "")
                v = transformar(str(bruto), r.get("transformacion", ""))
                if vacio(v):
                    continue
                if cf in valores:
                    t = traducir(v, valores[cf])
                    if t is None:
                        pendientes.append((r["columna_origen"], v))
                        continue
                    v = t
                if tipos[cf] == "numero":
                    n = num(v)
                    if n is None:
                        continue
                    v = int(n) if n.is_integer() else round(n, 3)
                valor, usado = v, r["columna_origen"]
                break
            g[cf] = valor
            if not valor:  # solo se informa lo no traducido cuando la fila quedó sin valor
                for co, v in pendientes:
                    d = sin_trad.setdefault((f["accession"], cf, co), {})
                    d[v] = d.get(v, 0) + 1
            k = (f["accession"], cf)
            uso.setdefault(k, {}).setdefault(usado or "(sin dato)", 0)
            uso[k][usado or "(sin dato)"] += 1
        g["cumple_filtro"], g["motivo_exclusion"] = aplicar_filtros(g, filtros)
        salida.append(g)
    return salida, {"finales": finales, "uso": uso, "sin_trad": sin_trad}


# ======================================================================== D. resumen y revisión
def mediana(xs):
    xs = [float(x) for x in xs if str(x).strip() and num(x) is not None]
    if not xs:
        return ""
    m = statistics.median(xs)
    return int(round(m)) if m >= 100 else round(m, 1)


def reportes(nombre: str, sel: list[dict], info: dict, union: list[dict], datasets: list[dict]) -> None:
    finales = info["finales"]
    resumen, disp, lineas = [], [], []
    for ds in datasets:
        filas = [f for f in sel if f["accession"] == ds["accession"]]
        if not filas:
            continue
        u = [f for f in union if f["accession"] == ds["accession"]]
        muestras = {}
        for f in filas:
            muestras.setdefault(f["sample_accession"], f)
        ms = list(muestras.values())
        r = {"id": ds.get("id", ""), "accession": ds["accession"], "tecnica": ds["tecnica"], "estudio": ds.get("estudio", ""),
             "pais": ds.get("pais", ""), "poblacion": ds.get("poblacion", ""), "runs": len(filas), "muestras": len(ms)}
        if "grupo" in finales:
            for g in sorted({m["grupo"] for m in ms if m["grupo"]}):
                r[f"n_{g}"] = sum(1 for m in ms if m["grupo"] == g)
            r["sin_grupo"] = sum(1 for m in ms if not m["grupo"])
        if "sexo" in finales:
            sx = [m["sexo"] for m in ms if m["sexo"]]
            r["pct_F"] = round(100 * sx.count("F") / len(sx), 1) if sx else ""
        for c in ("edad", "imc", "lecturas"):
            if c in finales:
                r[f"{c}_mediana"] = mediana([m[c] for m in ms])
        if "imc" in finales:
            r["n_imc_30_o_mas"] = sum(1 for m in ms if num(m["imc"]) is not None and num(m["imc"]) >= 30)
        for c in ("plataforma", "estrategia", "layout"):
            if c in finales:
                r[c] = ", ".join(sorted({str(m[c]) for m in ms if m[c]}))
        if "gb_fastq" in finales:
            r["gb_total"] = round(sum(num(f["gb_fastq"]) or 0 for f in filas), 1)
        r["runs_sin_fastq"] = sum(1 for x in u if not x.get("fastq_ftp"))
        r["cumplen_filtro"] = sum(1 for m in ms if m["cumple_filtro"] == "si")
        resumen.append(r)
        disp.append({"id": ds.get("id", ""), "accession": ds["accession"],
                     **{c: round(100 * sum(1 for f in filas if str(f[c]) != "") / len(filas)) for c in finales}})
        # revisión
        lineas.append(f"\n### {ds.get('id', '')} · {ds['accession']} ({ds['tecnica']})\n")
        lineas.append(f"- runs: {len(filas)} · muestras: {len(ms)} · cumplen filtro: {r['cumplen_filtro']}")
        for cf in finales:
            uso = info["uso"].get((ds["accession"], cf), {})
            txt = ", ".join(f"{k} ({v})" for k, v in sorted(uso.items(), key=lambda x: -x[1]))
            lineas.append(f"- `{cf}` ← {txt}")
        for (acc, cf, co), vals in info["sin_trad"].items():
            if acc == ds["accession"]:
                ej = ", ".join(f"'{k[:50]}' ×{v}" for k, v in list(vals.items())[:5])
                lineas.append(f"- ⚠ `{cf}`: valores de `{co}` sin traducción en metadata_valores_{nombre}.tsv: {ej}")
        if r.get("sin_grupo"):
            lineas.append(f"- ⚠ {r['sin_grupo']} muestras sin grupo")
        if r["runs_sin_fastq"]:
            lineas.append(f"- ⚠ {r['runs_sin_fastq']} runs sin FASTQ en ENA")
        multi = sum(1 for s in muestras if sum(1 for f in filas if f["sample_accession"] == s) > 1)
        if multi:
            lineas.append(f"- ⚠ {multi} muestras con más de un run")
        excl = {}
        for m in ms:
            if m["motivo_exclusion"]:
                excl[m["motivo_exclusion"].split("=")[0]] = excl.get(m["motivo_exclusion"].split("=")[0], 0) + 1
        for k, v in excl.items():
            lineas.append(f"- excluidas por filtro ({k}): {v}")

    escribir_tsv(CUR / f"resumen_{nombre}.tsv", resumen)
    escribir_tsv(CUR / f"disponibilidad_{nombre}.tsv", disp)
    with open(CUR / f"revision_{nombre}.md", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(f"# Revisión de metadata · decisión `{nombre}`\n\n- Generado: {ahora()}\n- Commit: `{commit_git()}`\n"
                 f"- Comando: `{' '.join(sys.argv)}`\n- Columnas finales: {', '.join(finales)}\n")
        fh.write("\n".join(lineas) + "\n")
    print(f"   ✔ resumen_{nombre}.tsv · disponibilidad_{nombre}.tsv · revision_{nombre}.md")
    for l in lineas:
        if "⚠" in l:
            print("     " + l.replace("`", ""))


# ======================================================================== main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", nargs="*", help="id o accession de datasets.tsv (por defecto: incluir=si)")
    ap.add_argument("--decision", nargs="*", default=["base"], help="nombre(s) de decisión de columnas (por defecto: base)")
    ap.add_argument("--filtros", default=str(DEC / "filtros.tsv"), help="archivo de filtros (por defecto decisiones/filtros.tsv)")
    ap.add_argument("--solo-descarga", action="store_true")
    ap.add_argument("--solo-unificar", action="store_true")
    ap.add_argument("--forzar", action="store_true", help="volver a consultar aunque ya exista en a_raw/")
    a = ap.parse_args()

    datasets = cargar_datasets(a.ids)
    for d in (RAW, CUR, ACC):
        d.mkdir(parents=True, exist_ok=True)

    if not a.solo_unificar:
        print("== A. Descarga de metadata ==")
        fallidos = []
        for ds in datasets:
            try:
                descargar(ds, a.forzar)
            except Exception as e:
                print(f"     ✘ {ds['base']}: {e}")
                fallidos.append(ds["base"])
        if fallidos:
            print(f"⚠ Fallaron: {', '.join(fallidos)} (vuelve a correr para reintentar)")
    if a.solo_descarga:
        return

    print("\n== B. Unión completa ==")
    union, catalogo = union_completa(datasets)
    if not union:
        sys.exit("No hay metadata para unir.")
    cols = CAMPOS_DATASET + sorted({k for f in union for k in f} - set(CAMPOS_DATASET),
                                   key=lambda k: (k.startswith(("bs_", "supl_")), k not in ENA_CAMPOS, k))
    escribir_tsv(CUR / "metadata_union_completa.tsv", union, cols)
    escribir_tsv(CUR / "catalogo_columnas.tsv", catalogo)
    print(f"   ✔ metadata_union_completa.tsv: {len(union)} runs × {len(cols)} columnas · catalogo_columnas.tsv")
    registros = [("metadata_union_completa.tsv", len(union), "todas")]
    registros.append(("catalogo_columnas.tsv", len(catalogo), "todas"))

    filtros = leer_tsv(Path(a.filtros)) if Path(a.filtros).exists() else []
    for nombre in a.decision:
        print(f"\n== C. Selección '{nombre}' ==")
        sel, info = seleccionar(union, nombre, filtros)
        cols_sel = CAMPOS_DATASET + ["run_accession", "sample_accession"] + info["finales"] + ["cumple_filtro", "motivo_exclusion"]
        escribir_tsv(CUR / f"metadata_seleccion_{nombre}.tsv", sel, cols_sel)
        print(f"   ✔ metadata_seleccion_{nombre}.tsv: {len(sel)} runs × {len(cols_sel)} columnas")
        reportes(nombre, sel, info, union, datasets)
        registros.append((f"metadata_seleccion_{nombre}.tsv", len(sel), nombre))

    for archivo, n, dec in registros:
        agregar_registro(CUR / "registro_curacion.tsv",
                         {"fecha_hora": ahora(), "archivo": archivo, "filas": n, "md5": md5(CUR / archivo), "decision": dec,
                          "datasets": ",".join(d["base"] for d in datasets), "commit": commit_git(), "comando": " ".join(sys.argv)},
                         ["fecha_hora", "archivo", "filas", "md5", "decision", "datasets", "commit", "comando"])


if __name__ == "__main__":
    main()
