#!/usr/bin/env bash
# =============================================================================
# 01_descargar.sh — Descarga metadata y lecturas crudas del dataset 16S
# Proyecto FIU "Vida Saludable" (ANID FIUF-137139)
#
# Uso:
#   bash 04_scripts/1_16S/01_descargar.sh [DATASET_ID]
#
# Requiere: sra-tools (prefetch, fasterq-dump), entrez-direct (esearch, efetch)
# =============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PATHS_INI="${REPO_ROOT}/02_config/paths.ini"
DATASETS_TSV="${REPO_ROOT}/02_config/datasets.tsv"

if [[ ! -f "${PATHS_INI}" ]]; then
    echo "ERROR: No se encuentra ${PATHS_INI}"
    exit 1
fi

raw_reads=$(python3 -c "import configparser; c=configparser.ConfigParser(); c.read('${PATHS_INI}'); print(c.get('data','raw_reads',fallback=''))")

if [[ -z "${raw_reads}" ]]; then
    raw_reads="${REPO_ROOT}/03_data/raw_reads"
fi

DATASET_ID="${1:-tunez_16s}"

if ! grep -q "^${DATASET_ID}" "${DATASETS_TSV}" 2>/dev/null; then
    echo "ERROR: Dataset '${DATASET_ID}' no encontrado en ${DATASETS_TSV}"
    awk 'NR>1 {print "  " $1}' "${DATASETS_TSV}"
    exit 1
fi

BIOPROJECT=$(awk -F'\t' -v id="${DATASET_ID}" '$1==id {print $2}' "${DATASETS_TSV}")
REGION=$(awk     -F'\t' -v id="${DATASET_ID}" '$1==id {print $3}' "${DATASETS_TSV}")
PLATFORM=$(awk   -F'\t' -v id="${DATASET_ID}" '$1==id {print $4}' "${DATASETS_TSV}")

echo "=============================================="
echo "Dataset   : ${DATASET_ID}"
echo "BioProject: ${BIOPROJECT}"
echo "Región    : ${REGION}  |  Plataforma: ${PLATFORM}"
echo "Raw reads → ${raw_reads}"
echo "=============================================="

METADATA_RAW="${REPO_ROOT}/03_data/a_metadata/a_raw"
ACCESSIONS_DIR="${REPO_ROOT}/03_data/b_accessions"
OUT_READS="${raw_reads}/${DATASET_ID}"

mkdir -p "${METADATA_RAW}" "${ACCESSIONS_DIR}" "${OUT_READS}"

echo ""
echo ">>> Descargando metadata de ${BIOPROJECT} desde NCBI SRA..."

METADATA_FILE="${METADATA_RAW}/${DATASET_ID}_SraRunTable.txt"
ACCESSIONS_FILE="${ACCESSIONS_DIR}/${DATASET_ID}_accessions.txt"

if [[ -f "${METADATA_FILE}" ]]; then
    echo "    Metadata ya existe: ${METADATA_FILE} (omitiendo descarga)"
else
    esearch -db sra -query "${BIOPROJECT}" \
        | efetch -format runinfo \
        > "${METADATA_FILE}"
    echo "    Metadata guardada en: ${METADATA_FILE}"
fi

awk -F',' 'NR>1 && $1~/^SRR/ {print $1}' "${METADATA_FILE}" > "${ACCESSIONS_FILE}"
N_RUNS=$(wc -l < "${ACCESSIONS_FILE}")
echo "    Runs encontrados: ${N_RUNS}"

if [[ "${N_RUNS}" -eq 0 ]]; then
    echo "ERROR: No se encontraron accessions SRR."
    exit 1
fi

echo ""
echo ">>> Descargando lecturas crudas..."
echo "    Destino: ${OUT_READS}"
echo ""

PREFETCH_DIR="${OUT_READS}/prefetch_cache"
mkdir -p "${PREFETCH_DIR}"
FAILED=()

while IFS= read -r SRR; do
    FASTQ_R1="${OUT_READS}/${SRR}_1.fastq.gz"
    FASTQ_R2="${OUT_READS}/${SRR}_2.fastq.gz"

    if [[ -f "${FASTQ_R1}" && -f "${FASTQ_R2}" ]]; then
        echo "    [skip] ${SRR} ya descargado"
        continue
    fi

    echo "    [↓] ${SRR}..."

    if ! prefetch --output-directory "${PREFETCH_DIR}" "${SRR}" 2>/dev/null; then
        echo "    [ERROR] prefetch falló para ${SRR}"
        FAILED+=("${SRR}")
        continue
    fi

    if fasterq-dump \
            --outdir "${OUT_READS}" \
            --temp "${PREFETCH_DIR}" \
            --threads 4 \
            --split-files \
            "${PREFETCH_DIR}/${SRR}/${SRR}.sra" 2>/dev/null; then
        gzip -f "${OUT_READS}/${SRR}_1.fastq" "${OUT_READS}/${SRR}_2.fastq"
        echo "    [ok] ${SRR}"
    else
        echo "    [ERROR] fasterq-dump falló para ${SRR}"
        FAILED+=("${SRR}")
    fi

done < "${ACCESSIONS_FILE}"

N_OK=$(find "${OUT_READS}" -name "*_1.fastq.gz" | wc -l)
echo ""
echo "=============================================="
echo "Descarga completada"
echo "  Runs esperados   : ${N_RUNS}"
echo "  Pares descargados: ${N_OK}"

if [[ ${#FAILED[@]} -gt 0 ]]; then
    echo "  FALLIDOS (${#FAILED[@]}): ${FAILED[*]}"
    exit 1
else
    echo "  Estado: OK ✓"
fi
echo "=============================================="

echo ""
echo ">>> Verificando integridad (tamaño mínimo 1 MB)..."
BAD=()
while IFS= read -r SRR; do
    for f in "${OUT_READS}/${SRR}_1.fastq.gz" "${OUT_READS}/${SRR}_2.fastq.gz"; do
        SIZE=$(stat -c%s "${f}" 2>/dev/null || echo 0)
        if [[ "${SIZE}" -lt 1048576 ]]; then BAD+=("${f}"); fi
    done
done < "${ACCESSIONS_FILE}"

if [[ ${#BAD[@]} -gt 0 ]]; then
    echo "ADVERTENCIA: Archivos sospechosamente pequeños:"
    printf '    %s\n' "${BAD[@]}"
else
    echo "    Todos los archivos superan 1 MB ✓"
fi

echo ""
echo "Listo. Próximo paso: bash 04_scripts/1_16S/02_qc.sh ${DATASET_ID}"
