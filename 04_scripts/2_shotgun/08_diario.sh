#!/bin/bash
# 08 — [UBUNTU, automático con cron] Mantenimiento diario sin detener el pipeline:
#   1. git pull (Ubuntu)
#   2. exporta a Ubuntu las muestras terminadas y verificadas (05_exportar_sqm.sh)
#   3. en Leftraru: estado + resumen liviano de todos los proyectos, borra lo ya exportado
#      (libera cuota: el pipeline sigue solo), commit y push
#   4. git pull (Ubuntu)
#
# Requiere entrar a Leftraru SIN escribir contraseña (llave SSH aceptada por NLHPC) y que la llave
# de GitHub de Ubuntu no tenga frase de paso. Prueba: ssh -o BatchMode=yes leftraru true && echo OK
#
# Clave extra en 02_config/paths.ini (Ubuntu):
#   repo_remoto = /home/agalaz/microbiota_depresion/fiu-microbiota-depresion
#
# Manual:  bash 04_scripts/2_shotgun/08_diario.sh
# Cron:    ver 01_docs/c_protocolos/2_shotgun_sqm_pipeline.md
set -euo pipefail
REPO=$(cd "$(dirname "$0")/../.." && pwd); cd "$REPO"
INI=$REPO/02_config/paths.ini
get() { awk -F'=' -v k="$1" '/^[[:space:]]*[#;]/{next} {key=$1; gsub(/^[ \t]+|[ \t]+$/,"",key)} key==k {l=$0; sub(/^[^=]*=[ \t]*/,"",l); sub(/[ \t]+$/,"",l); print l; exit}' "$INI"; }
HOST=$(get leftraru_host); RREPO=$(get repo_remoto)
[[ -n "$HOST" && -n "$RREPO" ]] || { echo "ERROR: faltan leftraru_host o repo_remoto en $INI"; exit 1; }

echo "=================== $(date '+%F %T') ==================="
ssh -o BatchMode=yes -o ConnectTimeout=30 "$HOST" true \
  || { echo "ERROR: no se pudo entrar a $HOST sin contraseña. Exportar a mano (05) cuando se pueda."; exit 1; }

echo "== 1. git pull (Ubuntu)"; git pull --ff-only -q
echo "== 2. Exportar";          bash 04_scripts/2_shotgun/05_exportar_sqm.sh 2>&1 | grep -vE '^ +[0-9]' || true

echo "== 3. Leftraru: estado, resumen, limpieza, commit"
ssh -o BatchMode=yes "$HOST" "bash -lc '
  set -e; cd \"$RREPO\"; git pull --ff-only -q
  for d in \$(python3 -c \"import sys; sys.path.insert(0,\\\"04_scripts/00_utils\\\"); from sqm_utils import proyectos; print(\\\" \\\".join(proyectos()))\"); do
    python3 04_scripts/2_shotgun/03_estado_sqm.py \$d
    python3 04_scripts/2_shotgun/04_recoger_sqm.py \$d
  done
  python3 04_scripts/2_shotgun/06_limpiar_sqm.py --si
  /usr/lpp/mmfs/bin/mmlsquota -u \$USER --block-size auto gpfs 2>/dev/null | tail -n 1 || true
  git add -A 03_data \$([ -d 05_results ] && echo 05_results)
  if git diff --cached --quiet; then echo \"   sin cambios\"; else git commit -qm \"2_shotgun: exportación diaria \$(date +%F)\" && git push -q && echo \"   subido\"; fi
'"

echo "== 4. git pull (Ubuntu)"; git pull --ff-only -q
echo "== listo $(date '+%T')"
