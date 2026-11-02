# FIU "Vida Saludable" — Microbiota intestinal y depresión

Proyecto ANID FIUF-137139 (USACH), Eje 1: caracterización de la microbiota intestinal en
depresión vs. controles sanos. Repositorio común del equipo para las líneas 16S, shotgun,
machine learning y metabolitos.

> Antes de trabajar, lee [`CONVENCIONES.md`](CONVENCIONES.md): nombres de archivos,
> ramas, commits y registro de versiones.

---

## Inicio rápido

```bash
git clone git@github.com:<usuario>/fiu-microbiota-depresion.git
cd fiu-microbiota-depresion
cp 02_config/paths.example.ini 02_config/paths.ini   # editar con las rutas propias
python3 main.py check                                # verifica estructura y rutas
```

---

## ⚠️ Versiones: qué se fija y dónde

Todo resultado debe poder rastrearse hasta **qué datos, qué código, qué software y qué
bases de datos** lo produjeron. Cada capa tiene su lugar:

| Capa | Cómo se versiona | Dónde queda registrado |
|---|---|---|
| **Código** | Commits de Git; tags en cada hito (`v0.1-entorno`, `v1.0-semestre-2026-2`) | Historial de Git |
| **Datos** | Accession + fecha de consulta + MD5 de cada archivo descargado | `03_data/b_accessions/` |
| **Metadatos** | Original intacto → versión curada por script (el original nunca se edita) | `03_data/a_metadata/a_raw/` → `b_curated/` |
| **Software** | Entornos conda exportados con versión exacta; pipelines nf-core con `-r <versión>` | `02_config/` (se agrega en la etapa de entornos) |
| **Bases de datos de referencia** | Nombre, release, fuente, fecha de descarga y checksum | Manifiesto en `02_config/` (las BD no van a Git) |
| **Resultados** | Una carpeta por corrida, con fecha, que incluye `RUN_INFO.txt` (commit, versiones, parámetros) | `05_results/<línea>/` |
| **Documentos** | Fecha y sufijo `_vN` en el nombre; en Git solo versiones entregadas o acordadas | `00_admin/`, `01_docs/`, `07_reports/` |

**Regla:** un resultado sin `RUN_INFO.txt` no se usa en informes, tesis ni manuscritos.

---

## Estructura de carpetas

Las carpetas se numeran según el orden del flujo de trabajo. En `04_scripts/`,
`05_results/` y `06_figures/` se repiten las mismas **líneas de análisis**:

| Línea | Contenido |
|---|---|
| `0_comun` | Descarga, control de calidad y pasos compartidos |
| `1_16S` | Amplicón 16S rRNA (ASV, taxonomía) |
| `2_shotgun` | Metagenómica shotgun (read-based; MAGs en la tesis) |
| `3_ml` | Machine learning sobre matrices de taxa |
| `4_metabolitos` | Perfil funcional y metabolitos (rutas, módulos intestino–cerebro) |
| `9_integracion` | Comparación entre enfoques y cohortes; firma común |

### `00_admin/` — Gestión del proyecto
- `a_informes_VRIIC/` — Informes mensuales de actividades. Nombre: `YYYY-MM_informe_<nombre>.pdf`.
- `b_reuniones/` — Actas y acuerdos. Nombre: `YYYY-MM-DD_reunion.md`. Aquí se registran las decisiones metodológicas: qué se decidió, por qué y quién.

### `01_docs/` — Documentación científica
- `a_review/` — Revisión bibliográfica: tablas de extracción y borradores.
- `b_propuestas/` — Propuestas individuales y del equipo.
- `c_protocolos/` — Protocolos de cada paso (instalación, descarga, ejecución). Son el manual de uso del pipeline.

### `02_config/` — Configuración
- `datasets.tsv` — **Fuente única** de los datasets (id, accession, línea, filtros). Los scripts leen de aquí; ningún accession se escribe a mano en un script.
- `paths.example.ini` — Plantilla de rutas (sí va a Git).
- `paths.ini` — Rutas reales de cada equipo (**no va a Git**). El mismo código corre en WSL, Ubuntu o un servidor cambiando solo este archivo.

### `03_data/` — Datos
- `a_metadata/a_raw/` — Metadatos tal como se descargan (ENA, SRA, BioSample, suplementarios). **No se editan.**
- `a_metadata/b_curated/` — Metadatos limpios y armonizados entre cohortes (grupo, sexo, edad, IMC), generados por script desde `a_raw/`.
- `b_accessions/` — Listas de runs, URLs, MD5 y verificación de descarga: registro de los datos exactos usados.
- `c_raw_reads/` *(no Git)* — Lecturas crudas (fastq.gz).
- `d_clean_reads/` *(no Git)* — Lecturas tras control de calidad y remoción del hospedero.
- `e_reference_db/` *(no Git)* — Bases de datos de referencia (genoma humano, MetaPhlAn, HUMAnN, GTDB…).

Las carpetas sin Git pueden estar en un disco externo, indicándolo en `paths.ini`.

### `04_scripts/` — Código
- `00_utils/` — Funciones compartidas (lectura de `paths.ini`, registro de versiones).
- Una subcarpeta por línea, con scripts numerados por orden de ejecución (`01_descargar.sh`, `02_qc.sh`…).

### `05_results/` — Resultados
Una subcarpeta por corrida: `YYYY-MM-DD_<dataset>_<descripcion>/` con su `RUN_INFO.txt`.
Solo archivos livianos (matrices, estadísticas, reportes QC). Lo que supere 50 MB no se
sube: se documenta dónde está y cómo regenerarlo.

### `06_figures/` — Figuras
Figuras generadas por script (no editadas a mano), con el nombre de la corrida que las produjo.

### `07_reports/` — Productos
- `a_semestre_2026-2/` — Informe de la ayudantía (revisión, reporte técnico del pipeline).
- `b_tesis/` — Tesis de pregrado.
- `c_manuscritos/` — Artículos para publicación.

---

## Requisitos
- Ubuntu 22.04/24.04, nativo o en WSL2 (ver `01_docs/c_protocolos/`).
- Git, conda (Miniforge), Docker.
- 64 GB de RAM recomendados para el perfilamiento shotgun.
