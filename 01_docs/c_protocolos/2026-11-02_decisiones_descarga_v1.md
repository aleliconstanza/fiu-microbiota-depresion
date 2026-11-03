# Descarga de metadata y muestras — decisiones y archivos

**Proyecto:** FIU "Vida Saludable", Eje 1 · **Línea:** 0_comun · **Scripts:** `01_metadata_descargar_unificar.py`, `02_descargar_muestras.py` · **Versión:** v1 (2026-11-02) · **Responsable:** Alelí Galaz

---

## 1. Flujo

```
02_config/datasets.tsv ──► 01 (A) descarga ──► a_raw/<ACC>_<tecnica>_runs|samples.tsv
                                              b_accessions/<ACC>_<tecnica>_urls.tsv
a_raw/*_suplementario.tsv ─┐
                           ├─► 01 (B) unión completa ──► b_curated/metadata_union_completa.tsv
                           │                              b_curated/catalogo_columnas.tsv
decisiones/metadata_*  ────┴─► 01 (C) selección ──► b_curated/metadata_seleccion_<nombre>.tsv
decisiones/filtros.tsv ───────┘                     + resumen / disponibilidad / revision

b_accessions/*_urls.tsv ─┐
decisiones/seleccion_* ──┼─► 02 descarga FASTQ ──► <raw_reads>/<ACC>_<tecnica>/<run>_1|2.fastq.gz
metadata_seleccion_* ────┘                          b_accessions/<ACC>_<tecnica>_descarga.tsv
```

## 2. Decisiones y su razón

| # | Decisión | Razón |
|---|---|---|
| D1 | El **accession del BioProject** es la clave de cada dataset; el `id` (`chongqing_wgs`) queda solo como etiqueta legible. | El accession es único, público y rastreable. El `id` sirve en tablas y figuras, pero no identifica el dato. |
| D2 | Todos los archivos se nombran **`<ACC>_<tecnica>_<contenido>.tsv`** (ej. `PRJNA1186998_shotgun_runs.tsv`). | Se lee de inmediato qué es cada archivo, y no choca cuando un mismo estudio tiene 16S y shotgun (Chongqing). |
| D3 | **Sin fecha en los nombres.** Cada carpeta tiene un **registro acumulativo** (`registro_*.tsv`) con fecha y hora exactas, md5, filas y acción (`nuevo` / `reemplazado` / `sin_cambios`). | Nombres simples. La trazabilidad queda en el registro y en Git, que guarda la versión anterior si un archivo se reemplaza. |
| D4 | `a_raw/` **no se sobrescribe** salvo con `--forzar`, y solo si el contenido cambió. | Respeta la regla de que `a_raw/` nunca se edita: lo que llega del repositorio queda intacto. |
| D5 | **El código no toma decisiones; las lee de archivos** en `02_config/decisiones/`. | Un mismo script sirve para distintas selecciones (base, piloto, semestre…) sin tocar el código, y cada decisión queda visible y versionada. |
| D6 | Se generan **dos uniones**: una **completa** (todas las columnas de todos los datasets) y una **seleccionada** (columnas finales definidas en un archivo de decisión). | La completa no pierde información y reduce el sesgo de elegir antes de mirar. La seleccionada es la que se usa para comparar cohortes. |
| D7 | Las columnas finales se arman desde **columnas originales con prioridad** (`sexo ← host_sex, sex, …`). | Los repositorios nombran distinto la misma variable. Si se unieran solo por nombre idéntico, quedarían duplicados ocultos. |
| D8 | Los **valores se traducen con una tabla** (`Healthy → HC`, `mujer → F`, `PD_… → MDD`). Lo que no se puede traducir se informa en `revision_<nombre>.md`. | Evita adivinar con reglas escondidas en el código. Todo valor nuevo obliga a una decisión explícita. |
| D9 | Los **filtros de inclusión** (ej. España IMC < 30) van en `decisiones/filtros.tsv`, no en `datasets.tsv`. Los runs no se borran: se marcan con `cumple_filtro` y `motivo_exclusion`. | Filtrar es una decisión del análisis, no una característica del dataset. Marcar en vez de borrar permite ver cuántos y por qué se excluyen. |
| D10 | Si falta el dato que exige un filtro, la regla dice qué hacer (`si_falta_dato = excluir`). | En España el IMC no está en ENA. Sin suplementario, nadie entra por error al grupo "no obesos". |
| D11 | Los datos que solo están en el paper van en **`a_raw/<ACC>_<tecnica>_suplementario.tsv`**, unidos por run, muestra o alias; sus columnas entran con prefijo `supl_`. | Se distinguen siempre de lo que entrega el repositorio, y no se edita la metadata original. |
| D12 | La metadata se baja de **ENA** (runs, URLs FASTQ, MD5) + **BioSample** (NCBI para SAMN, ENA para SAMEA). NCBI se usa como respaldo si ENA no tiene el proyecto. | ENA entrega las URLs y los MD5 que necesita el 02. BioSample tiene las variables clínicas. |
| D13 | La descarga de FASTQ usa **aria2c** con verificación **MD5** y es **reanudable**. Lo ya verificado no se vuelve a bajar. | Son cientos de GB: un corte no obliga a empezar de cero y cada archivo queda comprobado contra ENA. |
| D14 | El 02 baja solo lo que dice una **selección** (`--seleccion <nombre>`) o un dataset completo (`--ids`). Antes revisa el **espacio libre** y aborta si no alcanza. | Lo que se baja también es una decisión. Así no se llena el disco por error. |
| D15 | **Piloto:** Chongqing, **6 MDD + 6 HC**, shotgun + 16S de los mismos sujetos. En cada grupo se eligieron los sujetos más cercanos a la mediana de profundidad. | 6 por grupo es el mínimo para probar estadística. La misma persona con 16S y shotgun permite comparar métodos. Las profundidades típicas evitan casos extremos. ~80 GB. |

## 3. Archivos

### 3.1 Configuración y decisiones (se editan a mano · van a Git)

| Archivo | Para qué | Columnas clave |
|---|---|---|
| `02_config/datasets.tsv` | Lista única de datasets. Ningún accession se escribe dentro de un script. | `id`, `accession`, `tecnica`, `estudio`, `doi`, `pais`, `ciudad`, `poblacion`, `linea`, `incluir`, `rol`, `nota` |
| `02_config/decisiones/metadata_columnas_<nombre>.tsv` | Qué columnas finales existen y de qué columnas originales salen, en orden de prioridad. Puede aplicar una transformación (`regex:`, `suma_gb`, `minusculas`). | `columna_final`, `prioridad`, `columna_origen`, `transformacion`, `tipo` (texto/numero), `nota` |
| `02_config/decisiones/metadata_valores_<nombre>.tsv` | Traducción de valores a categorías comunes. | `columna_final`, `valor_original`, `valor_final`, `coincidencia` (exacta/prefijo/regex) |
| `02_config/decisiones/filtros.tsv` | Reglas de inclusión por dataset. | `accession`, `columna`, `operador`, `valor`, `si_falta_dato`, `motivo` |
| `02_config/decisiones/seleccion_<nombre>.tsv` | Runs a descargar. El 02 toma toda columna que empiece con `run`. | ej. `grupo`, `sujeto`, `run_shotgun`, `run_16S`, `criterio` |
| `02_config/paths.ini` *(no Git)* | Carpeta de las lecturas crudas en cada equipo (clave `raw_reads`). | — |

### 3.2 Salidas del 01 (las genera el script · van a Git)

| Archivo | Qué contiene | Por qué existe |
|---|---|---|
| `a_raw/<ACC>_<tecnica>_runs.tsv` | Una fila por run, tal como la entrega ENA. | Fuente técnica: profundidad, plataforma, URLs. |
| `a_raw/<ACC>_<tecnica>_samples.tsv` | Una fila por muestra con todos los atributos de BioSample. | Fuente clínica: grupo, sexo, edad, IMC… |
| `a_raw/<ACC>_<tecnica>_suplementario.tsv` *(manual)* | Datos del paper. | Completa lo que el repositorio no tiene. |
| `a_raw/registro_descargas.tsv` | Fecha y hora, archivo, filas, md5, acción y commit de cada descarga. | Sustituye la fecha en el nombre. Permite saber cuándo cambió algo. |
| `b_accessions/<ACC>_<tecnica>_urls.tsv` | URL, md5 y bytes de R1/R2 de cada run. | Registro exacto de los datos a bajar; lo lee el 02. |
| `b_accessions/registro_descargas.tsv` | Igual que el de `a_raw/`, más las descargas de FASTQ. | Trazabilidad de los datos crudos. |
| `b_curated/metadata_union_completa.tsv` | Todas las filas y todas las columnas. Datos del dataset + run + muestra (`bs_`) + suplementario (`supl_`). | Nada se pierde; base para cualquier selección futura. |
| `b_curated/catalogo_columnas.tsv` | Por dataset y columna: origen, filas con dato, valores distintos y ejemplos. | Saber qué variables cubre cada estudio antes de decidir. |
| `b_curated/metadata_seleccion_<nombre>.tsv` | Columnas finales ya traducidas, más `cumple_filtro` y `motivo_exclusion`. | Tabla de trabajo para comparar cohortes. |
| `b_curated/resumen_<nombre>.tsv` | Una fila por dataset: n, grupos, % mujeres, edad, IMC, plataforma, profundidad, GB, filtro. | Comparar la reproducibilidad entre estudios. |
| `b_curated/disponibilidad_<nombre>.tsv` | % de runs con dato en cada columna final. | Ver qué covariables se pueden usar en cada cohorte. |
| `b_curated/revision_<nombre>.md` | De qué columna salió cada variable, qué valores quedaron sin traducir, runs sin FASTQ, exclusiones. | Lista de pendientes antes de usar la tabla. |
| `b_curated/registro_curacion.tsv` | Fecha y hora, archivo, filas, md5, decisión, commit y comando. | Saber con qué decisión y qué versión del código se generó cada tabla. |

### 3.3 Salidas del 02

| Archivo | Git | Qué contiene |
|---|---|---|
| `<raw_reads>/<ACC>_<tecnica>/<run>_1.fastq.gz`, `_2.fastq.gz` | **No** (disco externo) | Lecturas crudas. |
| `b_accessions/<ACC>_<tecnica>_descarga.tsv` | Sí | Estado actual de cada archivo: md5 esperado y obtenido, bytes, `ok` / `md5_distinto` / `incompleto` / `sin_url_en_ENA`, si el run quedó pareado. |
| `b_accessions/registro_descargas.tsv` | Sí | Una fila por dataset en cada corrida (runs ok, problemas, selección usada). |

## 4. Uso

```bash
# 1) metadata: descarga lo que falte + unión completa + selección 'base'
python3 04_scripts/0_comun/01_metadata_descargar_unificar.py
#    revisar b_curated/revision_base.md y catalogo_columnas.tsv; ajustar decisiones y repetir:
python3 04_scripts/0_comun/01_metadata_descargar_unificar.py --solo-unificar

# 2) muestras: primero simular, luego bajar
python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto --simular
python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto
```

- **Agregar un dataset:** una fila en `datasets.tsv` y luego correr el 01.
- **Nueva selección de columnas:** copiar `metadata_columnas_base.tsv` como `metadata_columnas_<nombre>.tsv` (y su `metadata_valores_<nombre>.tsv`), y correr el 01 con `--decision <nombre>`.
- **Nueva selección de muestras:** crear `seleccion_<nombre>.tsv` con columnas `run…`, y correr el 02 con `--seleccion <nombre>`.

## 5. Hallazgos en la metadata que motivaron decisiones (consulta 2026-11-02)

| Dataset | Hallazgo | Cómo se resolvió |
|---|---|---|
| Chongqing 16S y shotgun | El grupo está en `sample_description` (`MDD`/`HC`). No hay sexo, edad ni IMC por muestra. | Prioridad 2 de `grupo`. El sexo queda vacío, y se informa. |
| Chongqing 16S ↔ shotgun | Mismo sujeto con distinto alias (`YF728.338F_887R` ↔ `YF728`). | `sujeto ← sample_alias` con `regex:^([A-Za-z]+_?\d+)`. |
| Chongqing shotgun | SRA dice `Illumina MiSeq` / `OTHER`; el paper dice NovaSeq / shotgun. | Se deja como viene y se anota en `datasets.tsv → nota`. |
| Rusia | Grupo solo en el alias (`PD_` / `HC_`). Sexo y edad solo en texto libre; algunos HC dicen "patient with major depressive disorder". | `grupo ← sample_alias` por prefijo. Sexo y edad por `regex` sobre la descripción, marcados para verificar con el paper. |
| Túnez | Edad en rangos (`18_29`); IMC con `UD` / `not applicable`. | Columna aparte `edad_rango`. `UD` cuenta como dato vacío. |
| España | Grupo en `sample_description` (`Depression`/`Control`); sexo `mujer`/`hombre`/`NA`; sin IMC. 2 runs sin FASTQ y 1 run con 0 lecturas. | Traducción en `metadata_valores_base.tsv`. IMC por suplementario; si falta, el run queda excluido (D10). |
| Wuhan | Metadata completa (grupo, sexo, edad, IMC, talla, sin pro/antibióticos). | Sin ajustes. |

## 6. Pendientes

- [ ] `PRJEB76994_shotgun_suplementario.tsv` con el IMC desde el material suplementario (Mora-Martínez 2026).
- [ ] Verificar con el paper el sexo y la edad de Rusia extraídos del texto libre, y si la cohorte incluye bipolar (ICD-10 F31).
- [ ] Confirmar la clave de `paths.ini` (`raw_reads`) en cada equipo.
- [ ] Revisar `revision_base.md` después de la primera corrida real.
