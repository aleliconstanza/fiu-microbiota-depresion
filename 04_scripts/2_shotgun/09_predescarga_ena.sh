#!/bin/bash
# 09 — [LEFTRARU, nodo de login, dentro de tmux] Pre-descarga de lecturas desde ENA para sqm_pipeline.
#
# Reemplaza SOLO la descarga de sqm_pipeline (descargar.sh), que usa HTTPS: si el servidor de ENA rechaza
# HTTPS o corta las transferencias, este script baja por HTTP (o FTP si HTTP falla) con aria2c, varias
# conexiones y reanudación, y verifica el MD5 publicado por ENA. Deja en reads/ exactamente lo que deja
# descargar.sh (RUN_1.fastq.gz, RUN_2.fastq.gz, RUN.ena, RUN.bytes y al final RUN.done), así que el lanzador
# procesa la muestra igual que siempre. No modifica ningún script del pipeline.
#
# Antes de usarlo: detener la descarga del pipeline (touch PARAR_DESCARGA) para que no bajen lo mismo.
#
# Uso:
#   conda activate descarga            # entorno con aria2
#   tmux new -s predescarga
#   bash 04_scripts/2_shotgun/09_predescarga_ena.sh            # sigue el orden de lista_muestras.txt
#   (Ctrl+B y luego D para dejarlo corriendo; detener: touch <sqm_pipeline>/PARAR_PREDESCARGA)
#
# Variables opcionales: ADELANTE=3 (muestras descargadas esperando proceso, como máximo),
#                       MARGEN_GB=40 (cuota que siempre queda libre), CONEX=8 (conexiones por archivo)
set -uo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd)
SQM=$(python3 -c "import sys; sys.path.insert(0,'$REPO/04_scripts/00_utils'); from fiu_utils import ruta; print(ruta('sqm_pipeline'))")
ADELANTE=${ADELANTE:-3}; MARGEN_GB=${MARGEN_GB:-40}; CONEX=${CONEX:-8}
cd "$SQM" || exit 1
LOG=$SQM/predescarga.log
log() { echo "$(date +%F_%T) $*" | tee -a "$LOG"; }
command -v aria2c >/dev/null || { echo "ERROR: falta aria2c (conda activate descarga)"; exit 1; }

libre_gb() {  # cuota libre en GB (mmlsquota en Leftraru; df en otro lado)
  local q=/usr/lpp/mmfs/bin/mmlsquota
  if [[ -x $q ]]; then $q -u "$USER" --block-size 1G gpfs 2>/dev/null | awk 'NR==3{print $5-$4}'
  else df -BG --output=avail . | tail -1 | tr -dc 0-9; fi
}
en_espera() {  # descargadas con lecturas presentes que el pipeline aún no empezó (sin out/RUN)
  local n=0 f r     # (las exportadas y limpiadas conservan .done pero ya no tienen lecturas: no cuentan)
  for f in reads/*.done; do
    [[ -e $f ]] || continue; r=$(basename "$f" .done)
    [[ -d out/$r ]] && continue
    [[ -e reads/${r}_1.fastq.gz ]] || continue
    n=$((n+1))
  done
  echo $n
}
activa() {  # otro proceso escribiendo esta muestra en los últimos 15 min
  find reads -maxdepth 1 -name "$1_*" -mmin -15 2>/dev/null | grep -q .
}
bajar() {  # url_sin_esquema md5 bytes -> 0 ok
  local u=$1 md5=$2 bytes=$3 dest="reads/$(basename "$1")" esq intento
  for intento in 1 2 3; do
    for esq in http ftp; do
      aria2c -q -c -x "$CONEX" -s "$CONEX" --file-allocation=none --auto-file-renaming=false \
        --allow-overwrite=true --max-tries=10 --retry-wait=30 --timeout=60 --connect-timeout=30 \
        -d reads -o "$(basename "$u")" "$esq://$u" && break
    done
    if [[ "$(stat -c %s "$dest" 2>/dev/null)" == "$bytes" ]] && [[ "$(md5sum "$dest" | cut -d' ' -f1)" == "$md5" ]]; then
      rm -f "$dest.aria2"; return 0
    fi
    log "  $(basename "$u"): intento $intento falló (tamaño o md5); se borra y se reintenta"
    rm -f "$dest" "$dest.aria2"
  done
  return 1
}

[[ -f lista_muestras.txt ]] || { echo "ERROR: no existe $SQM/lista_muestras.txt (corre iniciar.sh primero)"; exit 1; }
[[ -e PARAR_PREDESCARGA ]] && { rm -f PARAR_PREDESCARGA; log "se quitó un PARAR_PREDESCARGA antiguo"; }
log "inicio: ADELANTE=$ADELANTE MARGEN_GB=$MARGEN_GB CONEX=$CONEX (en espera ahora: $(en_espera))"
while :; do
  pendientes=0
  for run in $(grep -v '^#' lista_muestras.txt | awk 'NF{print $1}'); do
    [[ -e PARAR_PREDESCARGA ]] && { log "detenido por archivo PARAR_PREDESCARGA"; exit 0; }
    [[ -e reads/$run.done || -d out/$run ]] && continue
    pendientes=$((pendientes+1))
    if activa "$run"; then continue; fi
    while (( $(en_espera) >= ADELANTE )); do [[ -e PARAR_PREDESCARGA ]] && break; sleep 120; done
    [[ -e PARAR_PREDESCARGA ]] && { log "detenido por archivo PARAR_PREDESCARGA"; exit 0; }
    info=$(curl -s --max-time 60 "https://www.ebi.ac.uk/ena/portal/api/filereport?accession=$run&result=read_run&fields=fastq_ftp,fastq_md5,fastq_bytes&format=tsv" | awk -F'\t' 'NR==2')
    [[ -n "$info" ]] || { log "$run: ENA no responde; se reintenta en la próxima vuelta"; continue; }
    paste <(echo "$info" | cut -f2 | tr ';' '\n') <(echo "$info" | cut -f3 | tr ';' '\n') <(echo "$info" | cut -f4 | tr ';' '\n') \
      | awk -v r="$run" '$1 ~ ("/" r "_[12][.]fastq[.]gz$")' | sort > "reads/$run.ena.tmp"
    [[ $(wc -l < "reads/$run.ena.tmp") -eq 2 ]] || { log "$run: ENA no entrega 2 archivos; se omite"; rm -f "reads/$run.ena.tmp"; continue; }
    total=$(awk '{s+=$3} END{print s}' "reads/$run.ena.tmp")
    while (( $(libre_gb) - total/1000000000 < MARGEN_GB )); do log "$run: espera por cuota (libre $(libre_gb) GB)"; sleep 600; done
    log "$run: bajando $((total/1000000000)) GB"
    ok=1
    while read -r u md5 bytes; do bajar "$u" "$md5" "$bytes" || ok=0; done < "reads/$run.ena.tmp"
    if (( ok )); then
      awk '{print "https://" $1, $2, $3}' "reads/$run.ena.tmp" > "reads/$run.ena"   # mismo formato que descargar.sh
      echo "$total" > "reads/$run.bytes"
      touch "reads/$run.done"; log "$run: OK (md5 correcto)"
    else
      log "$run: NO se pudo bajar tras 3 intentos; queda para la próxima vuelta"
    fi
    rm -f "reads/$run.ena.tmp"
  done
  (( pendientes == 0 )) && { log "fin: todas las muestras de la lista están descargadas o en proceso"; exit 0; }
  sleep 300
done
