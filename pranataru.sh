#!/usr/bin/env bash
# PranaTaru — start model server, AI server, backend, and frontend.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${PRANATARU_LOG_DIR:-${TMPDIR:-/tmp}}"
VERBOSE="${PRANATARU_VERBOSE:-0}"

AI_DIR="$ROOT/pranataru-ai"
BE_DIR="$ROOT/pranataru-server"
FE_DIR="$ROOT/pranataru-fe"
AI_VENV="${PRANATARU_AI_VENV:-$AI_DIR/myenv}"
PYTHON_BIN="${PRANATARU_PYTHON_BIN:-$AI_VENV/bin/python}"

LLM_PROVIDER="${AI_LLM_PROVIDER:-llama_cpp}"
LLM_PORT="${PRANATARU_LLM_PORT:-8080}"
LLM_MODEL_NAME="${AI_LLM_MODEL:-qwen3.5-9b-q4_k_m}"
LLM_MODEL_PATH="${PRANATARU_LLM_MODEL_PATH:-$ROOT/models/Qwen3.5-9B-Q4_K_M.gguf}"
DEFAULT_LLM_MODEL_URL="https://huggingface.co/jc-builds/Qwen3.5-9B-Q4_K_M-GGUF/resolve/main/Qwen3.5-9B-Q4_K_M.gguf?download=true"
LLM_MODEL_URL="${PRANATARU_LLM_MODEL_URL:-$DEFAULT_LLM_MODEL_URL}"
LLAMA_CPP_DIR="${PRANATARU_LLAMA_CPP_DIR:-$ROOT/vendor/llama.cpp}"
LLAMA_SERVER_BIN="${PRANATARU_LLAMA_SERVER_BIN:-}"

AI_PORT="${AI_PORT:-8000}"
BE_PORT="${PORT:-3000}"
FE_PORT="${PRANATARU_FE_PORT:-5173}"

AI_PID=""
BE_PID=""
FE_PID=""
LLM_PID=""
LLM_STATUS="fallback"
LLAMA_SERVER_CMD=""
CLEANED_UP=0

log() { printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"; }
debug() {
  if [[ "$VERBOSE" == "1" ]]; then
    log "$*"
  fi
  return 0
}
warn() { log "WARN: $*" >&2; }
die() { log "ERROR: $*" >&2; exit 1; }

usage() {
  cat <<EOF
PranaTaru starter

Usage:
  bash pranataru.sh

Optional environment variables:
  PRANATARU_LLM_MODEL_PATH=/path/to/Qwen3.5-9B-Q4_K_M.gguf
  PRANATARU_LLM_MODEL_URL=https://.../model.gguf   # override default Hugging Face URL
  PRANATARU_LLAMA_SERVER_BIN=/path/to/llama-server  # use existing llama.cpp server binary
  PRANATARU_LLAMA_CPP_DIR=vendor/llama.cpp          # local llama.cpp source/build path
  PRANATARU_LLAMA_CMAKE_ARGS="-DGGML_CUDA=ON"       # optional CUDA build args
  PRANATARU_LLAMA_SERVER_ARGS="--ctx-size 4096 --parallel 1 --batch-size 128 --ubatch-size 64"
                                                    # optional extra llama-server args
  PRANATARU_SKIP_LLAMA_BUILD=1                      # do not auto-clone/build llama.cpp
  PRANATARU_AI_VENV=pranataru-ai/.venv              # local Python virtualenv path
  PRANATARU_SKIP_LLM=1                             # skip llama.cpp server
  PRANATARU_SKIP_DATA_FETCH=1                      # skip BMKG/GEE fetch scripts
  PRANATARU_SKIP_SEED=1                            # run migrations but do not seed, even when DB is empty
  PRANATARU_RESET_DB=1                             # reset demo data by running seed after migrations
  PRANATARU_FORCE_INSTALL=1                        # reinstall npm/pip deps
  PRANATARU_VERBOSE=1                              # show detailed setup logs
  PRANATARU_LOG_DIR=/tmp                          # write runtime logs here
  PRANATARU_LLM_STARTUP_ATTEMPTS=90                # seconds to wait for llama-server health
  PRANATARU_AI_STARTUP_ATTEMPTS=240                # seconds to wait for AI health

Expected local LLM endpoint:
  http://localhost:${LLM_PORT}/v1/chat/completions
EOF
}

cleanup() {
  if [[ "$CLEANED_UP" == "1" ]]; then
    return
  fi
  CLEANED_UP=1
  echo ""
  log "Stopping services..."
  for pid in "$FE_PID" "$BE_PID" "$AI_PID" "$LLM_PID"; do
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  log "Stopped."
}

trap cleanup EXIT
trap 'exit 130' SIGINT SIGTERM

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

command_exists() { command -v "$1" >/dev/null 2>&1; }

first_command() {
  local cmd
  for cmd in "$@"; do
    if command_exists "$cmd"; then
      printf '%s\n' "$cmd"
      return 0
    fi
  done
  return 1
}

require_command() {
  command_exists "$1" || die "$1 tidak ditemukan. Install dulu lalu ulangi."
}

resolve_python_bin() {
  if [[ -n "${PRANATARU_PYTHON_BIN:-}" ]]; then
    printf '%s\n' "$PRANATARU_PYTHON_BIN"
  elif [[ -x "$AI_VENV/bin/python" ]]; then
    printf '%s\n' "$AI_VENV/bin/python"
  elif [[ -x "$AI_VENV/Scripts/python.exe" ]]; then
    printf '%s\n' "$AI_VENV/Scripts/python.exe"
  else
    printf '%s\n' "$AI_VENV/bin/python"
  fi
}

tail_log() {
  local file="$1"
  if [[ -f "$file" ]]; then
    warn "Log terakhir ($file):"
    tail -n 40 "$file" >&2 || true
  fi
}

fail_service() {
  local message="$1"
  local log_file="$2"
  tail_log "$log_file"
  die "$message. Check $log_file"
}

http_ok() {
  local url="$1"
  if command_exists curl; then
    curl -fsS --max-time 2 "$url" >/dev/null 2>&1
  elif command_exists wget; then
    wget -q --spider --timeout=2 "$url" >/dev/null 2>&1
  else
    return 1
  fi
}

wait_http() {
  local label="$1"
  local url="$2"
  local pid="${3:-}"
  local attempts="${4:-30}"

  for _ in $(seq 1 "$attempts"); do
    if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
      return 2
    fi
    if http_ok "$url"; then
      return 0
    fi
    sleep 1
  done

  warn "$label belum siap di $url setelah ${attempts}s."
  return 1
}

port_pid() {
  local port="$1"
  if command_exists ss; then
    ss -tlnp "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' || true
  fi
  if command_exists lsof; then
    lsof -ti "tcp:$port" 2>/dev/null || true
  fi
  if command_exists fuser; then
    fuser -n tcp "$port" 2>/dev/null | tr ' ' '\n' | sed '/^$/d' || true
  fi
}

kill_port() {
  local port="$1"
  local pids
  pids="$(port_pid "$port" | sort -u)"
  if [[ -n "$pids" ]]; then
    while IFS= read -r pid; do
      [[ -z "$pid" ]] && continue
      kill "$pid" 2>/dev/null || true
      log "Killed PID $pid on port $port"
    done <<< "$pids"
    for _ in {1..20}; do
      if [[ -z "$(port_pid "$port" | sort -u)" ]]; then
        return
      fi
      sleep 0.2
    done
    pids="$(port_pid "$port" | sort -u)"
    if [[ -n "$pids" ]]; then
      while IFS= read -r pid; do
        [[ -z "$pid" ]] && continue
        kill -9 "$pid" 2>/dev/null || true
        log "Force killed PID $pid on port $port"
      done <<< "$pids"
      for _ in {1..20}; do
        if [[ -z "$(port_pid "$port" | sort -u)" ]]; then
          return
        fi
        sleep 0.2
      done
    fi
    warn "Port $port masih terpakai setelah force kill; startup berikutnya mungkin gagal."
  fi
}

download_file() {
  local url="$1"
  local dest="$2"
  local tmp="${dest}.part"
  mkdir -p "$(dirname "$dest")"
  if command_exists curl; then
    curl -L --fail --progress-bar "$url" -o "$tmp" || return 1
  elif command_exists wget; then
    wget -O "$tmp" "$url" || return 1
  else
    die "Butuh curl atau wget untuk download $url"
  fi
  mv "$tmp" "$dest"
}

build_jobs() {
  if [[ -n "${PRANATARU_BUILD_JOBS:-}" ]]; then
    printf '%s\n' "$PRANATARU_BUILD_JOBS"
  elif command_exists nproc; then
    nproc
  else
    printf '2\n'
  fi
}

find_llama_server() {
  if [[ -n "$LLAMA_SERVER_BIN" && -x "$LLAMA_SERVER_BIN" ]]; then
    LLAMA_SERVER_CMD="$LLAMA_SERVER_BIN"
    return 0
  fi

  if command_exists llama-server; then
    LLAMA_SERVER_CMD="$(command -v llama-server)"
    return 0
  fi

  if [[ -x "$LLAMA_CPP_DIR/build/bin/llama-server" ]]; then
    LLAMA_SERVER_CMD="$LLAMA_CPP_DIR/build/bin/llama-server"
    return 0
  fi

  if [[ -x "$LLAMA_CPP_DIR/build/bin/server" ]]; then
    LLAMA_SERVER_CMD="$LLAMA_CPP_DIR/build/bin/server"
    return 0
  fi

  return 1
}

ensure_llama_server() {
  if find_llama_server; then
    debug "llama-server OK: $LLAMA_SERVER_CMD"
    return 0
  fi

  if [[ "${PRANATARU_SKIP_LLAMA_BUILD:-0}" == "1" ]]; then
    warn "llama-server tidak ditemukan dan auto-build dimatikan."
    return 1
  fi

  require_command git
  require_command cmake
  require_command g++

  mkdir -p "$(dirname "$LLAMA_CPP_DIR")"
  if [[ ! -d "$LLAMA_CPP_DIR/.git" ]]; then
    log "Cloning llama.cpp to $LLAMA_CPP_DIR ..."
    git clone --depth 1 https://github.com/ggml-org/llama.cpp "$LLAMA_CPP_DIR" || return 1
  else
    debug "llama.cpp source OK: $LLAMA_CPP_DIR"
  fi

  local cmake_args=()
  if [[ -n "${PRANATARU_LLAMA_CMAKE_ARGS:-}" ]]; then
    read -r -a cmake_args <<< "$PRANATARU_LLAMA_CMAKE_ARGS"
  elif command_exists nvcc; then
    cmake_args=(-DGGML_CUDA=ON)
    log "CUDA compiler detected; building llama.cpp with GGML_CUDA=ON."
  fi

  log "Building llama.cpp server..."
  cmake -S "$LLAMA_CPP_DIR" -B "$LLAMA_CPP_DIR/build" -DCMAKE_BUILD_TYPE=Release "${cmake_args[@]}" || return 1
  if ! cmake --build "$LLAMA_CPP_DIR/build" --config Release -j "$(build_jobs)" --target llama-server; then
    cmake --build "$LLAMA_CPP_DIR/build" --config Release -j "$(build_jobs)" --target server || return 1
  fi

  find_llama_server
}

ensure_python_deps() {
  cd "$AI_DIR"
  PYTHON_BIN="$(resolve_python_bin)"
  if [[ ! -x "$PYTHON_BIN" ]]; then
    local system_python
    system_python="$(first_command python3 python)" || die "Python tidak ditemukan. Install Python 3.10+ lalu ulangi."
    log "Creating Python virtualenv: $AI_VENV"
    "$system_python" -m venv "$AI_VENV"
    PYTHON_BIN="$(resolve_python_bin)"
  fi

  if [[ "${PRANATARU_FORCE_INSTALL:-0}" == "1" ]] || ! "$PYTHON_BIN" -c "import fastapi, sklearn, pandas, httpx, PIL, ee, torch, transformers" >/dev/null 2>&1; then
    log "Installing Python dependencies..."
    "$PYTHON_BIN" -m ensurepip --upgrade >/dev/null 2>&1 || true
    "$PYTHON_BIN" -m pip install -r requirements.txt
  else
    debug "Python dependencies OK."
  fi
}

ensure_node_deps() {
  local dir="$1"
  local label="$2"
  cd "$dir"
  if [[ "${PRANATARU_FORCE_INSTALL:-0}" == "1" || ! -d node_modules ]]; then
    log "Installing $label dependencies..."
    npm install
  else
    debug "$label dependencies OK."
  fi
}

ensure_ai_env() {
  cd "$AI_DIR"
  if [[ ! -f .env ]]; then
    cp .env.example .env
    log "Created pranataru-ai/.env from example."
  fi
}

ensure_backend_env() {
  cd "$BE_DIR"
  if [[ ! -f .env ]]; then
    cp .env.example .env
    log "Created pranataru-server/.env from example."
  fi
}

ensure_rf_model() {
  cd "$AI_DIR"
  if [[ ! -f app/models/model.pkl || ! -f app/models/metadata.pkl ]]; then
    log "RF model missing; creating bootstrap model..."
    "$PYTHON_BIN" -c "from app.services.bootstrap import ensure_local_artifacts; ensure_local_artifacts()"
  else
    debug "RF model OK."
  fi
}

ensure_data_sources() {
  if [[ "${PRANATARU_SKIP_DATA_FETCH:-0}" == "1" ]]; then
    warn "Skipping BMKG/GEE data fetch (PRANATARU_SKIP_DATA_FETCH=1)."
    return
  fi

  cd "$AI_DIR"
  if [[ ! -f data/bmkg_pm25_historical.csv ]]; then
    log "Fetching BMKG data..."
    "$PYTHON_BIN" training/fetch_bmkg_data.py || warn "BMKG fetch failed; app can still use fallback/sample data."
  fi
  if [[ ! -f data/station_ndvi.json ]]; then
    log "Fetching NDVI data..."
    "$PYTHON_BIN" training/fetch_gee_ndvi.py || warn "NDVI fetch failed; app can still use fallback/sample data."
  fi
}

ensure_llm_model() {
  if [[ "${PRANATARU_SKIP_LLM:-0}" == "1" || "$LLM_PROVIDER" == "template" ]]; then
    warn "Skipping local LLM server; AI orchestrator will use fallback template if needed."
    LLM_STATUS="skipped"
    return
  fi

  if [[ "$LLM_PROVIDER" != "llama_cpp" && "$LLM_PROVIDER" != "openai_compat" ]]; then
    warn "LLM provider is '$LLM_PROVIDER'; pranataru.sh only auto-starts llama.cpp/openai_compat providers."
    LLM_STATUS="external:$LLM_PROVIDER"
    return
  fi

  if [[ ! -f "$LLM_MODEL_PATH" ]]; then
    if [[ -n "$LLM_MODEL_URL" ]]; then
      log "Downloading LLM model to $LLM_MODEL_PATH ..."
      log "Model source: $LLM_MODEL_URL"
      warn "Download GGUF sekitar 5.3GB; ini bisa makan waktu cukup lama."
      if download_file "$LLM_MODEL_URL" "$LLM_MODEL_PATH"; then
        log "LLM model downloaded."
      else
        warn "Download model gagal. PranaTaru tetap jalan; reasoning akan fallback kalau llama.cpp server tidak tersedia."
        LLM_STATUS="fallback:download-failed"
        return
      fi
    else
      warn "LLM model GGUF belum ditemukan: $LLM_MODEL_PATH"
      warn "Set PRANATARU_LLM_MODEL_PATH ke file GGUF kamu, atau set PRANATARU_LLM_MODEL_URL untuk auto-download."
      warn "PranaTaru tetap jalan; reasoning akan fallback kalau llama.cpp server tidak tersedia."
      LLM_STATUS="fallback:no-model"
      return
    fi
  fi

  if [[ -n "$(port_pid "$LLM_PORT")" ]]; then
    log "LLM server already running on port $LLM_PORT."
    LLM_STATUS="running:existing"
    return
  fi

  if ! ensure_llama_server; then
    warn "llama-server tidak ditemukan dan auto-build gagal. Jalankan model server manual kalau perlu."
    warn "Contoh: llama-server -m \"$LLM_MODEL_PATH\" --host 127.0.0.1 --port $LLM_PORT -ngl 999"
    LLM_STATUS="fallback:no-llama-server"
    return
  fi

  log "Starting llama.cpp server on port $LLM_PORT..."
  local server_args=()
  if [[ -n "${PRANATARU_LLAMA_SERVER_ARGS:-}" ]]; then
    read -r -a server_args <<< "$PRANATARU_LLAMA_SERVER_ARGS"
  else
    server_args=(--ctx-size 2560 --parallel 1 --batch-size 256 --ubatch-size 128 --flash-attn on -ctk q8_0 -ctv q8_0)
  fi
  local llama_bin_dir
  llama_bin_dir="$(dirname "$LLAMA_SERVER_CMD")"
  local device_arg="${PRANATARU_LLAMA_DEVICE:-}"
  local gpu_layers="${PRANATARU_LLM_GPU_LAYERS:-}"
  if [[ -z "$device_arg" ]]; then
    local dev_line
    dev_line="$(LD_LIBRARY_PATH="${llama_bin_dir}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
      "$LLAMA_SERVER_CMD" --list-devices 2>&1 | grep -E '(NVIDIA|RTX|GTX|RADEON RX)' | head -n 1 || true)"
    if [[ -n "$dev_line" ]]; then
      device_arg="$(printf '%s\n' "$dev_line" | awk '{gsub(/:/, "", $1); print $1}')"
      log "Memilih GPU diskrit untuk llama.cpp: $device_arg"
      if [[ -z "$gpu_layers" ]]; then
        local vram_mib
        vram_mib="$(printf '%s\n' "$dev_line" | sed -n 's/.*(\([0-9]\+\) MiB.*/\1/p')"
        if [[ -n "$vram_mib" && "$vram_mib" -le 6500 ]]; then
          gpu_layers="30"
          log "GPU VRAM ${vram_mib} MiB terdeteksi -> memakai -ngl ${gpu_layers} agar cepat dan tidak overflow ke RAM."
        fi
      fi
    fi
  fi
  gpu_layers="${gpu_layers:-auto}"
  local device_flags=()
  if [[ -n "$device_arg" ]]; then
    device_flags=(--device "$device_arg")
  fi
  LD_LIBRARY_PATH="${llama_bin_dir}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  DYLD_LIBRARY_PATH="${llama_bin_dir}${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}" \
  "$LLAMA_SERVER_CMD" \
    -m "$LLM_MODEL_PATH" \
    --alias "$LLM_MODEL_NAME" \
    --host 127.0.0.1 \
    --port "$LLM_PORT" \
    "${device_flags[@]}" \
    -ngl "$gpu_layers" \
    --reasoning "${PRANATARU_LLAMA_REASONING:-off}" \
    --reasoning-format "${PRANATARU_LLAMA_REASONING_FORMAT:-none}" \
    "${server_args[@]}" \
    > "$LOG_DIR/pranataru-llm.log" 2>&1 &
  LLM_PID=$!
  sleep 3
  if kill -0 "$LLM_PID" 2>/dev/null && wait_http "LLM server" "http://127.0.0.1:$LLM_PORT/health" "$LLM_PID" "${PRANATARU_LLM_STARTUP_ATTEMPTS:-90}"; then
    LLM_STATUS="running:started"
    log "LLM server running (log: $LOG_DIR/pranataru-llm.log)."
  else
    warn "LLM server failed. App will use fallback."
    tail_log "$LOG_DIR/pranataru-llm.log"
    LLM_STATUS="fallback:start-failed"
    LLM_PID=""
  fi
}

setup_backend_db() {
  cd "$BE_DIR"
  local db_args=(--quiet)
  if [[ "$VERBOSE" == "1" ]]; then
    db_args=()
  fi

  log "Preparing backend database..."
  node src/database/migrate.js "${db_args[@]}"
  local location_count
  location_count="$(node --input-type=module -e "import db from './src/database/connection.js'; let count = 0; try { count = db.prepare('SELECT COUNT(*) AS count FROM locations').get()?.count ?? 0; } catch {} console.log(count); db.close();" 2>/dev/null || printf '0')"
  location_count="${location_count//$'\n'/}"
  if [[ ! "$location_count" =~ ^[0-9]+$ ]]; then
    location_count=0
  fi

  if [[ "${PRANATARU_RESET_DB:-0}" == "1" ]]; then
    warn "Resetting backend demo data (PRANATARU_RESET_DB=1)."
    node src/database/seed.js "${db_args[@]}"
  elif [[ "${PRANATARU_SKIP_SEED:-0}" == "1" ]]; then
    warn "Skipping backend seed (PRANATARU_SKIP_SEED=1)."
  elif [[ "$location_count" -eq 0 ]]; then
    log "Backend database is empty; seeding sample data..."
    node src/database/seed.js "${db_args[@]}"
  else
    debug "Backend database ready (${location_count} locations; seed skipped)."
  fi
}

start_ai_server() {
  cd "$AI_DIR"
  log "Starting AI Server on port $AI_PORT..."
  "$PYTHON_BIN" -m uvicorn app.main:app --host 0.0.0.0 --port "$AI_PORT" > "$LOG_DIR/pranataru-ai.log" 2>&1 &
  AI_PID=$!
  wait_http "AI server" "http://127.0.0.1:$AI_PORT/api/v1/health" "$AI_PID" "${PRANATARU_AI_STARTUP_ATTEMPTS:-240}" || fail_service "AI server failed" "$LOG_DIR/pranataru-ai.log"
  log "AI server running (log: $LOG_DIR/pranataru-ai.log)."
}

start_backend() {
  cd "$BE_DIR"
  kill_port "$BE_PORT"
  log "Starting backend on port $BE_PORT..."
  node src/server.js > "$LOG_DIR/pranataru-be.log" 2>&1 &
  BE_PID=$!
  wait_http "Backend" "http://127.0.0.1:$BE_PORT/api/v1/health" "$BE_PID" 30 || fail_service "Backend failed" "$LOG_DIR/pranataru-be.log"
  log "Backend running (log: $LOG_DIR/pranataru-be.log)."
}

start_frontend() {
  cd "$FE_DIR"
  log "Starting frontend on port $FE_PORT..."
  npx vite --host 0.0.0.0 --port "$FE_PORT" > "$LOG_DIR/pranataru-fe.log" 2>&1 &
  FE_PID=$!
  wait_http "Frontend" "http://127.0.0.1:$FE_PORT" "$FE_PID" 30 || fail_service "Frontend failed" "$LOG_DIR/pranataru-fe.log"
  log "Frontend running (log: $LOG_DIR/pranataru-fe.log)."
}

wait_for_services() {
  local pids=()
  [[ -n "$LLM_PID" ]] && pids+=("$LLM_PID")
  [[ -n "$AI_PID" ]] && pids+=("$AI_PID")
  [[ -n "$BE_PID" ]] && pids+=("$BE_PID")
  [[ -n "$FE_PID" ]] && pids+=("$FE_PID")

  if [[ "${#pids[@]}" -eq 0 ]]; then
    return
  fi

  while true; do
    local pid
    for pid in "${pids[@]}"; do
      if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid" 2>/dev/null
        local status=$?
        warn "Salah satu service berhenti. PranaTaru akan cleanup; cek log di $LOG_DIR/pranataru-*.log."
        exit "$status"
      fi
    done
    sleep 2
  done
}

main() {
  echo "╔══════════════════════════════════════╗"
  echo "║        PranaTaru — Starter           ║"
  echo "╚══════════════════════════════════════╝"

  require_command node
  require_command npm
  first_command python3 python >/dev/null || die "Python tidak ditemukan. Install Python 3.10+ lalu ulangi."
  mkdir -p "$LOG_DIR"

  debug "Clearing app ports..."
  kill_port "$AI_PORT"
  kill_port "$BE_PORT"
  kill_port "$FE_PORT"

  ensure_ai_env
  ensure_backend_env
  ensure_python_deps
  ensure_node_deps "$BE_DIR" "backend"
  ensure_node_deps "$FE_DIR" "frontend"
  ensure_data_sources
  ensure_rf_model
  setup_backend_db
  ensure_llm_model

  start_ai_server
  start_backend
  start_frontend

  echo ""
  echo "╔══════════════════════════════════════╗"
  echo "║     PranaTaru — ALL RUNNING          ║"
  echo "║                                      ║"
  echo "║   Dashboard: http://localhost:$FE_PORT   ║"
  echo "║   BE API:    http://localhost:$BE_PORT/api/v1 ║"
  echo "║   AI API:    http://localhost:$AI_PORT/api/v1 ║"
  echo "║   LLM:       ${LLM_STATUS} (${LLM_PROVIDER} @ :${LLM_PORT}) ║"
  echo "║                                      ║"
  echo "║   Logs: $LOG_DIR/pranataru-*.log     ║"
  echo "║   Tekan Ctrl+C untuk stop            ║"
  echo "╚══════════════════════════════════════╝"

  wait_for_services
}

main "$@"
