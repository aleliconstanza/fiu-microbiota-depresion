"""Funciones compartidas: raíz del repo, rutas desde paths.ini, lectura/escritura de TSV."""
import configparser
import csv
import os
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def ruta(clave):
    """Devuelve la ruta de `clave` en 02_config/paths.ini (busca en todas las secciones)."""
    ini = Path(os.environ.get("PATHS_INI", REPO / "02_config" / "paths.ini"))
    if not ini.exists():
        raise SystemExit(f"ERROR: no existe {ini}. Copia paths.example.ini a paths.ini y edítalo.")
    cp = configparser.ConfigParser()
    cp.read(ini)
    for sec in cp.sections():
        if cp.has_option(sec, clave):
            p = Path(os.path.expanduser(cp.get(sec, clave)))
            return p if p.is_absolute() else REPO / p
    raise SystemExit(f"ERROR: falta la clave '{clave}' en {ini}")


def leer_tsv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def escribir_tsv(path, filas, columnas):
    """Escritura atómica: si se corta a la mitad, el archivo anterior queda intacto."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columnas, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for fila in filas:
            w.writerow({c: fila.get(c, "") for c in columnas})
    os.replace(tmp, path)


def config_descarga(proyecto):
    """Fila de 02_config/descarga.tsv para el proyecto; si no tiene fila propia, la fila 'default'."""
    filas = {f["proyecto"]: f for f in leer_tsv(REPO / "02_config" / "descarga.tsv")}
    if proyecto in filas:
        return filas[proyecto]
    if "default" in filas:
        return filas["default"]
    raise SystemExit("ERROR: 02_config/descarga.tsv no tiene fila 'default' ni fila para " + proyecto)


def leer_runs_txt(path):
    """Lista de runs en orden, sin comentarios, líneas vacías ni duplicados."""
    vistos, runs = set(), []
    for linea in Path(path).read_text().splitlines():
        acc = linea.split("#")[0].strip()
        if acc and acc not in vistos:
            vistos.add(acc)
            runs.append(acc)
    return runs
