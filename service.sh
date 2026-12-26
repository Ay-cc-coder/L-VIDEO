#!/usr/bin/env bash
# L-VIDEO 简单后台管理：./service.sh start [server.py 参数]
#                    ./service.sh stop
#                    ./service.sh status
#                    ./service.sh restart [server.py 参数]
set -euo pipefail

cd "$(dirname "$0")"

STATE_DIR=".fnplayer"
PID_FILE="${STATE_DIR}/server.pid"
LOG_FILE="${STATE_DIR}/server.log"
mkdir -p "${STATE_DIR}"

is_running() {
  if [ -f "${PID_FILE}" ]; then
    local pid
    pid="$(cat "${PID_FILE}")"
    if [ -n "${pid}" ] && kill -0 "${pid}" 2>/dev/null; then
      return 0
    fi
  fi
  return 1
}

start_server() {
  if is_running; then
    echo "L-VIDEO 已在运行，pid=$(cat "${PID_FILE}")"
    return 0
  fi
  rm -f "${PID_FILE}"
  nohup ./start.sh "$@" >> "${LOG_FILE}" 2>&1 < /dev/null &
  local pid=$!
  echo "${pid}" > "${PID_FILE}"
  sleep 0.6
  if ! kill -0 "${pid}" 2>/dev/null; then
    rm -f "${PID_FILE}"
    echo "启动失败，最近日志："
    tail -n 20 "${LOG_FILE}" 2>/dev/null || true
    return 1
  fi
  echo "L-VIDEO 已启动，pid=${pid}"
  echo "日志：${LOG_FILE}"
}

stop_server() {
  if ! is_running; then
    rm -f "${PID_FILE}"
    echo "L-VIDEO 没有在运行"
    return 0
  fi
  local pid
  pid="$(cat "${PID_FILE}")"
  kill "${pid}" 2>/dev/null || true
  for _ in $(seq 1 40); do
    if ! kill -0 "${pid}" 2>/dev/null; then
      rm -f "${PID_FILE}"
      echo "L-VIDEO 已停止"
      return 0
    fi
    sleep 0.25
  done
  kill -9 "${pid}" 2>/dev/null || true
  rm -f "${PID_FILE}"
  echo "L-VIDEO 已强制停止"
}

status_server() {
  if is_running; then
    echo "L-VIDEO 正在运行，pid=$(cat "${PID_FILE}")"
  else
    echo "L-VIDEO 没有在运行"
    return 1
  fi
}

command="${1:-start}"
if [ "$#" -gt 0 ]; then
  shift
fi

case "${command}" in
  start)
    start_server "$@"
    ;;
  stop)
    stop_server
    ;;
  status)
    status_server
    ;;
  restart)
    stop_server
    start_server "$@"
    ;;
  *)
    echo "用法：$0 {start|stop|status|restart} [server.py 参数]" >&2
    exit 2
    ;;
esac
