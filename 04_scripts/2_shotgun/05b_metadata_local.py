#!/usr/bin/env python3
"""
05b — [UBUNTU] Metadata local de un proyecto, junto a sus datos exportados. Lo llama 05_exportar_sqm.sh.

Primera vez (no existe <P>_metadata.tsv):
    baja de ENA la metadata completa del proyecto (read_run, fields=all) y la guarda TAL CUAL en
    <salida_pipeline>/<P>/<P>_metadata_ENA_<fecha>.tsv   (copia exacta de la base de datos; no se edita)
    y crea la tabla de trabajo <P>_metadata.tsv = esa misma metadata + una columna final "exportado".
Cada vez:
    exportado = TRUE   si <P>/<RUN>/EXPORT_OK.txt existe (copia verificada)
              = FALSE  si la exportación de ese run se intentó y falló (--fallo RUN ...)
              = vacío  si aún no se intenta

Uso:  python3 05b_metadata_local.py <salida_pipeline> <P> [--fallo RUN RUN ...]
"""
import csv
import os
import sys
import tempfile
import time
import urllib.request
from datetime import date
from pathlib import Path

ENA = "https://www.ebi.ac.uk/ena/portal/api/filereport?accession={p}&result=read_run&fields=all&format=tsv"


def bajar(url, intentos=4):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception as e:
            if i == intentos - 1:
                raise
            print(f"  reintento ENA {i + 1} ({e})")
            time.sleep(10 * (i + 1))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    salida, p = Path(sys.argv[1]), sys.argv[2]
    fallos = set(sys.argv[sys.argv.index("--fallo") + 1:]) if "--fallo" in sys.argv else set()
    d = salida / p
    d.mkdir(parents=True, exist_ok=True)
    tabla = d / f"{p}_metadata.tsv"

    if not tabla.exists():
        crudo = bajar(ENA.format(p=p))
        if len(crudo.splitlines()) < 2:
            print(f"AVISO: ENA no devolvió metadata para {p}; no se crea la tabla local")
            return
        original = d / f"{p}_metadata_ENA_{date.today():%F}.tsv"
        original.write_bytes(crudo)                     # copia exacta, byte a byte
        os.chmod(original, 0o444)                       # solo lectura: no se edita
        filas = list(csv.DictReader(crudo.decode().splitlines(), delimiter="\t"))
        for f in filas:
            f["exportado"] = ""
        cols = list(filas[0].keys())
        print(f"Metadata de ENA guardada: {original.name} ({len(filas)} runs, {len(cols) - 1} columnas)")
    else:
        with open(tabla, newline="") as fh:
            filas = list(csv.DictReader(fh, delimiter="\t"))
        cols = list(filas[0].keys())

    for f in filas:
        r = f.get("run_accession", "")
        if (d / r / "EXPORT_OK.txt").exists():
            f["exportado"] = "TRUE"
        elif r in fallos:
            f["exportado"] = "FALSE"

    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(filas)
    os.replace(tmp, tabla)
    n = {v: sum(f["exportado"] == v for f in filas) for v in ("TRUE", "FALSE", "")}
    print(f"Metadata local: {tabla}  →  TRUE={n['TRUE']}  FALSE={n['FALSE']}  sin exportar={n['']}")


if __name__ == "__main__":
    main()
