#!/usr/bin/env python3
"""
03 — Actualiza la tabla de runs con el avance de cada muestra en sqm_pipeline.

Uso:
    python3 04_scripts/2_shotgun/03_estado_sqm.py PRJNA762199

Estados: pendiente → enviado → descargado → ensamblado → listo → exportado  (o revisar)
("revisar": sqm_pipeline apartó la muestra; la columna detalle trae el motivo).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "00_utils"))
from sqm_utils import cargar_tabla, escribir_tsv, resumen, sincronizar, sqm_dir  # noqa: E402


def main(proyecto):
    sqm = sqm_dir()
    tabla, filas, columnas = cargar_tabla(proyecto)
    cambios = sincronizar(sqm, filas)
    escribir_tsv(tabla, filas, columnas)
    print(f"{proyecto}: {cambios} cambios\n{resumen(filas)}")
    exp = {v: sum(f.get("exportado") == v for f in filas) for v in ("TRUE", "FALLO")}
    print(f"  exportadas: {exp['TRUE']}   exportaciones fallidas: {exp['FALLO']}")
    for f in filas:
        if f.get("exportado") == "FALLO":
            print(f"  FALLÓ EXPORTACIÓN {f['run_accession']}: {f['detalle_exportacion']}")
        if f["estado"] == "revisar":
            print(f"  REVISAR {f['run_accession']} ({f['grupo']}): {f['detalle']}")
    aviso = sqm / "AVISO_ESPACIO.txt"
    if aviso.exists():
        print(f"\nATENCIÓN: sqm_pipeline está en pausa por espacio → {aviso}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
