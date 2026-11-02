# Convenciones del repositorio

## 1. Nombres
- Sin espacios, tildes ni ñ en nombres de archivos y carpetas: `espana_wgs`, no `España WGS`.
- Fechas en formato ISO: `YYYY-MM-DD` (o `YYYY-MM`), al inicio del nombre para que se ordenen solas.
- Documentos con versión: `YYYY-MM-DD_<nombre>_vN.<ext>` (ej. `2026-11-10_review_v2.docx`).
- Scripts numerados por orden de ejecución: `01_descargar.sh`, `02_qc.sh`.
- Datasets: siempre con el `id` de `02_config/datasets.tsv` (ej. `chongqing_wgs`).

## 2. Ramas
- `main` contiene solo lo revisado y funcional. Nadie trabaja directo en `main`.
- Cada persona trabaja en una rama por tarea: `<linea>/<tarea>` (ej. `2_shotgun/descarga`, `1_16S/dada2`).
- Para integrar: `push` de la rama → Pull Request en GitHub → revisión de otra integrante → merge.

```bash
git switch main && git pull           # partir actualizada
git switch -c 2_shotgun/descarga      # nueva rama
# ...trabajo...
git add <archivos> && git commit -m "2_shotgun: descarga con verificación MD5"
git push -u origin 2_shotgun/descarga # luego abrir el Pull Request en GitHub
```

## 3. Commits
- Un commit = un cambio con sentido propio.
- Mensaje: `<línea o carpeta>: <qué se hizo>` en presente. Ej. `0_comun: agrega verificación MD5`, `docs: acta reunión 2026-11-05`.
- Nunca commitear: datos, `paths.ini`, contraseñas o tokens, archivos > 50 MB.

## 4. Versiones
- **Tags** en cada hito: `git tag -a v0.1-entorno -m "Entorno base"` y `git push --tags`.
  Los informes y la tesis citan el tag usado.
- **Software:** todo entorno se exporta con versión exacta al crearlo o modificarlo; los pipelines se ejecutan con versión fija (`-r`).
- **Bases de datos:** cada BD descargada se anota en el manifiesto (nombre, release, fecha, checksum).
- **Resultados:** cada carpeta de `05_results/` lleva un `RUN_INFO.txt` con:
  fecha, persona, commit (`git rev-parse --short HEAD`), dataset, comando ejecutado,
  versiones de software y BD, parámetros, equipo (WSL/Ubuntu, RAM, hilos).
- **Metadatos:** `a_raw/` nunca se edita; toda corrección se hace por script hacia `b_curated/`.

## 5. Código
- Rutas siempre desde `02_config/paths.ini`, nunca escritas dentro del script.
- Accessions siempre desde `02_config/datasets.tsv`.
- Cada script empieza con un comentario: qué hace, entradas, salidas y ejemplo de uso.
- Semillas aleatorias fijas y declaradas (submuestreo, ML).
- Comentarios en español.

## 6. Datos
- Los datos crudos no se modifican: cada transformación genera un archivo nuevo en otra carpeta.
- Toda descarga deja registro en `03_data/b_accessions/` (fecha, URLs, MD5, verificación).
