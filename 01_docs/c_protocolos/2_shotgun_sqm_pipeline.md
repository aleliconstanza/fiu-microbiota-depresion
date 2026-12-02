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

## Dataset nuevo (una vez)
[Leftraru] 03_data/b_accessions/<dataset>/runs.txt + fila en 02_config/descarga.tsv
           python3 04_scripts/0_comun/01_metadata.py <dataset>   → commit y push
El primer lote del dataset nuevo se lanza con el ciclo normal: 07_ciclo_lote.sh <dataset>.
Las muestras en curso de otros datasets se mantienen en la lista; estado, resumen y limpieza se hacen para todos.
La exportación separa por dataset: 1_salida_pipeline/<dataset>/<RUN>/.

## Primer lote del proyecto (ya hecho, chongqing_wgs)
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

## Mantenimiento diario automático (Ubuntu, cron)
Con el dataset completo en una sola lista, no hace falta detener ni relanzar el pipeline:
basta exportar y limpiar a diario (el pipeline se pausa solo si falta cuota y sigue al liberarla).
08_diario.sh = git pull → 05 exportar → (Leftraru) 03 + 04 + 06 + commit/push → git pull.
Requisitos: llave SSH aceptada por NLHPC (ssh -o BatchMode=yes leftraru true) y llave de GitHub sin frase de paso.
crontab -e:
  0 9,21 * * * cd ~/proyectos/fiu-microbiota-depresion && flock -n /tmp/fiu_diario.lock bash 04_scripts/2_shotgun/08_diario.sh >> 05_results/2_shotgun/1_salida_pipeline/diario.log 2>&1
