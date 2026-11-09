# Datos del piloto · Chongqing 6 MDD + 6 HC (shotgun + 16S)

**Proyecto:** FIU "Vida Saludable", Eje 1 · **Línea:** 0_comun → 2_shotgun / 1_16S · **Versión:** v1 (2026-11-09) · **Responsable:** Alelí Galaz

---

## 1. Qué se descargó

| | Shotgun | 16S |
|---|---|---|
| BioProject | PRJNA1186998 | PRJNA1190316 |
| Runs | 12 (24 archivos R1/R2) | 12 (24 archivos R1/R2) |
| Tamaño | 79,6 GB | 0,18 GB |
| Profundidad | 44,0–45,8 M pares por muestra | 67–348 mil lecturas por muestra |
| Ubicación | `/data/fiu/c_raw_reads/PRJNA1186998_shotgun/` | `/data/fiu/c_raw_reads/PRJNA1190316_16S/` |
| Verificación | MD5 de cada archivo contra ENA (24/24 ok) | MD5 de cada archivo contra ENA (24/24 ok) |

Los FASTQ no van a Git (están en `.gitignore`). En Git queda el registro exacto de qué se bajó:

- `03_data/b_accessions/<ACC>_<tecnica>_urls.tsv`: URL y MD5 esperado de cada archivo.
- `03_data/b_accessions/<ACC>_<tecnica>_descarga.tsv`: MD5 obtenido, estado y si el run quedó pareado.
- `03_data/b_accessions/registro_descargas.tsv`: fecha y hora de cada corrida.

### Muestras

| Grupo | Sujeto | Run shotgun | Pares (M) | GB | Run 16S |
|---|---|---|---|---|---|
| MDD | YF279 | SRR31670536 | 44,2 | 6,4 | SRR31486062 |
| MDD | YF507 | SRR31670519 | 44,3 | 6,5 | SRR31486045 |
| MDD | YF1234 | SRR31670540 | 44,2 | 6,5 | SRR31486066 |
| MDD | YF765 | SRR31670500 | 44,2 | 6,6 | SRR31486026 |
| MDD | YF661 | SRR31670507 | 44,4 | 6,6 | SRR31486033 |
| MDD | YF622 | SRR31670509 | 44,0 | 6,5 | SRR31486035 |
| HC | DF129 | SRR31670562 | 45,5 | 6,7 | SRR31486088 |
| HC | CF644 | SRR31670568 | 45,6 | 6,8 | SRR31486094 |
| HC | DF45 | SRR31670549 | 45,6 | 6,6 | SRR31486075 |
| HC | CF561 | SRR31670578 | 45,4 | 6,6 | SRR31486104 |
| HC | CF526 | SRR31670548 | 45,8 | 6,8 | SRR31486074 |
| HC | CF553 | SRR31670493 | 45,8 | 6,8 | SRR31486019 |

Fuente de la selección: `02_config/decisiones/seleccion_piloto.tsv`.

---

## 2. Por qué este dataset

| Razón | Detalle |
|---|---|
| 16S y shotgun de los **mismos sujetos** | Misma extracción de ADN para ambos. Es el único dataset público revisado que permite comparar los dos métodos sin efecto de cohorte. El sujeto se une por el ID (`YF507` ↔ `YF507.338F_875R`). |
| Pacientes **sin fármacos** (primer episodio, drug-naïve) | Elimina el principal confusor descrito en el review: los antidepresivos alteran la microbiota. |
| Diagnóstico estandarizado | DSM-5 por dos psiquiatras; severidad con HAMD-17 y HAMA. Controles con HAMD-17 y HAMA < 7. |
| Exclusiones estrictas | Sin antibióticos, probióticos ni prebióticos en el último mes, y sin comorbilidades psiquiátricas o físicas. |
| Mismas herramientas que nuestro pipeline | El paper usó MetaPhlAn 4.1.1 y HUMAnN 3.9: las mismas versiones instaladas en `fiu_humann`, así que las diferencias con el paper se pueden atribuir al preprocesamiento o a la estadística. |
| Grupo disponible en la metadata | `sample_description` = MDD / HC en las 90 muestras (46 / 44). |
| Profundidad suficiente | ~45 M pares por muestra en shotgun: suficiente para el perfil taxonómico y funcional (y para MAGs en la tesis). |

Referencia: Liu X et al. (2025). *Translational Psychiatry* 16:11. DOI 10.1038/s41398-025-03743-3.

## 3. Por qué estas 12 muestras

| Decisión | Razón |
|---|---|
| **6 MDD + 6 HC** | Mínimo para probar pruebas estadísticas por grupo, no solo el pipeline. |
| **Los más cercanos a la mediana de profundidad de su grupo** | Evita casos extremos (muestras muy profundas o muy superficiales). Los tiempos, la RAM y los tamaños medidos en el piloto representan mejor al dataset completo. |
| **Shotgun + 16S de los mismos 12 sujetos** | Permite la primera comparación 16S vs shotgun (línea 9_integracion) desde el piloto. |
| **12 de 90 muestras (~80 GB de 605 GB)** | Permite medir tiempos, RAM y espacio real antes de escalar; base para la solicitud a NLHPC. |

## 4. Limitaciones conocidas

- **Adolescentes (≤ 18 años):** su microbiota aún está madurando, así que no es directamente comparable con cohortes adultas. Esto pesa en el meta-análisis, no en el desarrollo del pipeline.
- **Sin sexo, edad ni IMC por muestra en el repositorio:** no se pudo balancear el piloto por sexo. En el paper, MDD tiene 72 % mujeres y HC 57 %.
- **Metadata de SRA con errores:** el shotgun aparece como `Illumina MiSeq` / `OTHER`; según el paper es NovaSeq / shotgun.
- **Profundidad 16S variable (67–348 mil lecturas):** se maneja después con rarefacción o métodos composicionales.

## 5. Incidencias de la descarga

| Fecha | Incidencia | Solución |
|---|---|---|
| 2026-11-03 | 13 de 24 archivos shotgun fallaron el MD5, descargando con 4 conexiones por archivo (`-x 4`) | Reintento con `--conexiones 1` |
| 2026-11-06 | Los archivos dañados quedaban completos con su `.aria2` y no se volvían a bajar (0 B/s) | Corrección del `02`: se borran y se descargan de cero |
| 2026-11-09 | El disco externo (`/dev/sda1`) no estaba montado en `/data` | `sudo mount /dev/sda1 /data` antes de reintentar |

**Recomendación para el dataset completo:** usar siempre `--conexiones 1` y verificar que el disco esté montado (`df -h /data`) antes de descargar.

## 6. Cómo reproducir

1. Metadata: `python3 04_scripts/0_comun/01_metadata_descargar_unificar.py`
2. Simulación: `python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto --conexiones 1 --simular`
3. Descarga: `python3 04_scripts/0_comun/02_descargar_muestras.py --seleccion piloto --conexiones 1`

Software: `02_config/envs/versiones_software.tsv` (aria2 1.37.0).
