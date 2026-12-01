# Protocolo — Procesamiento shotgun con sqm_pipeline (lotes de 5 HC + 5 MDD)

Guía completa del pipeline: doc "sqm_pipeline — guía de uso para el proyecto FIU".
Leftraru procesa; Ubuntu guarda la copia definitiva (05_results/2_shotgun/1_salida_pipeline, fuera de Git).
La tabla de estado (03_data/b_accessions/<dataset>/<dataset>_runs.tsv) se edita SOLO en Leftraru.

## Configuración
paths.ini en Leftraru:  sqm_pipeline = ~/microbiota_depresion/sqm/sqm_pipeline
paths.ini en Ubuntu:    leftraru_host = leftraru
                        sqm_remoto = /home/agalaz/microbiota_depresion/sqm/sqm_pipeline
                        salida_pipeline = 05_results/2_shotgun/1_salida_pipeline
~/.ssh/config en Ubuntu: Host leftraru (Port 4603, ControlMaster auto, ControlPersist 8h)

## Primer lote (una vez)
[Leftraru] python3 04_scripts/2_shotgun/02_lote_sqm.py <dataset> --reiniciar
           cd <sqm_pipeline> && bash iniciar.sh $(cat listas/.ultimo_<dataset>)

## Cada 2 días
1. [Ubuntu]   ssh leftraru                                  (abre la conexión; dejar esa terminal abierta)
2. [Ubuntu]   bash 04_scripts/2_shotgun/05_exportar_sqm.sh --dry-run ; luego sin --dry-run
3. [Leftraru] bash 04_scripts/2_shotgun/07_ciclo_lote.sh <dataset>
4. [Ubuntu]   git pull

07 hace: detener → estado (03) → resumen liviano al repo (04) → borrar lo exportado (06) → lote nuevo (02) → iniciar.sh → commit/push.

Estados: pendiente → enviado → descargado → ensamblado → listo → exportado  (o revisar).
Muestras "revisar" quedan en out/ y no se exportan ni se borran: revisar el motivo a mano.
