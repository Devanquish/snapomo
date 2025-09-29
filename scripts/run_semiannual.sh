#!/bin/bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"
PYTHON_BIN="python3"
if [[ -d "${VENV_DIR}" ]]; then
  PYTHON_BIN="${VENV_DIR}/bin/python"
fi

CONFIG_PATH="${CONFIG_PATH:-${ROOT_DIR}/config/example.yaml}"
OUT_ROOT="${OUT_ROOT:-${ROOT_DIR}/out}"
LOG_FILE="${LOG_FILE:-$HOME/Library/Logs/snapomo-autorecorder.log}"
mkdir -p "$(dirname "${LOG_FILE}")"

RUN_DATE="$(date +%Y-%m-%d)"

"${PYTHON_BIN}" -m snapomo.cli record-now \
  --config "${CONFIG_PATH}" \
  --out "${OUT_ROOT}/${RUN_DATE}" \
  --workers "${WORKERS:-1}" \
  --error-threshold "${ERROR_THRESHOLD:-0.3}" \
  ${DRY_RUN:+--dry-run} \
  ${WITH_WATERMARK:+--with-watermark} \
  ${VERBOSE:+--verbose} \
  >>"${LOG_FILE}" 2>&1
