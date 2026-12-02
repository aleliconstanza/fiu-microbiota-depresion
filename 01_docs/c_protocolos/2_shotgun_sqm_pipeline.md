# Protocolo — Procesamiento shotgun con sqm_pipeline

Guía del pipeline: doc "sqm_pipeline — guía de uso para el proyecto FIU".
Todo se identifica con el **ID del proyecto** en ENA/SRA (PRJNA…, PRJEB…). Es lo único que cambia entre datasets.
Leftraru procesa; Ubuntu guarda la copia definitiva (fuera de Git). La tabla de estado se edita solo en Leftraru.

## Configuración (una vez por equipo)
paths.ini en Leftraru:  sqm_pipeline = ~/microbiota_depresion/sqm/sqm_pipeline
paths.ini en Ubuntu:    leftraru_host = leftraru
                        sqm_remoto = /home/agalaz/microbiota_depresion/sqm/sqm_pipeline
                        salida_pipeline = 05_results/2_shotgun/1_salida_pipeline
                        repo_remoto = /home/agalaz/microbiota_depresion/fiu-microbiota-depresion
~/.ssh/config en Ubuntu: Host leftraru (HostName leftraru.nlhpc.cl, Port 4603, ControlMaster auto, ControlPersist 8h)

## Archivos que se generan con el ID (P)
| Archivo | Lo crea |
|---|---|
| 03_data/b_accessions/P/runs.txt | 01 (primera vez, desde ENA; editable) |
| 03_data/a_metadata/a_raw/P/ena_run/, ena_sample/ | 01 |
| 03_data/b_accessions/P/P_runs.tsv (grupo + estado) | 01, 02, 03 |
| 03_data/b_accessions/P/lotes/lote_NN.txt | 02 |
| <sqm_pipeline>/listas/P_lote_NN.txt | 02 |
| 05_results/2_shotgun/1_salida_pipeline/P/<RUN>/ (fuera de Git) | 05 |
| 05_results/2_shotgun/<fecha>_P_sqm/ (resumen liviano, en Git) | 04 |

Grupo HC/MDD: se detecta solo con la fila "default" de 02_config/descarga.tsv.
Si no se detecta: agregar una fila con el ID (columna y patrones propios) o crear
03_data/a_metadata/b_curated/P_grupos.tsv (id<TAB>grupo; id = run, muestra o alias).

## Proyecto nuevo
[Leftraru]
    P=PRJNA762199
    cd ~/microbiota_depresion/fiu-microbiota-depresion && git pull
    python3 04_scripts/0_comun/01_metadata.py $P                  # revisar HC / MDD / NA
    python3 04_scripts/2_shotgun/02_lote_sqm.py $P --n 40 --dry-run
    bash 04_scripts/2_shotgun/07_ciclo_lote.sh $P --n 40          # detiene, arma la lista, lanza, commit

--n 40 toma hasta 40 por grupo (todo el proyecto), intercalando HC y MDD.
Lo que siga en curso de otros proyectos se mantiene en la lista.

## Mantenimiento diario (sin detener el pipeline)
Manual: 1) [Ubuntu] ssh leftraru  2) [Ubuntu] git pull; 05_exportar_sqm.sh --dry-run; 05_exportar_sqm.sh
        3) [Leftraru] 03 y 04 por proyecto; 06_limpiar_sqm.py; 06_limpiar_sqm.py --si; commit/push  4) [Ubuntu] git pull
Automático: 08_diario.sh hace 2–4 (requiere llave SSH aceptada por NLHPC). crontab -e:
  0 9,21 * * * cd ~/proyectos/fiu-microbiota-depresion && flock -n /tmp/fiu_diario.lock bash 04_scripts/2_shotgun/08_diario.sh >> 05_results/2_shotgun/1_salida_pipeline/diario.log 2>&1

Espacio: [Leftraru] /usr/lpp/mmfs/bin/mmlsquota -u $USER --block-size auto gpfs   [Ubuntu] df -h ~

Estados: pendiente → enviado → descargado → ensamblado → listo → exportado  (o revisar).
Muestras "revisar" quedan en out/ y no se exportan ni se borran: revisar el motivo a mano.
