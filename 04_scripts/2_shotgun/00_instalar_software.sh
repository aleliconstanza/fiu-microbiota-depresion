#!/usr/bin/env bash
# =============================================================================
# 00 · Instalar el software de la línea shotgun read-based (FIU, Eje 1)
#
# Instala y deja registradas las versiones exactas de:
#   Sistema (apt)   : build-essential git curl wget aria2 pigz tmux unzip ca-certificates
#   Miniforge       : ~/miniforge3 (si no existe)
#   fiu_nextflow    : Nextflow 25.04.8 + OpenJDK 17 + nf-core tools
#   fiu_tools       : fastp, bowtie2, samtools, sylph, fastqc, multiqc, seqtk, aria2, pigz,
#                     sra-tools, entrez-direct
#   fiu_humann      : HUMAnN 3.9 + MetaPhlAn 4.1.1 (versiones emparejadas)
#   fiu_diamond     : DIAMOND 2.0.15 aparte (su libzlib antigua choca con MetaPhlAn/R); HUMAnN lo usa con
#                     --diamond ~/miniforge3/envs/fiu_diamond/bin
#   nf-core/taxprofiler 2.0.1 (descarga del pipeline; sus herramientas vienen en contenedores Docker)
#   Docker Engine   : solo con --docker (en WSL requiere systemd=true en /etc/wsl.conf)
#
# NO descarga bases de datos (T2T-CHM13, MetaPhlAn, ChocoPhlAn/UniRef, sylph GTDB): eso es otro paso.
#
# Registro de versiones (va a Git):
#   02_config/envs/<env>.yml                    especificación (lo que se pidió)
#   02_config/envs/<env>.lock.txt               conda list --explicit --md5 (reproducción exacta)
#   02_config/envs/versiones_software.tsv       herramienta · versión · entorno · fecha (estado actual)
#   02_config/envs/registro_instalacion.tsv     una fila por cada corrida de este script (acumulativo)
#
# Uso (WSL/Ubuntu, desde la raíz del repo):
#   bash 04_scripts/2_shotgun/00_instalar_software.sh              # todo menos Docker
#   bash 04_scripts/2_shotgun/00_instalar_software.sh --docker     # además instala Docker Engine
#   bash 04_scripts/2_shotgun/00_instalar_software.sh --prueba     # además corre taxprofiler -profile test,docker
#   bash 04_scripts/2_shotgun/00_instalar_software.sh --sin-apt    # sin sudo (si apt ya está listo)
#   bash 04_scripts/2_shotgun/00_instalar_software.sh --solo-versiones   # solo vuelve a registrar versiones
# Se puede correr varias veces: lo que ya está instalado se salta o se actualiza.
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENVS="$ROOT/02_config/envs"
CONDA_DIR="${CONDA_DIR:-$HOME/miniforge3}"
TAXPROFILER_VER="2.0.1"
HOY="$(date +%F)"

HACER_APT=1; HACER_DOCKER=0; HACER_PRUEBA=0; SOLO_VERSIONES=0
for a in "$@"; do
  case "$a" in
    --docker) HACER_DOCKER=1 ;;
    --prueba) HACER_PRUEBA=1 ;;
    --sin-apt) HACER_APT=0 ;;
    --solo-versiones) SOLO_VERSIONES=1 ;;
    -h|--help) sed -n '2,31p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $a"; exit 1 ;;
  esac
done

paso() { printf '\n\033[1;36m== %s ==\033[0m\n' "$*"; }
ok()   { printf '   \033[32m✔\033[0m %s\n' "$*"; }
ojo()  { printf '   \033[33m⚠\033[0m %s\n' "$*"; }

# ---------------------------------------------------------------- 0. chequeos
paso "0. Chequeos del equipo"
[[ "$(uname -s)" == "Linux" ]] || { echo "Este script es para Linux/WSL."; exit 1; }
[[ "$(uname -m)" == "x86_64" ]] || ojo "Arquitectura $(uname -m): los paquetes bioconda están pensados para x86_64."
if grep -qi microsoft /proc/version 2>/dev/null; then
  ok "WSL detectado"
  [[ "$ROOT" == /mnt/* ]] && ojo "El repo está en $ROOT (disco de Windows). Muévelo al sistema Linux (~/proyectos) para que sea rápido."
  [[ "$(ps -p 1 -o comm= 2>/dev/null)" == "systemd" ]] || ojo "systemd no está activo (necesario para Docker en WSL): agrega [boot] systemd=true en /etc/wsl.conf y corre 'wsl --shutdown' en Windows."
fi
RAM_GB=$(awk '/MemTotal/{printf "%d", $2/1024/1024}' /proc/meminfo)
ok "RAM visible: ${RAM_GB} GB · núcleos: $(nproc)"
(( RAM_GB < 48 )) && ojo "HUMAnN/MetaPhlAn con BD completas necesitan ~32–48 GB; revisa memory= en .wslconfig."
mkdir -p "$ENVS"

if (( SOLO_VERSIONES == 0 )); then
# ---------------------------------------------------------------- 1. apt
if (( HACER_APT )); then
  paso "1. Paquetes del sistema (apt, pide sudo)"
  sudo apt-get update -qq
  sudo apt-get install -y -qq build-essential git curl wget aria2 pigz tmux unzip ca-certificates gnupg >/dev/null
  ok "apt listo"
else
  paso "1. apt omitido (--sin-apt)"
fi

# ---------------------------------------------------------------- 2. Miniforge
paso "2. Miniforge (conda/mamba)"
if [[ ! -x "$CONDA_DIR/bin/conda" ]]; then
  inst="$(mktemp -d)/Miniforge3.sh"
  curl -fsSL -o "$inst" "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh"
  bash "$inst" -b -p "$CONDA_DIR"
  rm -f "$inst"
  "$CONDA_DIR/bin/conda" init bash >/dev/null
  ok "Miniforge instalado en $CONDA_DIR (abre una terminal nueva para que 'conda' quede en el PATH)"
else
  ok "Miniforge ya está en $CONDA_DIR"
fi
fi  # SOLO_VERSIONES

# shellcheck disable=SC1091
set +u; source "$CONDA_DIR/etc/profile.d/conda.sh"; set -u
MAMBA="$CONDA_DIR/bin/mamba"; [[ -x "$MAMBA" ]] || MAMBA="$CONDA_DIR/bin/conda"
conda config --set channel_priority strict >/dev/null

# ---------------------------------------------------------------- 3. especificaciones de entornos
escribir_yml() {  # no pisa un .yml existente: si el equipo lo editó, se respeta
  local nombre="$1"; shift
  if [[ -f "$ENVS/$nombre.yml" ]]; then ok "$nombre.yml ya existe (se usa tal cual)"; return; fi
  printf '%s\n' "$@" > "$ENVS/$nombre.yml"; ok "creado 02_config/envs/$nombre.yml"
}

if (( SOLO_VERSIONES == 0 )); then
paso "3. Especificación de entornos (02_config/envs/)"
escribir_yml fiu_nextflow \
  "name: fiu_nextflow" "channels: [conda-forge, bioconda]" "dependencies:" \
  "  - nextflow=25.04.8" "  - openjdk=17" "  - nf-core" "  - git"
escribir_yml fiu_tools \
  "name: fiu_tools" "channels: [conda-forge, bioconda]" "dependencies:" \
  "  - python=3.12" "  - fastp" "  - bowtie2" "  - samtools" "  - sylph" "  - fastqc" "  - multiqc" \
  "  - seqtk" "  - aria2" "  - pigz" "  - sra-tools" "  - entrez-direct"
escribir_yml fiu_humann \
  "name: fiu_humann" "channels: [conda-forge, bioconda]" "dependencies:" \
  "  - python=3.12" "  - humann=3.9" "  - metaphlan=4.1.1" "  - bowtie2" "  - samtools"
escribir_yml fiu_diamond \
  "name: fiu_diamond" "channels: [conda-forge, bioconda]" "dependencies:" \
  "  - diamond=2.0.15"

# ---------------------------------------------------------------- 4. crear/actualizar entornos
paso "4. Entornos conda (puede tardar 10–30 min la primera vez)"
for env in fiu_nextflow fiu_tools fiu_humann fiu_diamond; do
  if conda env list | awk '{print $1}' | grep -qx "$env"; then
    echo "   actualizando $env…"
    "$MAMBA" env update -n "$env" -f "$ENVS/$env.yml" --prune -q || { echo "   ✘ falló $env: corre sin -q para ver el detalle: $MAMBA env update -n $env -f $ENVS/$env.yml"; exit 1; }
  else
    echo "   creando $env…"
    "$MAMBA" env create -f "$ENVS/$env.yml" -q || { echo "   ✘ falló $env: corre sin -q para ver el detalle: $MAMBA env create -f $ENVS/$env.yml"; exit 1; }
  fi
  ok "$env"
done

# ---------------------------------------------------------------- 5. Docker
paso "5. Docker"
if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
  ok "Docker funcionando ($(docker --version))"
elif (( HACER_DOCKER )); then
  echo "   instalando Docker Engine (repositorio oficial de Docker para Ubuntu)…"
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -qq
  sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin >/dev/null
  sudo systemctl enable --now docker || ojo "No pude iniciar el servicio (¿systemd activo en WSL?)"
  sudo usermod -aG docker "$USER"
  ok "Docker instalado. Cierra la sesión (en WSL: 'wsl --shutdown' desde Windows) para usarlo sin sudo."
else
  ojo "Docker no está disponible. Taxprofiler lo necesita: vuelve a correr con --docker."
fi

# ---------------------------------------------------------------- 6. nf-core/taxprofiler
paso "6. nf-core/taxprofiler $TAXPROFILER_VER"
set +u; conda activate fiu_nextflow; set -u
export NXF_HOME="${NXF_HOME:-$HOME/.nextflow}"
if nextflow pull nf-core/taxprofiler -r "$TAXPROFILER_VER"; then
  ok "pipeline descargado en $NXF_HOME/assets/nf-core/taxprofiler"
else
  echo "   ✘ no se pudo descargar nf-core/taxprofiler $TAXPROFILER_VER"; exit 1
fi
if (( HACER_PRUEBA )); then
  if docker info >/dev/null 2>&1; then
    PRUEBA="$(mktemp -d)"
    echo "   prueba con datos mínimos de nf-core (en $PRUEBA; baja contenedores, ~10–20 min)…"
    (cd "$PRUEBA" && nextflow run nf-core/taxprofiler -r "$TAXPROFILER_VER" -profile test,docker --outdir "$PRUEBA/out") \
      && ok "taxprofiler -profile test terminó bien (borra $PRUEBA si quieres)" \
      || ojo "La prueba falló; revisa $PRUEBA/.nextflow.log"
  else
    ojo "Prueba omitida: Docker no responde."
  fi
fi
set +u; conda deactivate; set -u
fi  # SOLO_VERSIONES

# ---------------------------------------------------------------- 7. registro de versiones
paso "7. Registro de versiones (02_config/envs/)"
for env in fiu_nextflow fiu_tools fiu_humann fiu_diamond; do
  if conda env list | awk '{print $1}' | grep -qx "$env"; then
    conda list -n "$env" --explicit --md5 > "$ENVS/$env.lock.txt"
    ok "$env.lock.txt"
  fi
done

pkg() {  # entorno, paquete conda -> versión exacta instalada (desde conda list)
  local env="$1" p="$2" v
  v="$(conda list -n "$env" --json 2>/dev/null | python3 -c "import json,sys; d=[x for x in json.load(sys.stdin) if x['name']=='$p']; print(d[0]['version'] if d else '')" 2>/dev/null || true)"
  printf '%s\t%s\t%s\t%s\n' "$p" "${v:-NO_ENCONTRADO}" "$env" "$HOY"
}
{
  printf 'herramienta\tversion\tentorno\tfecha\n'
  pkg fiu_nextflow nextflow
  pkg fiu_nextflow openjdk
  pkg fiu_nextflow nf-core
  if [[ -d "${NXF_HOME:-$HOME/.nextflow}/assets/nf-core/taxprofiler" ]]; then
    printf 'nf-core/taxprofiler\t%s\tfiu_nextflow (-r)\t%s\n' "$TAXPROFILER_VER" "$HOY"
  else
    printf 'nf-core/taxprofiler\tNO_DESCARGADO\tfiu_nextflow (-r)\t%s\n' "$HOY"
  fi
  for p in fastp bowtie2 samtools sylph fastqc multiqc seqtk aria2 pigz sra-tools entrez-direct; do pkg fiu_tools "$p"; done
  for p in humann metaphlan bowtie2 python; do pkg fiu_humann "$p"; done
  pkg fiu_diamond diamond
  if command -v docker >/dev/null; then
    printf 'docker\t%s\tsistema\t%s\n' "$(docker --version | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+' | head -1)" "$HOY"
  fi
} > "$ENVS/versiones_software.tsv"
column -t -s $'\t' "$ENVS/versiones_software.tsv" 2>/dev/null || cat "$ENVS/versiones_software.tsv"

# registro acumulativo (solo se agregan filas): cuándo se instaló/actualizó y con qué commit
REG="$ENVS/registro_instalacion.tsv"
[[ -f "$REG" ]] || printf 'fecha_hora\taccion\tentornos\tmd5_versiones\tcommit\tequipo\n' > "$REG"
ACCION="instalacion"; (( SOLO_VERSIONES )) && ACCION="solo_versiones"
COMMIT="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo sin_git)"
printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date --iso-8601=seconds)" "$ACCION" "fiu_nextflow,fiu_tools,fiu_humann,fiu_diamond" \
  "$(md5sum "$ENVS/versiones_software.tsv" | cut -d' ' -f1)" "$COMMIT" "$(hostname)" >> "$REG"
ok "registro_instalacion.tsv actualizado"

paso "Listo"
echo "   Sube a Git: git add 02_config/envs && git commit -m \"2_shotgun: entornos read-based y versiones\""
echo "   Uso: conda activate fiu_tools | fiu_humann | fiu_nextflow  (HUMAnN: --diamond $CONDA_DIR/envs/fiu_diamond/bin)"
