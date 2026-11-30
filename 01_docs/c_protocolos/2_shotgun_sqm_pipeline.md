# Protocolo — Procesamiento shotgun con sqm_pipeline (Leftraru)

sqm_pipeline (profesora; ~/microbiota_depresion/sqm/sqm_pipeline, SqueezeMeta 1.8.0 parchado en ~/microbiota_depresion/sqm/sqm180) hace:
descarga ENA → A: fastp + compuerta QC + metaSPAdes → B: SqueezeMeta + MetaWRAP → MAGs.
Este repo decide QUÉ se procesa (parcelas HC/MDD), sigue el estado y guarda los resultados livianos.

## Configuración (una vez)
`02_config/paths.ini` en Leftraru:
```
[rutas]
raw_reads = ~/microbiota_depresion/datos/c_raw_reads
sqm_pipeline = ~/microbiota_depresion/sqm/sqm_pipeline
```

## Ciclo por parcela
| Paso | Comando | Resultado |
|---|---|---|
| 1 | `python3 04_scripts/0_comun/01_metadata.py <dataset>` | metadata ENA + grupo (solo runs nuevos) |
| 2 | `python3 04_scripts/2_shotgun/02_parcela_sqm.py <dataset> --dry-run` y luego sin `--dry-run` | lista `sqm/sqm_pipeline/listas/<dataset>_parcela_NN.txt` |
| 3 | detener sesiones y `bash iniciar.sh listas/<lista>` en sqm/sqm_pipeline | descarga y proceso |
| 4 | `python3 04_scripts/2_shotgun/03_estado_sqm.py <dataset>` | avance; muestras a revisar |
| 5 | `python3 04_scripts/2_shotgun/04_recoger_sqm.py <dataset>` | `05_results/2_shotgun/<fecha>_<dataset>_sqm/` + RUN_INFO.txt |
| 6 | commit de tabla, parcelas y resultados; liberar espacio en sqm/sqm_pipeline/out | — |

Estados: pendiente → enviado → descargado → ensamblado → listo | revisar (motivo en `detalle`).
La lista de cada parcela repite las muestras aún en curso, para no perderlas al reiniciar iniciar.sh.

## Antes del piloto
Prueba de humo de sqm_pipeline (HUMO=1 en recursos.conf, 1 muestra). Ver guía de sqm_pipeline, sección 7.
