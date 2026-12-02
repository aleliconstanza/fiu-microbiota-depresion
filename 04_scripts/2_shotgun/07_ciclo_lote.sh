#!/bin/bash
# 07 — [LEFTRARU] Ciclo de cada lote, en un solo comando:
#   detener sqm_pipeline → actualizar estado → recoger resumen liviano al repo → limpiar lo ya exportado
#   → armar el siguiente lote (N HC + N MDD + lo que siga en curso) → iniciar sqm_pipeline → commit y push
#
# <proyecto> = el proyecto del que se arma el lote NUEVO; estado, resumen y limpieza se hacen para todos.
# Uso (en Leftraru, desde la raíz del repo, DESPUÉS de exportar desde Ubuntu con 05_exportar_sqm.sh):
#   bash 04_scripts/2_shotgun/07_ciclo_lote.sh PRJNA762199
#   bash 04_scripts/2_shotgun/07_ciclo_lote.sh PRJNA762199 --n 3     # otro tamaño por grupo
set -euo pipefail
DS=${1:?Uso: 07_ciclo_lote.sh <proyecto> [--n N]}; shift
REPO=$(git rev-parse --show-toplevel); cd "$REPO"
SQM=$(python3 -c "import sys; sys.path.insert(0,'04_scripts/00_utils'); from fiu_utils import ruta; print(ruta('sqm_pipeline'))")
S=04_scripts/2_shotgun

echo "== 0. git pull"; git pull --ff-only || { echo "ERROR: git pull falló; resuélvelo antes de seguir"; exit 1; }

echo "== 1. Detener sqm_pipeline (no cancela trabajos ya enviados a Slurm)"
cd "$SQM"
touch PARAR PARAR_DESCARGA
parado() {  # el log dice "detenido"/"fin", o no se ha movido en 12 min (no estaba corriendo)
  local log=$1
  [[ ! -f $log ]] && return 0
  tail -n 1 "$log" | grep -qiE 'detenido|fin:' && return 0
  [[ $(( $(date +%s) - $(stat -c %Y "$log") )) -gt 720 ]] && return 0
  return 1
}
for i in $(seq 1 45); do
  if parado lanzador.log && parado descarga.log; then break; fi
  [[ $i -eq 45 ]] && { echo "ERROR: el pipeline no se detuvo en 15 min. Revisa: tail -n 3 lanzador.log descarga.log"; exit 1; }
  sleep 20
done
tmux kill-session -t descarga 2>/dev/null || true
tmux kill-session -t lanzador 2>/dev/null || true
echo "   detenido"
cd "$REPO"

DSS=$(python3 -c "import sys; sys.path.insert(0,'04_scripts/00_utils'); from sqm_utils import proyectos; print(' '.join(proyectos()))")
for d in $DSS; do
  echo "== 2. Estado ($d)";          python3 $S/03_estado_sqm.py "$d"
  echo "== 3. Resumen liviano ($d)"; python3 $S/04_recoger_sqm.py "$d"
done
echo "== 4. Limpiar exportadas"; python3 $S/06_limpiar_sqm.py --si
echo "== 5. Siguiente lote";    python3 $S/02_lote_sqm.py "$DS" "$@"

LISTA=$(cat "$SQM/listas/.ultimo_$DS" 2>/dev/null || true)
if [[ -z "$LISTA" ]] || ! grep -qv '^#' "$SQM/$LISTA"; then
  echo "Sin lista nueva: no se reinicia el pipeline."
else
  echo "== 6. Iniciar sqm_pipeline con $LISTA"
  cd "$SQM"; bash iniciar.sh "$LISTA"; cd "$REPO"
  echo "   nodo de login: $(hostname)  (tmux vive aquí)"
fi

echo "== 7. Commit y push"
git add -A 03_data $([ -d 05_results ] && echo 05_results)
if git diff --cached --quiet; then echo "   sin cambios"; else
  git commit -qm "2_shotgun: ciclo de lote $DS $(date +%F)" && git push -q && echo "   subido"; fi
