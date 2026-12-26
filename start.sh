#!/usr/bin/env bash
# L-VIDEO 启动脚本。默认读取当前目录，监听 0.0.0.0:18888。
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON:-python3}"
if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "未找到 ${PYTHON_BIN}，请先安装 Python 3.10 或更高版本。" >&2
  exit 1
fi

exec "${PYTHON_BIN}" server.py "$@"
