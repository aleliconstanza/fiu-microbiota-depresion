#!/bin/bash
# 05 — [UBUNTU] Copia desde Leftraru las muestras terminadas (out/<RUN>/LISTO) a la carpeta local,
# sin lecturas, BAM ni intermedios. Verifica la copia (checksum) y solo entonces marca la muestra
# como exportada en Leftraru (sqm_pipeline/exportados/<RUN>), lo que autoriza a 06_limpiar_sqm.py a borrarla.
#
# Uso (en Ubuntu, desde la raíz del repo, con la conexión maestra abierta: ssh leftraru):
#   bash 04_scripts/2_shotgun/05_exportar_sqm.sh --dry-run     # qué copiaría y cuánto pesa
#   bash 04_scripts/2_shotgun/05_exportar_sqm.sh
#
# Claves en 02_config/paths.ini (Ubuntu):
#   leftraru_host   = leftraru                                   alias de ~/.ssh/config
#   sqm_remoto      = /home/agalaz/microbiota_depresion/sqm/sqm_pipeline
#   salida_pipeline = 05_results/2_shotgun/1_salida_pipeline     (relativa al repo o absoluta)
# Destino: <salida_pipeline>/<proyecto>/<RUN>/ (el proyecto se busca en las tablas del repo: git pull antes).
set -euo pipefail

REPO=$(git rev-parse --show-toplevel)
INI=${PATHS_INI:-$REPO/02_config/paths.ini}
ini_get() {
  local v
  v=$(awk -F'=' -v k="$1" '/^[[:space:]]*[#;]/{next} {key=$1; gsub(/^[ \t]+|[ \t]+$/,"",key)} key==k {l=$0; sub(/^[^=]*=[ \t]*/,"",l); sub(/[ \t]+$/,"",l); print l; exit}' "$INI")
  [[ -n "$v" ]] || { echo "ERROR: falta '$1' en $INI" >&2; exit 1; }
  v=${v/#\~/$HOME}
  [[ "$v" = /* ]] && echo "$v" || echo "$REPO/$v"
}
HOST=$(awk -F'=' '/^[[:space:]]*leftraru_host/{gsub(/[ \t]/,"",$2); print $2}' "$INI")
[[ -n "$HOST" ]] || { echo "ERROR: falta 'leftraru_host' en $INI" >&2; exit 1; }
SQM_R=$(awk -F'=' '/^[[:space:]]*sqm_remoto/{sub(/^[^=]*=[ \t]*/,""); sub(/[ \t]+$/,""); print}' "$INI")
[[ -n "$SQM_R" ]] || { echo "ERROR: falta 'sqm_remoto' en $INI" >&2; exit 1; }
DEST=$(ini_get salida_pipeline)
DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1

# HOST=local permite probar sin Leftraru (rutas locales)
if [[ "$HOST" == "local" ]]; then remoto() { bash -c "$1"; }; ORIG="$SQM_R"
else remoto() { ssh "$HOST" "$1"; }; ORIG="$HOST:$SQM_R"; fi

EXCL=(--exclude '00_trimming/reads/' --exclude 'squeezemeta/data/raw_fastq/'
      --exclude 'squeezemeta/temp/' --exclude 'squeezemeta/intermediate/'
      --exclude '01_assembly/K*/' --exclude '01_assembly/tmp/' --exclude '01_assembly/misc/'
      --exclude '01_assembly/scaffolds*' --exclude '01_assembly/assembly_graph*'
      --exclude '01_assembly/contigs.fasta' --exclude '01_assembly/contigs.paths'
      --exclude '*.bam' --exclude '*.bai' --exclude '*.sam'
      --exclude '*.fastq' --exclude '*.fastq.gz' --exclude '*.fq' --exclude '*.fq.gz'
      --exclude '*.gfa' --exclude '*.fastg')

# Actualiza la tabla de estado (estado + exportado TRUE/FALSE/FALLO) en Leftraru, la sube a GitHub
# y la trae a este computador. La tabla se escribe solo en Leftraru (sin conflictos en Git).
RREPO=$(awk -F'=' '/^[[:space:]]*repo_remoto/{sub(/^[^=]*=[ \t]*/,""); sub(/[ \t]+$/,""); print}' "$INI")
actualizar_tabla() {
  [[ -n "$RREPO" ]] || { echo "AVISO: falta 'repo_remoto' en $INI; la tabla no se actualizó"; return 0; }
  echo "== Actualizando la tabla de estado (Leftraru → GitHub → este computador)"
  remoto "bash -lc 'cd \"$RREPO\" && git pull -q --ff-only && for p in \$(python3 -c \"import sys; sys.path.insert(0,\\\"04_scripts/00_utils\\\"); from sqm_utils import proyectos; print(\\\" \\\".join(proyectos()))\"); do python3 04_scripts/2_shotgun/03_estado_sqm.py \$p && python3 04_scripts/2_shotgun/04_recoger_sqm.py \$p >/dev/null; done && git add -A 03_data \$([ -d 05_results ] && echo 05_results) && { git diff --cached --quiet || git commit -qm \"2_shotgun: estado tras exportación \$(date +%F)\"; } && git push -q'" \
    || { echo "AVISO: no se pudo actualizar la tabla en Leftraru (la exportación sí quedó hecha)"; return 0; }
  if git -C "$REPO" pull -q --ff-only; then
    for t in "$REPO"/03_data/b_accessions/*/*_runs.tsv; do echo "   tabla local: ${t#$REPO/}"; done
  else echo "AVISO: git pull falló en este computador (¿cambios locales sin commit?). Revisa: git status"; fi
}

# Metadata local por proyecto (ENA exacta + columna exportado TRUE/FALSE/vacío), en <salida_pipeline>/<P>/
FALLIDAS=()
metadata_local() {
  local d p
  for d in "$DEST"/*/; do
    [[ -d $d ]] || continue; p=$(basename "$d"); [[ $p == sin_dataset ]] && continue
    python3 "$REPO/04_scripts/2_shotgun/05b_metadata_local.py" "$DEST" "$p" --fallo "${FALLIDAS[@]}" \
      || echo "AVISO: no se pudo actualizar la metadata local de $p"
  done
}

echo "Buscando muestras terminadas y no exportadas en $ORIG ..."
mapfile -t RUNS < <(remoto "cd '$SQM_R' && mkdir -p exportados && for d in out/*/; do r=\$(basename \"\$d\"); case \"\$r\" in *_humo) continue;; esac; [ -e \"out/\$r/LISTO\" ] && [ ! -e \"exportados/\$r\" ] && echo \"\$r\"; done; true")
if [[ ${#RUNS[@]} -eq 0 ]]; then echo "No hay muestras nuevas para exportar."; [[ "${1:-}" == "--dry-run" ]] || { metadata_local; actualizar_tabla; }; exit 0; fi
echo "Para exportar (${#RUNS[@]}): ${RUNS[*]}"
mkdir -p "$DEST"
echo "Espacio libre en destino: $(df -h --output=avail "$DEST" | tail -1 | tr -d ' ')"

if [[ $DRY -eq 1 ]]; then
  for r in "${RUNS[@]}"; do
    tam=$(rsync -a --dry-run --stats "${EXCL[@]}" "$ORIG/out/$r/" "$DEST/$r/" | awk -F': ' '/Total transferred file size/{print $2}')
    echo "  $r: $tam"
  done
  exit 0
fi

# proyecto de cada run, según las tablas del repo (hacer git pull antes)
dataset_de() {
  local t
  for t in "$REPO"/03_data/b_accessions/*/*_runs.tsv; do
    [[ -f $t ]] || continue
    awk -F'\t' -v r="$1" 'NR>1 && $2==r {found=1} END{exit !found}' "$t" && { basename "$(dirname "$t")"; return; }
  done
  echo "sin_dataset"
}

marcar_fallo() {  # run motivo -> marca en Leftraru (la tabla mostrará exportado=FALLO)
  remoto "mkdir -p '$SQM_R/exportados_fallidos' && printf '%s\t%s\n' \"\$(date '+%F %T')\" '$2' > '$SQM_R/exportados_fallidos/$1'" || true
}

ok=0; fallas=0
for r in "${RUNS[@]}"; do
  ds=$(dataset_de "$r"); D="$DEST/$ds"; mkdir -p "$D"
  echo "== $r ($ds)"
  if ! rsync -a --partial --info=progress2 "${EXCL[@]}" "$ORIG/out/$r/" "$D/$r/"; then
    echo "  ERROR: rsync falló para $r; NO se marca como exportada"; marcar_fallo "$r" "rsync falló (conexión o espacio)"; FALLIDAS+=("$r")
    fallas=$((fallas+1)); continue
  fi
  # verificación: una segunda pasada por checksum no debe encontrar diferencias
  dif=$(rsync -a --checksum --dry-run --itemize-changes "${EXCL[@]}" "$ORIG/out/$r/" "$D/$r/" | grep -v '^\.d' || true)
  if [[ -n "$dif" ]]; then
    echo "  ERROR: la copia de $r no coincide; NO se marca como exportada:"; echo "$dif" | head
    marcar_fallo "$r" "verificación por checksum: $(echo "$dif" | wc -l) archivos difieren"; FALLIDAS+=("$r")
    fallas=$((fallas+1)); continue
  fi
  n=$(find "$D/$r" -type f | wc -l); tam=$(du -sh "$D/$r" | cut -f1)
  printf 'fecha: %s\norigen: %s/out/%s\narchivos: %s\ntamano: %s\nverificado: checksum rsync\n' \
    "$(date '+%F %T')" "$ORIG" "$r" "$n" "$tam" > "$D/$r/EXPORT_OK.txt"
  remoto "printf '%s\t%s archivos\t%s\t%s\n' \"\$(date '+%F %T')\" '$n' '$tam' '$D/$r' > '$SQM_R/exportados/$r' && rm -f '$SQM_R/exportados_fallidos/$r'"
  echo "  OK: $n archivos, $tam"; ok=$((ok+1))
done
echo
echo "Exportadas y verificadas: $ok de ${#RUNS[@]}  (fallidas: $fallas)  →  $DEST"
metadata_local
actualizar_tabla
echo "Siguiente en Leftraru: python3 04_scripts/2_shotgun/06_limpiar_sqm.py --si  (libera la cuota)"
