#!/usr/bin/env python3
"""
02 · Descargar las muestras (FASTQ pareados) de los datasets o de una selección

El código no decide qué bajar: lo lee de un archivo de selección o de los datasets que indiques.

ENTRADAS
  03_data/b_accessions/<ACC>_<tecnica>_urls.tsv     URLs, MD5 y bytes de cada run (los crea el 01)
  02_config/decisiones/seleccion_<nombre>.tsv       runs a bajar: toda columna cuyo nombre empiece con 'run'
                                                    (ej. run_shotgun y run_16S en seleccion_piloto.tsv)
  03_data/a_metadata/b_curated/metadata_seleccion_<decision>.tsv   solo si usas --solo-filtro
  02_config/paths.ini                               carpeta de lecturas crudas (raw_reads)

SALIDAS
  <raw_reads>/<ACC>_<tecnica>/<run>_1.fastq.gz y <run>_2.fastq.gz
  03_data/b_accessions/<ACC>_<tecnica>_descarga.tsv   estado actual de cada archivo (md5 esperado/obtenido, pareado)
  03_data/b_accessions/registro_descargas.tsv         acumulativo: una fila por dataset en cada corrida

USO (WSL/Ubuntu, desde la raíz del repo; para descargas largas, dentro de tmux)
  python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto --simular   # qué se bajaría y espacio
  python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto             # 6 MDD + 6 HC, shotgun + 16S
  python3 04_scripts/0_comun/02_descargar_muestras.py --ids chongqing_wgs            # dataset completo
  python3 04_scripts/0_comun/02_descargar_muestras.py --ids espana_wgs --solo-filtro base   # solo cumple_filtro=si
  python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto --verificar # recalcula MD5 de lo bajado
Opciones: --paralelo 4 (archivos a la vez) · --conexiones 4 (por archivo) · --destino /ruta (ignora paths.ini)
"""
from __future__ import annotations

import argparse
import configparser
import csv
import datetime as dt
import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "02_config"
DEC = CFG / "decisiones"
ACC = ROOT / "03_data" / "b_accessions"
CUR = ROOT / "03_data" / "a_metadata" / "b_curated"
ALIAS_RAW = ["raw_reads", "c_raw_reads", "lecturas_crudas", "crudas", "raw"]   # claves aceptadas en paths.ini
RE_RUN = re.compile(r"^[SED]RR\d+$")


# ------------------------------------------------------------------ utilidades
def ahora() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def leer_tsv(p: Path) -> list[dict]:
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh, delimiter="\t")]


def escribir_tsv(p: Path, filas: list[dict], cols: list[str]) -> None:
    with open(p, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def agregar_registro(p: Path, fila: dict, cols: list[str]) -> None:
    nuevo = not p.exists()
    with open(p, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def md5(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def gb(n: float) -> str:
    return f"{n / 1e9:,.1f} GB"


def commit_git() -> str:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or "sin_git"
    except Exception:
        return "sin_git"


def carpeta_raw(destino: str | None) -> Path:
    if destino:
        return Path(os.path.expandvars(os.path.expanduser(destino)))
    ini = CFG / "paths.ini"
    if ini.exists():
        cfg = configparser.ConfigParser()
        cfg.read(ini, encoding="utf-8")
        for sec in cfg.sections():
            for k in ALIAS_RAW:
                v = cfg.get(sec, k, fallback="").strip()
                if v:
                    return Path(os.path.expandvars(os.path.expanduser(v)))
    defecto = ROOT / "03_data" / "c_raw_reads"
    print(f"⚠ paths.ini no indica la carpeta de lecturas crudas (claves: {', '.join(ALIAS_RAW)}). Uso {defecto.relative_to(ROOT)}.")
    return defecto


def buscar_aria2c() -> str:
    for c in [shutil.which("aria2c"), str(Path.home() / "miniforge3/envs/fiu_tools/bin/aria2c")]:
        if c and Path(c).exists():
            return c
    sys.exit("No encuentro aria2c. Corre 04_scripts/2_shotgun/00_instalar_software.sh o `conda activate fiu_tools`.")


def cargar_datasets() -> list[dict]:
    filas = [f for f in leer_tsv(CFG / "datasets.tsv") if f.get("accession")]
    for f in filas:
        f["base"] = f"{f['accession']}_{f['tecnica'].replace(' ', '')}"
    return filas


# ------------------------------------------------------------------ qué bajar
def plan_de_runs(a, datasets: list[dict]) -> dict[str, list[dict]]:
    """Devuelve {base: [filas de urls]} según --ids, --seleccion y --solo-filtro."""
    urls = {}
    for ds in datasets:
        p = ACC / f"{ds['base']}_urls.tsv"
        if p.exists():
            urls[ds["base"]] = leer_tsv(p)
    por_run = {u["run_accession"]: (b, u) for b, us in urls.items() for u in us}

    if a.seleccion:
        ps = DEC / f"seleccion_{a.seleccion}.tsv"
        if not ps.exists():
            sys.exit(f"No existe {ps.relative_to(ROOT)}")
        sel = leer_tsv(ps)
        cols = [c for c in (sel[0].keys() if sel else []) if c.lower().startswith("run")]
        runs = list(dict.fromkeys(v for f in sel for c in cols if RE_RUN.match(f.get(c, "")) for v in [f[c]]))
        if not runs:
            sys.exit(f"{ps.name}: no encontré columnas 'run…' con accesiones SRR/ERR/DRR.")
        faltan = [r for r in runs if r not in por_run]
        if faltan:
            sys.exit(f"Runs sin URLs (¿corriste el 01 para su dataset?): {', '.join(faltan[:10])}")
        plan = {}
        for r in runs:
            b, u = por_run[r]
            plan.setdefault(b, []).append(u)
        print(f"Selección '{a.seleccion}': {len(runs)} runs de {', '.join(plan)} (columnas: {', '.join(cols)})")
    else:
        plan = {}
        for i in a.ids:
            ds = next((d for d in datasets if i in (d.get("id"), d["accession"], d["base"])), None)
            if not ds:
                sys.exit(f"'{i}' no está en datasets.tsv")
            if ds["base"] not in urls:
                sys.exit(f"No hay {ds['base']}_urls.tsv en b_accessions/. Corre primero el 01.")
            plan[ds["base"]] = urls[ds["base"]]

    if a.solo_filtro:
        pm = CUR / f"metadata_seleccion_{a.solo_filtro}.tsv"
        if not pm.exists():
            sys.exit(f"No existe {pm.relative_to(ROOT)} (corre el 01 con --decision {a.solo_filtro})")
        ok = {m["run_accession"] for m in leer_tsv(pm) if m.get("cumple_filtro") == "si"}
        for b in plan:
            antes = len(plan[b])
            plan[b] = [u for u in plan[b] if u["run_accession"] in ok]
            print(f"  {b}: filtro de '{a.solo_filtro}' deja {len(plan[b])} de {antes} runs")
    return plan


def tareas(base: str, sel: list[dict], destino: Path, previo: dict, verificar: bool):
    pend, listos, sin = [], [], []
    for u in sel:
        if not u.get("url_1"):
            sin.append(u["run_accession"])
            continue
        if u.get("layout", "").upper() == "PAIRED" and not u.get("url_2"):
            print(f"  ⚠ {u['run_accession']}: PAIRED pero ENA tiene un solo archivo")
        for n in ("1", "2"):
            if not u.get(f"url_{n}"):
                continue
            t = {"run_accession": u["run_accession"], "sample_accession": u.get("sample_accession", ""),
                 "archivo": f"{u['run_accession']}_{n}.fastq.gz", "url": u[f"url_{n}"],
                 "md5_esperado": u.get(f"md5_{n}", ""), "bytes": int(u.get(f"bytes_{n}") or 0)}
            p = destino / t["archivo"]
            ctl = Path(str(p) + ".aria2")
            # archivo de tamaño completo pero con .aria2: aria2c falló el MD5 y lo dejó así; reanudarlo
            # no baja nada (0 B/s) y vuelve a fallar. Se borra para bajarlo de cero.
            if p.exists() and ctl.exists() and t["bytes"] and p.stat().st_size >= t["bytes"]:
                print(f"  ⚠ {t['archivo']}: completo pero no verificado (MD5 falló antes); se borra y se baja de nuevo")
                p.unlink()
                ctl.unlink()
            if p.exists() and not ctl.exists():
                pr = previo.get(t["archivo"], {})
                if not verificar and pr.get("estado") == "ok" and pr.get("md5_esperado") == t["md5_esperado"] \
                        and str(p.stat().st_size) == pr.get("bytes_obtenidos"):
                    listos.append({**t, "md5_obtenido": pr["md5_obtenido"], "bytes_obtenidos": pr["bytes_obtenidos"], "estado": "ok"})
                    continue
                m = md5(p)
                if m == t["md5_esperado"]:
                    listos.append({**t, "md5_obtenido": m, "bytes_obtenidos": p.stat().st_size, "estado": "ok"})
                    continue
                print(f"  ⚠ {t['archivo']}: MD5 no coincide; se vuelve a bajar")
                p.unlink()
            pend.append(t)
    return pend, listos, sin


def bajar(aria2c: str, pend: list[dict], destino: Path, a) -> None:
    lista = destino / ".aria2_lista.txt"
    with open(lista, "w", encoding="utf-8", newline="\n") as fh:
        for t in pend:
            fh.write(f"{t['url']}\n  out={t['archivo']}\n")
            if t["md5_esperado"]:
                fh.write(f"  checksum=md5={t['md5_esperado']}\n")
    cmd = [aria2c, "-i", str(lista), "-d", str(destino), "-c", "-j", str(a.paralelo), "-x", str(a.conexiones),
           "-s", str(a.conexiones), "--check-integrity=true", "--auto-file-renaming=false", "--allow-overwrite=true",
           "--max-tries=10", "--retry-wait=30", "--timeout=120", "--summary-interval=300",
           "--console-log-level=warn", "--file-allocation=none"]
    print("  $ aria2c -i .aria2_lista.txt -c -j", a.paralelo, "-x", a.conexiones, "…")
    subprocess.call(cmd)
    lista.unlink(missing_ok=True)


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--seleccion", help="nombre del archivo decisiones/seleccion_<nombre>.tsv")
    g.add_argument("--ids", nargs="+", help="id, accession o <ACC>_<tecnica> de datasets.tsv (todos sus runs)")
    ap.add_argument("--solo-filtro", metavar="DECISION", help="solo runs con cumple_filtro=si en metadata_seleccion_<DECISION>.tsv")
    ap.add_argument("--simular", action="store_true", help="muestra qué se bajaría y el espacio necesario")
    ap.add_argument("--verificar", action="store_true", help="recalcula el MD5 de los archivos ya descargados")
    ap.add_argument("--paralelo", type=int, default=4)
    ap.add_argument("--conexiones", type=int, default=4)
    ap.add_argument("--destino", help="carpeta base de lecturas crudas (por defecto, paths.ini)")
    a = ap.parse_args()

    plan = plan_de_runs(a, cargar_datasets())
    raiz = carpeta_raw(a.destino)
    trabajo, total = [], 0
    for base, sel in plan.items():
        destino = raiz / base
        pe = ACC / f"{base}_descarga.tsv"
        previo = {r["archivo"]: r for r in leer_tsv(pe)} if pe.exists() else {}
        pend, listos, sin = tareas(base, sel, destino, previo, a.verificar)
        b = sum(t["bytes"] for t in pend)
        total += b
        print(f"[{base}] {len(sel)} runs · listos {len(listos)} archivos · por bajar {len(pend)} ({gb(b)})"
              + (f" · ⚠ {len(sin)} sin FASTQ en ENA" if sin else ""))
        trabajo.append((base, destino, pend, listos, sin, previo))

    raiz.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(raiz).free
    print(f"\nTotal por bajar: {gb(total)} · libre en {raiz}: {gb(libre)}")
    if a.simular:
        return
    if total > libre * 0.95:
        sys.exit("✘ No hay espacio suficiente. Libera espacio, usa --destino o baja una selección más chica.")
    aria2c = buscar_aria2c() if total else ""

    for base, destino, pend, listos, sin, previo in trabajo:
        destino.mkdir(parents=True, exist_ok=True)
        if pend:
            print(f"\n[{base}] descargando {len(pend)} archivos en {destino}")
            bajar(aria2c, pend, destino, a)
        filas = list(listos)
        for t in pend:
            p = destino / t["archivo"]
            ctl = Path(str(p) + ".aria2")
            # archivo de tamaño completo pero con .aria2: aria2c falló el MD5 y lo dejó así; reanudarlo
            # no baja nada (0 B/s) y vuelve a fallar. Se borra para bajarlo de cero.
            if p.exists() and ctl.exists() and t["bytes"] and p.stat().st_size >= t["bytes"]:
                print(f"  ⚠ {t['archivo']}: completo pero no verificado (MD5 falló antes); se borra y se baja de nuevo")
                p.unlink()
                ctl.unlink()
            if p.exists() and not ctl.exists():
                m = md5(p)
                est = "ok" if (not t["md5_esperado"] or m == t["md5_esperado"]) else "md5_distinto"
                filas.append({**t, "md5_obtenido": m, "bytes_obtenidos": p.stat().st_size, "estado": est})
                if est == "md5_distinto":
                    p.unlink()   # un archivo dañado no se deja en disco: el próximo intento lo baja de cero
            else:
                filas.append({**t, "md5_obtenido": "", "bytes_obtenidos": "", "estado": "incompleto"})
        filas += [{"run_accession": r, "archivo": "", "estado": "sin_url_en_ENA"} for r in sin]
        lados = {}
        for f in filas:
            if f["estado"] == "ok":
                lados.setdefault(f["run_accession"], set()).add(f["archivo"].split("_")[-1][0])
        for f in filas:
            f["pareado"] = "si" if lados.get(f["run_accession"]) == {"1", "2"} else "no"
            f["carpeta"] = str(destino)
        # el archivo de estado conserva también runs bajados antes que no están en esta selección
        actuales = {f["archivo"] or f["run_accession"] for f in filas}
        filas += [r for k, r in previo.items() if k not in actuales]
        filas.sort(key=lambda f: (f["run_accession"], f.get("archivo", "")))
        escribir_tsv(ACC / f"{base}_descarga.tsv", filas,
                     ["run_accession", "sample_accession", "archivo", "bytes", "bytes_obtenidos", "md5_esperado",
                      "md5_obtenido", "estado", "pareado", "url", "carpeta"])
        ok_runs = {f["run_accession"] for f in filas if f["pareado"] == "si"}
        malos = [f for f in filas if f["estado"] not in ("ok", "sin_url_en_ENA")]
        agregar_registro(ACC / "registro_descargas.tsv",
                         {"fecha_hora": ahora(), "accession": base.split("_")[0], "tecnica": base.split("_", 1)[1],
                          "archivo": f"{base}_descarga.tsv", "filas": len(filas), "md5": "",
                          "accion": f"fastq: {len(ok_runs)} runs ok, {len(malos)} con problema"
                                    + (f", seleccion={a.seleccion}" if a.seleccion else ""),
                          "fuente": "ENA (aria2c)", "commit": commit_git()},
                         ["fecha_hora", "accession", "tecnica", "id", "archivo", "filas", "md5", "accion", "fuente", "commit"])
        print(f"[{base}] ✔ {len(ok_runs)} runs completos y pareados · estado en {base}_descarga.tsv")
        if malos:
            print(f"[{base}] ⚠ {len(malos)} archivos con problema; vuelve a correr el mismo comando para reintentar")


if __name__ == "__main__":
    main()
