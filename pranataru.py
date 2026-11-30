#!/usr/bin/env python3
"""
PranaTaru - starter for model server, AI server, backend, and frontend.

Cross-platform port of pranataru.sh (Linux/macOS/Windows).
Uses only the Python standard library, so it can run with a plain system
Python before the AI virtualenv even exists.

Usage:
    python3 pranataru.py             # (Linux/macOS)
    py pranataru.py                  # (Windows, if 'py' launcher is installed)
    python pranataru.py              # (Windows)

See --help for the same environment variables as the original bash script.
"""

from __future__ import annotations

import atexit
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# --------------------------------------------------------------------------
# Platform helpers
# --------------------------------------------------------------------------

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"
EXE = ".exe" if IS_WINDOWS else ""

ROOT = Path(__file__).resolve().parent


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_flag(name: str) -> bool:
    return env(name, "0") == "1"


LOG_DIR = Path(env("PRANATARU_LOG_DIR", "") or tempfile.gettempdir())
VERBOSE = env_flag("PRANATARU_VERBOSE")

AI_DIR = ROOT / "pranataru-ai"
BE_DIR = ROOT / "pranataru-server"
FE_DIR = ROOT / "pranataru-fe"

AI_VENV = Path(env("PRANATARU_AI_VENV", "") or str(AI_DIR / "myenv"))
PYTHON_BIN_OVERRIDE = env("PRANATARU_PYTHON_BIN", "")
# Command used to *create* the venv, e.g. "py -3.11" on Windows if you have
# multiple Python versions installed and want to pin one explicitly.
# When left unset, pranataru.py auto-picks the best available interpreter
# on Windows (see pick_best_windows_python()).
_venv_python_env = env("PRANATARU_VENV_PYTHON", "")
VENV_PYTHON_EXPLICIT = bool(_venv_python_env)
VENV_PYTHON_CMD = _venv_python_env.split() or [sys.executable]

LLM_PROVIDER = env("AI_LLM_PROVIDER", "llama_cpp")
LLM_PORT = env("PRANATARU_LLM_PORT", "8080")
LLM_MODEL_NAME = env("AI_LLM_MODEL", "qwen3.5-9b-q4_k_m")
LLM_MODEL_PATH = Path(
    env("PRANATARU_LLM_MODEL_PATH", "") or str(ROOT / "models" / "Qwen3.5-9B-Q4_K_M.gguf")
)
DEFAULT_LLM_MODEL_URL = (
    "https://huggingface.co/jc-builds/Qwen3.5-9B-Q4_K_M-GGUF/resolve/main/"
    "Qwen3.5-9B-Q4_K_M.gguf?download=true"
)
LLM_MODEL_URL = env("PRANATARU_LLM_MODEL_URL", "") or DEFAULT_LLM_MODEL_URL
LLAMA_CPP_DIR = Path(env("PRANATARU_LLAMA_CPP_DIR", "") or str(ROOT / "vendor" / "llama.cpp"))
LLAMA_SERVER_BIN_OVERRIDE = env("PRANATARU_LLAMA_SERVER_BIN", "")

AI_PORT = env("AI_PORT", "8000")
BE_PORT = env("PORT", "3000")
FE_PORT = env("PRANATARU_FE_PORT", "5173")

SKIP_LLAMA_BUILD = env_flag("PRANATARU_SKIP_LLAMA_BUILD")
SKIP_LLM = env_flag("PRANATARU_SKIP_LLM")
SKIP_DATA_FETCH = env_flag("PRANATARU_SKIP_DATA_FETCH")
SKIP_SEED = env_flag("PRANATARU_SKIP_SEED")
RESET_DB = env_flag("PRANATARU_RESET_DB")
FORCE_INSTALL = env_flag("PRANATARU_FORCE_INSTALL")

LLM_STARTUP_ATTEMPTS = int(env("PRANATARU_LLM_STARTUP_ATTEMPTS", "90"))
AI_STARTUP_ATTEMPTS = int(env("PRANATARU_AI_STARTUP_ATTEMPTS", "240"))

PYTHON_BIN: Path = Path()  # resolved in ensure_python_deps()
LLAMA_SERVER_CMD: str = ""
LLM_STATUS = "fallback"

RUNNING: list[tuple[str, "subprocess.Popen | None", "object | None"]] = []
CLEANED_UP = False


# --------------------------------------------------------------------------
# Small logging helpers
# --------------------------------------------------------------------------

def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def debug(msg: str) -> None:
    if VERBOSE:
        log(msg)


def warn(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] WARN: {msg}", file=sys.stderr)


def die(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def usage() -> None:
    print(f"""PranaTaru starter (cross-platform)

Usage:
  python3 pranataru.py           (Linux / macOS)
  py pranataru.py                 (Windows)

Optional environment variables:
  PRANATARU_LLM_MODEL_PATH=/path/to/Qwen3.5-9B-Q4_K_M.gguf
  PRANATARU_LLM_MODEL_URL=https://.../model.gguf   # override default Hugging Face URL
  PRANATARU_LLAMA_SERVER_BIN=/path/to/llama-server{EXE}  # use existing llama.cpp server binary
  PRANATARU_LLAMA_CPP_DIR=vendor/llama.cpp          # local llama.cpp source/build path
  PRANATARU_LLAMA_CMAKE_ARGS="-DGGML_CUDA=ON"       # optional CUDA build args
  PRANATARU_LLAMA_SERVER_ARGS="--ctx-size 4096 --parallel 1 --batch-size 128 --ubatch-size 64"
                                                    # optional extra llama-server args
  PRANATARU_SKIP_LLAMA_BUILD=1                      # do not auto-clone/build llama.cpp
  PRANATARU_AI_VENV=pranataru-ai/myenv              # local Python virtualenv path
  PRANATARU_PYTHON_BIN=/path/to/python              # use an existing interpreter/venv instead
  PRANATARU_VENV_PYTHON="py -3.11"                  # force a specific interpreter to CREATE the
                                                    # venv. On Windows, if this is left unset,
                                                    # pranataru.py auto-picks the best 64-bit,
                                                    # non-ARM Python it can find via the 'py'
                                                    # launcher (avoids missing-wheel build errors).
  PRANATARU_SKIP_LLM=1                             # skip llama.cpp server
  PRANATARU_SKIP_DATA_FETCH=1                      # skip BMKG/GEE fetch scripts
  PRANATARU_SKIP_SEED=1                            # run migrations but do not seed, even when DB is empty
  PRANATARU_RESET_DB=1                             # reset demo data by running seed after migrations
  PRANATARU_FORCE_INSTALL=1                        # reinstall npm/pip deps
  PRANATARU_VERBOSE=1                              # show detailed setup logs
  PRANATARU_LOG_DIR=/tmp                          # write runtime logs here
  PRANATARU_LLM_STARTUP_ATTEMPTS=90                # seconds to wait for llama-server health
  PRANATARU_AI_STARTUP_ATTEMPTS=240                # seconds to wait for AI health

Notes for Windows:
  - Building llama.cpp from source requires a C++ toolchain (e.g. Visual Studio
    Build Tools with the "Desktop development with C++" workload) plus CMake
    and Git, all available on PATH. Run this script from a "Developer Command
    Prompt" / "Developer PowerShell" if you want auto-build to work, or set
    PRANATARU_SKIP_LLAMA_BUILD=1 and point PRANATARU_LLAMA_SERVER_BIN at a
    prebuilt llama-server.exe instead.

Expected local LLM endpoint:
  http://localhost:{LLM_PORT}/v1/chat/completions
""")


# --------------------------------------------------------------------------
# Command discovery / execution helpers
# --------------------------------------------------------------------------

def command_exists(name: str) -> bool:
    return shutil.which(name) is not None


def require_command(name: str) -> None:
    if not command_exists(name):
        die(f"{name} tidak ditemukan. Install dulu lalu ulangi.")


def resolve_cmd(cmd: list[str]) -> list[str]:
    """On Windows, npm/npx are .cmd shims that CreateProcess can't launch
    directly without a shell, so route them through cmd /c."""
    if IS_WINDOWS and cmd and cmd[0] in ("npm", "npx"):
        resolved = shutil.which(cmd[0])
        if not resolved:
            die(f"{cmd[0]} tidak ditemukan di PATH.")
        return ["cmd", "/c", resolved, *cmd[1:]]
    return cmd


def run_visible(cmd: list[str], cwd: Path | None = None, env_vars: dict | None = None) -> None:
    """Run a foreground setup command, streaming output straight to the console."""
    full = resolve_cmd(cmd)
    result = subprocess.run(full, cwd=str(cwd) if cwd else None, env=env_vars)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def run_capture_stream(cmd: list[str], cwd: Path | None = None) -> tuple[int, str]:
    """Like run_visible, but also returns the combined output so callers can
    parse it afterwards (e.g. to figure out exactly which pip package failed)."""
    full = resolve_cmd(cmd)
    proc = subprocess.Popen(
        full, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="")
        lines.append(line)
    proc.wait()
    return proc.returncode, "".join(lines)


def spawn(cmd: list[str], log_path: Path, cwd: Path | None = None, env_vars: dict | None = None):
    """Start a background/long-running process with output redirected to a log file."""
    full = resolve_cmd(cmd)
    fh = open(log_path, "wb")
    kwargs: dict = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["preexec_fn"] = os.setsid  # new process group, for clean tree-kill
    proc = subprocess.Popen(
        full, stdout=fh, stderr=subprocess.STDOUT, cwd=str(cwd) if cwd else None, env=env_vars, **kwargs
    )
    return proc, fh


def stop_process(proc, name: str) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            for _ in range(20):
                if proc.poll() is not None:
                    break
                time.sleep(0.1)
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
    except Exception:
        pass


def cleanup() -> None:
    global CLEANED_UP
    if CLEANED_UP:
        return
    CLEANED_UP = True
    print()
    log("Stopping services...")
    for name, proc, fh in reversed(RUNNING):
        stop_process(proc, name)
        try:
            if fh:
                fh.close()
        except Exception:
            pass
    log("Stopped.")


def handle_signal(signum, frame) -> None:
    sys.exit(130 if signum == getattr(signal, "SIGINT", None) else 143)


# --------------------------------------------------------------------------
# HTTP / port helpers
# --------------------------------------------------------------------------

def http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status < 400
    except Exception:
        return False


def wait_http(label: str, url: str, proc=None, attempts: int = 30) -> int:
    """Returns 0 on success, 1 on timeout, 2 if the process died early."""
    for _ in range(attempts):
        if proc is not None and proc.poll() is not None:
            return 2
        if http_ok(url):
            return 0
        time.sleep(1)
    warn(f"{label} belum siap di {url} setelah {attempts}s.")
    return 1


def port_in_use(port: str) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", int(port))) == 0


def get_pids_on_port(port: str) -> set[str]:
    pids: set[str] = set()
    if IS_WINDOWS:
        try:
            out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                if "LISTENING" in line and f":{port}" in line.split()[1]:
                    parts = line.split()
                    if len(parts) >= 5:
                        pids.add(parts[-1])
        except Exception:
            pass
    else:
        if command_exists("lsof"):
            try:
                out = subprocess.run(
                    ["lsof", "-ti", f"tcp:{port}"], capture_output=True, text=True
                ).stdout
                pids.update(p for p in out.split() if p)
            except Exception:
                pass
        if not pids and command_exists("fuser"):
            try:
                out = subprocess.run(
                    ["fuser", "-n", "tcp", str(port)], capture_output=True, text=True
                ).stdout
                pids.update(p for p in out.split() if p)
            except Exception:
                pass
    return pids


def kill_port(port: str) -> None:
    pids = get_pids_on_port(port)
    if not pids:
        return
    for pid in pids:
        try:
            if IS_WINDOWS:
                subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
            else:
                os.kill(int(pid), signal.SIGTERM)
            log(f"Killed PID {pid} on port {port}")
        except Exception:
            pass
    for _ in range(20):
        if not get_pids_on_port(port):
            return
        time.sleep(0.2)
    remaining = get_pids_on_port(port)
    for pid in remaining:
        try:
            if IS_WINDOWS:
                subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
            else:
                os.kill(int(pid), signal.SIGKILL)
            log(f"Force killed PID {pid} on port {port}")
        except Exception:
            pass
    if get_pids_on_port(port):
        warn(f"Port {port} masih terpakai setelah force kill; startup berikutnya mungkin gagal.")


def tail_log(path: Path, n: int = 40) -> None:
    if path.is_file():
        warn(f"Log terakhir ({path}):")
        try:
            lines = path.read_text(errors="replace").splitlines()[-n:]
            for line in lines:
                print(line, file=sys.stderr)
        except Exception:
            pass


def fail_service(message: str, log_path: Path) -> None:
    tail_log(log_path)
    die(f"{message}. Check {log_path}")


def marker_path(dest: Path) -> Path:
    return dest.with_name(dest.name + ".ok")


def remote_content_length(url: str) -> int:
    """HEAD (falling back to a ranged GET) to find the expected total size."""
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return int(resp.headers.get("Content-Length") or 0)
    except Exception:
        pass
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content_range = resp.headers.get("Content-Range", "")
            if "/" in content_range:
                return int(content_range.rsplit("/", 1)[-1])
            return int(resp.headers.get("Content-Length") or 0)
    except Exception:
        return 0


def model_already_downloaded(dest: Path, url: str) -> bool:
    """A model is only 'ready' if a matching .ok marker exists, so a
    half-written file from an interrupted run is never mistaken for a
    complete one (which previously caused unnecessary re-downloads)."""
    marker = marker_path(dest)
    if not dest.is_file() or not marker.is_file():
        return False
    try:
        recorded_size = int(marker.read_text().strip())
    except Exception:
        return False
    return dest.stat().st_size == recorded_size and recorded_size > 0


def download_file(url: str, dest: Path) -> bool:
    tmp = dest.with_suffix(dest.suffix + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)

    total = remote_content_length(url)
    resume_from = tmp.stat().st_size if tmp.is_file() else 0
    if total and resume_from >= total:
        resume_from = 0  # stale/oversized leftover, start clean

    headers = {}
    mode = "wb"
    if resume_from > 0:
        headers["Range"] = f"bytes={resume_from}-"
        mode = "ab"
        log(f"Melanjutkan download dari {resume_from // (1024 * 1024)}MB...")

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resume_from and resp.status != 206:
                resume_from = 0
                mode = "wb"
            if not total:
                total = int(resp.headers.get("Content-Length") or 0) + resume_from

            downloaded = resume_from
            last_pct = -1
            with open(tmp, mode) as f:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = int(downloaded * 100 / total)
                        if pct != last_pct:
                            mb_done = downloaded // (1024 * 1024)
                            mb_total = total // (1024 * 1024)
                            print(f"\r  {pct}% ({mb_done}MB/{mb_total}MB)", end="", flush=True)
                            last_pct = pct
            print()
    except Exception as e:
        warn(f"Download gagal: {e}")
        warn(f"File sebagian tersimpan di {tmp}; jalankan lagi untuk melanjutkan otomatis.")
        return False

    final_size = tmp.stat().st_size
    if total and final_size != total:
        warn(f"Download tampak belum lengkap ({final_size} dari {total} byte). Jalankan lagi untuk melanjutkan.")
        return False

    tmp.replace(dest)
    marker_path(dest).write_text(str(final_size))
    return True


def build_jobs() -> str:
    override = env("PRANATARU_BUILD_JOBS", "")
    if override:
        return override
    cpu = os.cpu_count()
    return str(cpu) if cpu else "2"


# --------------------------------------------------------------------------
# llama.cpp server discovery / build
# --------------------------------------------------------------------------

def find_llama_server() -> bool:
    global LLAMA_SERVER_CMD
    if LLAMA_SERVER_BIN_OVERRIDE and Path(LLAMA_SERVER_BIN_OVERRIDE).is_file():
        LLAMA_SERVER_CMD = LLAMA_SERVER_BIN_OVERRIDE
        return True

    found = shutil.which("llama-server")
    if found:
        LLAMA_SERVER_CMD = found
        return True

    candidates = [
        LLAMA_CPP_DIR / "build" / "bin" / f"llama-server{EXE}",
        LLAMA_CPP_DIR / "build" / "bin" / "Release" / f"llama-server{EXE}",
        LLAMA_CPP_DIR / "build" / "bin" / f"server{EXE}",
        LLAMA_CPP_DIR / "build" / "bin" / "Release" / f"server{EXE}",
    ]
    for cand in candidates:
        if cand.is_file():
            LLAMA_SERVER_CMD = str(cand)
            return True
    return False


def ensure_llama_server() -> bool:
    if find_llama_server():
        log(f"llama-server sudah ada: {LLAMA_SERVER_CMD}. Skip build.")
        return True

    if SKIP_LLAMA_BUILD:
        warn("llama-server tidak ditemukan dan auto-build dimatikan.")
        return False

    require_command("git")
    require_command("cmake")

    LLAMA_CPP_DIR.parent.mkdir(parents=True, exist_ok=True)
    if not (LLAMA_CPP_DIR / ".git").is_dir():
        log(f"Cloning llama.cpp to {LLAMA_CPP_DIR} ...")
        try:
            run_visible(
                ["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp", str(LLAMA_CPP_DIR)]
            )
        except SystemExit:
            return False
    else:
        debug(f"llama.cpp source OK: {LLAMA_CPP_DIR}")

    cmake_args_str = env("PRANATARU_LLAMA_CMAKE_ARGS", "")
    if cmake_args_str:
        cmake_args = cmake_args_str.split()
    elif command_exists("nvcc"):
        cmake_args = ["-DGGML_CUDA=ON"]
        log("CUDA compiler detected; building llama.cpp with GGML_CUDA=ON.")
    else:
        cmake_args = []

    log("Building llama.cpp server...")
    try:
        run_visible(
            ["cmake", "-S", str(LLAMA_CPP_DIR), "-B", str(LLAMA_CPP_DIR / "build"),
             "-DCMAKE_BUILD_TYPE=Release", *cmake_args]
        )
    except SystemExit:
        return False

    build_cmd = ["cmake", "--build", str(LLAMA_CPP_DIR / "build"), "--config", "Release",
                 "-j", build_jobs(), "--target", "llama-server"]
    try:
        run_visible(build_cmd)
    except SystemExit:
        fallback_cmd = build_cmd[:-1] + ["server"]
        try:
            run_visible(fallback_cmd)
        except SystemExit:
            return False

    return find_llama_server()


# --------------------------------------------------------------------------
# Setup steps
# --------------------------------------------------------------------------

def resolve_python_bin() -> Path:
    if PYTHON_BIN_OVERRIDE:
        return Path(PYTHON_BIN_OVERRIDE)
    if IS_WINDOWS:
        return AI_VENV / "Scripts" / "python.exe"
    return AI_VENV / "bin" / "python"


def python_platform_info(python_bin: str) -> dict | None:
    script = (
        "import platform, struct, sys; "
        "print(platform.machine()); "
        "print(struct.calcsize('P') * 8); "
        "print(f'{sys.version_info[0]}.{sys.version_info[1]}'); "
        "print(platform.python_implementation())"
    )
    try:
        out = subprocess.run([python_bin, "-c", script], capture_output=True, text=True, timeout=15)
        lines = out.stdout.strip().splitlines()
        if len(lines) < 4:
            return None
        return {"machine": lines[0], "bits": int(lines[1]), "version": lines[2], "impl": lines[3]}
    except Exception:
        return None


def diagnose_python(python_bin: str) -> None:
    """Print which interpreter will actually be used and flag the real
    common causes of 'pip tries to build from source and fails' on Windows:
    an ARM64 or 32-bit Python, not just an unusually new/old version. Wheel
    availability depends on CPU architecture as much as Python version --
    e.g. scikit-learn/torch ship win_amd64 wheels but not win_arm64 or
    win32 for most releases, so those interpreters always fall back to a
    source build that needs a C/C++ compiler most Windows machines lack."""
    info = python_platform_info(python_bin)
    if info is None:
        return
    log(f"Python terdeteksi: {info['impl']} {info['version']} ({info['machine']}, {info['bits']}-bit)")

    machine = info["machine"].lower()
    is_arm = "arm" in machine or "aarch64" in machine
    is_32bit = info["bits"] == 32
    try:
        major, minor = (int(p) for p in info["version"].split("."))
    except Exception:
        major, minor = (3, 11)

    if IS_WINDOWS and is_arm:
        warn(
            "Python ini ARM64 (Windows on ARM / Snapdragon). Ini kemungkinan besar PENYEBAB "
            "UTAMA error build: scikit-learn/torch versi yang dipakai proyek ini belum punya "
            "wheel untuk win_arm64, jadi pip selalu jatuh ke build dari source dan gagal tanpa "
            "compiler C++."
        )
        warn(
            "Solusi: install Python 64-bit biasa (AMD64/x86-64) dari python.org, BUKAN installer "
            "ARM64. Windows 11 on ARM bisa menjalankan Python x64 lewat emulasi, dan wheel "
            "win_amd64 akan langsung terpakai tanpa compiler. Lalu hapus folder "
            "pranataru-ai/myenv, arahkan PRANATARU_VENV_PYTHON ke Python x64 itu, dan jalankan ulang."
        )
    elif is_32bit:
        warn(
            "Python ini 32-bit. Ini kemungkinan besar PENYEBAB UTAMA error build: paket ML modern "
            "(scikit-learn, torch, dll) sudah tidak menyediakan wheel 32-bit, jadi pip mencoba "
            "compile dari source dan gagal."
        )
        warn(
            "Solusi: install Python 64-bit dari python.org, hapus folder pranataru-ai/myenv, "
            "arahkan PRANATARU_VENV_PYTHON ke Python 64-bit itu, lalu jalankan ulang."
        )
    elif (major, minor) >= (3, 13) or (major, minor) < (3, 9):
        warn(
            f"Python {major}.{minor} terdeteksi. Ini SALAH SATU kemungkinan penyebab: sebagian "
            "wheel ML belum tersedia untuk versi Python terbaru/lama. Kalau instal tetap gagal "
            "meski arsitektur 64-bit normal, coba Python 3.11 atau 3.12."
        )
    else:
        debug("Arsitektur & versi Python terlihat normal (64-bit, versi umum didukung).")


def list_windows_python_candidates() -> list[str]:
    """Enumerate python.exe paths the 'py' launcher knows about. Many Windows
    desktops have more than one Python installed (e.g. a Microsoft Store
    stub plus a real python.org install, or a 32-bit leftover next to a
    64-bit one) -- the launcher is the most reliable way to see all of them."""
    if not command_exists("py"):
        return []
    try:
        out = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    paths: list[str] = []
    for line in out.splitlines():
        m = re.search(r"[A-Za-z]:\\[^\r\n]*?python\.exe", line, re.IGNORECASE)
        if m and m.group(0) not in paths:
            paths.append(m.group(0))
    return paths


def candidate_rank_key(info: dict, path: str):
    """Lower is better. Penalizes (in order of severity): ARM64, 32-bit,
    Microsoft Store installs (known for sandboxing/pip quirks), and Python
    versions outside the range with broad ML-wheel coverage."""
    machine = info["machine"].lower()
    is_arm = "arm" in machine or "aarch64" in machine
    is_32 = info["bits"] == 32
    is_store = "windowsapps" in path.lower()
    try:
        major, minor = (int(p) for p in info["version"].split("."))
    except Exception:
        major, minor = (0, 0)
    out_of_safe_range = not ((3, 9) <= (major, minor) <= (3, 13))
    return (is_arm, is_32, is_store, out_of_safe_range, -(major * 100 + minor))


def pick_best_windows_python(current: str) -> str:
    """If multiple Pythons are registered with the 'py' launcher, prefer a
    64-bit, non-ARM, non-Store one in a well-supported version range over
    whatever 'python'/sys.executable happens to resolve to. This is the
    single biggest lever for 'it just works' compatibility across ordinary
    Windows desktops that have more than one Python installed."""
    current_info = python_platform_info(current)
    candidates = list_windows_python_candidates()
    if current not in candidates:
        candidates.append(current)

    scored = []
    for path in candidates:
        info = python_platform_info(path)
        if info:
            scored.append((candidate_rank_key(info, path), path, info))
    if not scored:
        return current

    scored.sort(key=lambda t: t[0])
    best_key, best_path, best_info = scored[0]
    current_key = candidate_rank_key(current_info, current) if current_info else None

    if current_key is not None and best_key < current_key and best_path != current:
        log(
            f"Ditemukan Python lain yang lebih cocok untuk paket ML: "
            f"{best_info['impl']} {best_info['version']} ({best_info['machine']}, {best_info['bits']}-bit) "
            f"di {best_path}"
        )
        log(f"Memakai interpreter itu untuk virtualenv (bukan {current}). "
            "Set PRANATARU_VENV_PYTHON untuk memaksa pilihan lain.")
        return best_path
    return current



def diagnose_pip_failure(python_bin: str, cwd: Path) -> None:
    """Give a specific, actionable diagnosis instead of leaving the person
    with a wall of pip/meson/compiler traceback. First figures out exactly
    which package(s) have no matching wheel for this Python/platform (a
    fast, no-compile check), then prioritizes the fix that's most likely to
    actually work based on the detected interpreter."""
    diagnose_python(python_bin)

    log("Mengecek paket mana yang tidak punya wheel biner untuk platform ini (tanpa compile, cepat)...")
    _, probe_output = run_capture_stream(
        [python_bin, "-m", "pip", "install", "--dry-run", "--only-binary=:all:", "-r", "requirements.txt"],
        cwd=cwd,
    )
    culprits = sorted(set(
        re.findall(r"No matching distribution found for ([A-Za-z0-9_.\-]+)", probe_output)
        + re.findall(r"Could not find a version that satisfies the requirement ([A-Za-z0-9_.\-]+)", probe_output)
    ))

    print()
    warn("========== RINGKASAN MASALAH ==========")
    if culprits:
        warn(f"Paket TANPA wheel biner untuk Python/platform ini: {', '.join(culprits)}")
        warn("(pip terpaksa compile paket ini dari source, dan gagal karena tidak ada compiler C++.)")
    else:
        warn("Tidak bisa memastikan paket spesifik dari pemeriksaan cepat; cek pesan 'error:' di log pip di atas.")

    info = python_platform_info(python_bin)
    is_arm = is_32 = False
    if info:
        machine = info["machine"].lower()
        is_arm = "arm" in machine or "aarch64" in machine
        is_32 = info["bits"] == 32

    warn("========== LANGKAH PERBAIKAN ==========")
    step = 1
    if is_arm:
        warn(f"{step}. [PALING MUNGKIN PENYEBABNYA] Python ini ARM64. Uninstall, lalu install ulang dari "
             "https://python.org/downloads/ dan PILIH \"Windows installer (64-bit)\" (AMD64), BUKAN ARM64.")
        step += 1
    elif is_32:
        warn(f"{step}. [PALING MUNGKIN PENYEBABNYA] Python ini 32-bit. Uninstall, lalu install ulang dari "
             "https://python.org/downloads/ dan PILIH \"Windows installer (64-bit)\".")
        step += 1
    else:
        warn(f"{step}. Pastikan Python 64-bit versi 3.11 atau 3.12 terpasang (cakupan wheel ML paling luas): "
             "https://python.org/downloads/ -> \"Windows installer (64-bit)\"")
        step += 1

    warn(f"{step}. Hapus folder virtualenv lama yang gagal: {AI_VENV}")
    step += 1
    warn(f'{step}. Jalankan lagi dengan interpreter yang benar, contoh (Command Prompt):')
    warn('   set PRANATARU_VENV_PYTHON=py -3.11')
    warn('   python pranataru.py')
    warn(f'   Atau PowerShell:  $env:PRANATARU_VENV_PYTHON="py -3.11"; python pranataru.py')
    step += 1

    if command_exists("winget"):
        warn(f"{step}. ALTERNATIF (kalau Python 64-bit normal tapi tetap gagal): install compiler C++ lewat "
             "winget. Buka terminal sebagai Administrator lalu jalankan:")
        warn('   winget install --id Microsoft.VisualStudio.2022.BuildTools --override '
             '"--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools"')
        warn("   (unduhan besar, ~5-6GB; tunggu sampai selesai, lalu jalankan pranataru.py lagi)")
    else:
        warn(f"{step}. ALTERNATIF (kalau Python 64-bit normal tapi tetap gagal): install \"Build Tools for "
             "Visual Studio\" manual dari https://visualstudio.microsoft.com/visual-cpp-build-tools/ dan "
             'centang workload "Desktop development with C++" saat instalasi, lalu jalankan pranataru.py lagi.')
    step += 1

    warn(f"{step}. Kalau masih gagal juga: kirim log pip lengkap di atas (terutama baris yang berisi 'error:') "
         f"beserta paket yang bermasalah ({', '.join(culprits) if culprits else 'tidak diketahui dari pemeriksaan'}).")


def ensure_python_deps() -> None:
    global PYTHON_BIN
    PYTHON_BIN = resolve_python_bin()
    if not PYTHON_BIN.exists():
        venv_cmd = VENV_PYTHON_CMD
        if IS_WINDOWS and not VENV_PYTHON_EXPLICIT and len(VENV_PYTHON_CMD) == 1:
            venv_cmd = [pick_best_windows_python(VENV_PYTHON_CMD[0])]
        diagnose_python(venv_cmd[0])
        log(f"Creating Python virtualenv: {AI_VENV}")
        run_visible([*venv_cmd, "-m", "venv", str(AI_VENV)])
        PYTHON_BIN = resolve_python_bin()

    check = subprocess.run(
        [str(PYTHON_BIN), "-c", "import fastapi, sklearn, pandas, httpx, PIL, ee, torch, transformers"],
        capture_output=True,
    )
    if FORCE_INSTALL or check.returncode != 0:
        log("Installing Python dependencies...")
        subprocess.run([str(PYTHON_BIN), "-m", "ensurepip", "--upgrade"], capture_output=True)
        run_visible([str(PYTHON_BIN), "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel"], cwd=AI_DIR)

        rc, _output = run_capture_stream(
            [str(PYTHON_BIN), "-m", "pip", "install", "--prefer-binary", "-r", "requirements.txt"],
            cwd=AI_DIR,
        )
        if rc != 0:
            warn("Install dependencies Python gagal (lihat error pip di atas).")
            diagnose_pip_failure(str(PYTHON_BIN), AI_DIR)
            raise SystemExit(rc)
    else:
        log("Python dependencies sudah terpasang. Skip install.")


def ensure_node_deps(directory: Path, label: str) -> None:
    if FORCE_INSTALL or not (directory / "node_modules").is_dir():
        log(f"Installing {label} dependencies...")
        run_visible(["npm", "install"], cwd=directory)
    else:
        log(f"{label} dependencies sudah terpasang. Skip npm install.")


def ensure_ai_env() -> None:
    if not (AI_DIR / ".env").is_file():
        shutil.copyfile(AI_DIR / ".env.example", AI_DIR / ".env")
        log("Created pranataru-ai/.env from example.")


def ensure_backend_env() -> None:
    if not (BE_DIR / ".env").is_file():
        shutil.copyfile(BE_DIR / ".env.example", BE_DIR / ".env")
        log("Created pranataru-server/.env from example.")


def ensure_rf_model() -> None:
    model = AI_DIR / "app" / "models" / "model.pkl"
    meta = AI_DIR / "app" / "models" / "metadata.pkl"
    if not model.is_file() or not meta.is_file():
        log("RF model missing; creating bootstrap model...")
        run_visible(
            [str(PYTHON_BIN), "-c", "from app.services.bootstrap import ensure_local_artifacts; ensure_local_artifacts()"],
            cwd=AI_DIR,
        )
    else:
        log("RF model sudah ada. Skip bootstrap.")


def ensure_data_sources() -> None:
    if SKIP_DATA_FETCH:
        warn("Skipping BMKG/GEE data fetch (PRANATARU_SKIP_DATA_FETCH=1).")
        return

    if not (AI_DIR / "data" / "bmkg_pm25_historical.csv").is_file():
        log("Fetching BMKG data...")
        try:
            run_visible([str(PYTHON_BIN), "training/fetch_bmkg_data.py"], cwd=AI_DIR)
        except SystemExit:
            warn("BMKG fetch failed; app can still use fallback/sample data.")

    if not (AI_DIR / "data" / "station_ndvi.json").is_file():
        log("Fetching NDVI data...")
        try:
            run_visible([str(PYTHON_BIN), "training/fetch_gee_ndvi.py"], cwd=AI_DIR)
        except SystemExit:
            warn("NDVI fetch failed; app can still use fallback/sample data.")


def ensure_llm_model() -> None:
    global LLM_STATUS
    if SKIP_LLM or LLM_PROVIDER == "template":
        warn("Skipping local LLM server; AI orchestrator will use fallback template if needed.")
        LLM_STATUS = "skipped"
        return

    if LLM_PROVIDER not in ("llama_cpp", "openai_compat"):
        warn(f"LLM provider is '{LLM_PROVIDER}'; pranataru.py only auto-starts llama.cpp/openai_compat providers.")
        LLM_STATUS = f"external:{LLM_PROVIDER}"
        return

    debug(f"Checking LLM model at: {LLM_MODEL_PATH.resolve()}")
    if model_already_downloaded(LLM_MODEL_PATH, LLM_MODEL_URL):
        log(f"LLM model sudah ada dan lengkap: {LLM_MODEL_PATH.name} ({LLM_MODEL_PATH.stat().st_size // (1024 * 1024)}MB). Skip download.")
    elif LLM_MODEL_PATH.is_file() and LLM_MODEL_PATH.stat().st_size > 500 * 1024 * 1024:
        # File exists (e.g. downloaded by an older version of this script) but
        # has no .ok marker yet. Trust a reasonably large file instead of
        # re-downloading gigabytes again, and write the marker for next time.
        size = LLM_MODEL_PATH.stat().st_size
        log(f"LLM model ditemukan tanpa marker ({LLM_MODEL_PATH.name}, {size // (1024 * 1024)}MB); menandai sebagai lengkap.")
        marker_path(LLM_MODEL_PATH).write_text(str(size))
    elif not LLM_MODEL_PATH.is_file():
        if LLM_MODEL_URL:
            log(f"Downloading LLM model to {LLM_MODEL_PATH} ...")
            log(f"Model source: {LLM_MODEL_URL}")
            warn("Download GGUF sekitar 5.3GB; ini bisa makan waktu cukup lama.")
            if download_file(LLM_MODEL_URL, LLM_MODEL_PATH):
                log("LLM model downloaded.")
            else:
                warn("Download model gagal. PranaTaru tetap jalan; reasoning akan fallback kalau llama.cpp server tidak tersedia.")
                LLM_STATUS = "fallback:download-failed"
                return
        else:
            warn(f"LLM model GGUF belum ditemukan: {LLM_MODEL_PATH}")
            warn("Set PRANATARU_LLM_MODEL_PATH ke file GGUF kamu, atau set PRANATARU_LLM_MODEL_URL untuk auto-download.")
            warn("PranaTaru tetap jalan; reasoning akan fallback kalau llama.cpp server tidak tersedia.")
            LLM_STATUS = "fallback:no-model"
            return
    else:
        # File exists but is small/suspicious and has no marker: likely a
        # leftover from a failed download. Remove it and try again.
        warn(f"File model di {LLM_MODEL_PATH} tampak tidak lengkap/rusak; menghapus dan mengunduh ulang.")
        LLM_MODEL_PATH.unlink(missing_ok=True)
        if LLM_MODEL_URL:
            if download_file(LLM_MODEL_URL, LLM_MODEL_PATH):
                log("LLM model downloaded.")
            else:
                warn("Download model gagal. PranaTaru tetap jalan; reasoning akan fallback kalau llama.cpp server tidak tersedia.")
                LLM_STATUS = "fallback:download-failed"
                return
        else:
            LLM_STATUS = "fallback:no-model"
            return

    if port_in_use(LLM_PORT):
        log(f"LLM server already running on port {LLM_PORT}.")
        LLM_STATUS = "running:existing"
        return

    if not ensure_llama_server():
        warn("llama-server tidak ditemukan dan auto-build gagal. Jalankan model server manual kalau perlu.")
        warn(f'Contoh: llama-server -m "{LLM_MODEL_PATH}" --host 127.0.0.1 --port {LLM_PORT} -ngl 999')
        LLM_STATUS = "fallback:no-llama-server"
        return

    log(f"Starting llama.cpp server on port {LLM_PORT}...")
    llama_env = os.environ.copy()
    llama_bin_dir = str(Path(LLAMA_SERVER_CMD).resolve().parent)
    for lib_var in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        existing_lib = llama_env.get(lib_var, "")
        llama_env[lib_var] = f"{llama_bin_dir}:{existing_lib}" if existing_lib else llama_bin_dir

    server_args_str = env("PRANATARU_LLAMA_SERVER_ARGS", "")
    server_args = server_args_str.split() if server_args_str else [
        "--ctx-size", "2560", "--parallel", "1",
        "--batch-size", "256", "--ubatch-size", "128",
        "--flash-attn", "on", "-ctk", "q8_0", "-ctv", "q8_0",
    ]
    device_arg = env("PRANATARU_LLAMA_DEVICE", "").strip()
    gpu_vram_mib: int | None = None
    if not device_arg and "--device" not in server_args and "-dev" not in server_args:
        try:
            dev_probe = subprocess.run(
                [LLAMA_SERVER_CMD, "--list-devices"],
                capture_output=True, text=True, timeout=10, env=llama_env,
            )
            for line in (dev_probe.stdout + "\n" + dev_probe.stderr).splitlines():
                m = re.match(r"\s*(Vulkan\d+|CUDA\d+|ROCm\d+):\s*(.+)", line)
                if m and any(k in m.group(2).upper() for k in ("NVIDIA", "RTX", "GTX", "RADEON RX")):
                    device_arg = m.group(1)
                    vm = re.search(r"\((\d+)\s*MiB", m.group(2))
                    if vm:
                        gpu_vram_mib = int(vm.group(1))
                    log(f"Memilih GPU diskrit untuk llama.cpp: {device_arg} ({m.group(2).strip()})")
                    break
        except Exception:
            pass
    device_flags = ["--device", device_arg] if device_arg else []
    gpu_layers = env("PRANATARU_LLM_GPU_LAYERS", "").strip()
    if not gpu_layers:
        # On 6GB GPUs, leave ~1GB headroom to avoid slow PCIe shared-VRAM thrashing.
        if gpu_vram_mib is not None and gpu_vram_mib <= 6500:
            gpu_layers = "30"
            log(f"GPU VRAM {gpu_vram_mib} MiB terdeteksi -> memakai -ngl {gpu_layers} agar cepat dan tidak overflow ke RAM.")
        else:
            gpu_layers = "auto"

    cmd = [
        LLAMA_SERVER_CMD,
        "-m", str(LLM_MODEL_PATH),
        "--alias", LLM_MODEL_NAME,
        "--host", "127.0.0.1",
        "--port", LLM_PORT,
        *device_flags,
        "-ngl", gpu_layers,
        "--reasoning", env("PRANATARU_LLAMA_REASONING", "off"),
        "--reasoning-format", env("PRANATARU_LLAMA_REASONING_FORMAT", "none"),
        *server_args,
    ]
    log_path = LOG_DIR / "pranataru-llm.log"
    proc, fh = spawn(cmd, log_path, env_vars=llama_env)
    time.sleep(3)
    if proc.poll() is None and wait_http(
        "LLM server", f"http://127.0.0.1:{LLM_PORT}/health", proc, LLM_STARTUP_ATTEMPTS
    ) == 0:
        RUNNING.append(("llm", proc, fh))
        LLM_STATUS = "running:started"
        log(f"LLM server running (log: {log_path}).")
    else:
        warn("LLM server failed. App will use fallback.")
        tail_log(log_path)
        stop_process(proc, "llm")
        fh.close()
        LLM_STATUS = "fallback:start-failed"


def setup_backend_db() -> None:
    log("Preparing backend database...")
    db_args = [] if VERBOSE else ["--quiet"]
    run_visible(["node", "src/database/migrate.js", *db_args], cwd=BE_DIR)

    count_script = (
        "import db from './src/database/connection.js'; let count = 0; "
        "try { count = db.prepare('SELECT COUNT(*) AS count FROM locations').get()?.count ?? 0; } catch {} "
        "console.log(count); db.close();"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", count_script],
        cwd=str(BE_DIR), capture_output=True, text=True,
    )
    raw = (result.stdout or "0").strip()
    location_count = int(raw) if raw.isdigit() else 0

    if RESET_DB:
        warn("Resetting backend demo data (PRANATARU_RESET_DB=1).")
        run_visible(["node", "src/database/seed.js", *db_args], cwd=BE_DIR)
    elif SKIP_SEED:
        warn("Skipping backend seed (PRANATARU_SKIP_SEED=1).")
    elif location_count == 0:
        log("Backend database is empty; seeding sample data...")
        run_visible(["node", "src/database/seed.js", *db_args], cwd=BE_DIR)
    else:
        log(f"Backend database sudah siap ({location_count} locations). Skip seed.")


# --------------------------------------------------------------------------
# Service launchers
# --------------------------------------------------------------------------

def start_ai_server() -> None:
    log(f"Starting AI Server on port {AI_PORT}...")
    log_path = LOG_DIR / "pranataru-ai.log"
    proc, fh = spawn(
        [str(PYTHON_BIN), "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", AI_PORT],
        log_path, cwd=AI_DIR,
    )
    RUNNING.append(("ai", proc, fh))
    if wait_http("AI server", f"http://127.0.0.1:{AI_PORT}/api/v1/health", proc, AI_STARTUP_ATTEMPTS) != 0:
        fail_service("AI server failed", log_path)
    log(f"AI server running (log: {log_path}).")


def start_backend() -> None:
    kill_port(BE_PORT)
    log(f"Starting backend on port {BE_PORT}...")
    log_path = LOG_DIR / "pranataru-be.log"
    proc, fh = spawn(["node", "src/server.js"], log_path, cwd=BE_DIR)
    RUNNING.append(("be", proc, fh))
    if wait_http("Backend", f"http://127.0.0.1:{BE_PORT}/api/v1/health", proc, 30) != 0:
        fail_service("Backend failed", log_path)
    log(f"Backend running (log: {log_path}).")


def start_frontend() -> None:
    log(f"Starting frontend on port {FE_PORT}...")
    log_path = LOG_DIR / "pranataru-fe.log"
    proc, fh = spawn(["npx", "vite", "--host", "0.0.0.0", "--port", FE_PORT], log_path, cwd=FE_DIR)
    RUNNING.append(("fe", proc, fh))
    if wait_http("Frontend", f"http://127.0.0.1:{FE_PORT}", proc, 30) != 0:
        fail_service("Frontend failed", log_path)
    log(f"Frontend running (log: {log_path}).")


def wait_for_services() -> None:
    if not RUNNING:
        return
    while True:
        for name, proc, _fh in RUNNING:
            if proc is not None and proc.poll() is not None:
                warn(f"Service '{name}' berhenti. PranaTaru akan cleanup; cek log di {LOG_DIR}{os.sep}pranataru-*.log.")
                sys.exit(proc.returncode or 1)
        time.sleep(2)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> None:
    if any(a in ("-h", "--help") for a in sys.argv[1:]):
        usage()
        return

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        try:
            signal.signal(signal.SIGTERM, handle_signal)
        except Exception:
            pass
    atexit.register(cleanup)

    print("+======================================+")
    print("|        PranaTaru - Starter            |")
    print("+======================================+")

    require_command("node")
    require_command("npm")
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    debug("Clearing app ports...")
    kill_port(AI_PORT)
    kill_port(BE_PORT)
    kill_port(FE_PORT)

    ensure_ai_env()
    ensure_backend_env()
    ensure_python_deps()
    ensure_node_deps(BE_DIR, "backend")
    ensure_node_deps(FE_DIR, "frontend")
    ensure_data_sources()
    ensure_rf_model()
    setup_backend_db()
    ensure_llm_model()

    start_ai_server()
    start_backend()
    start_frontend()

    print()
    print("+======================================+")
    print("|     PranaTaru - ALL RUNNING            |")
    print("|                                        |")
    print(f"|   Dashboard: http://localhost:{FE_PORT}")
    print(f"|   BE API:    http://localhost:{BE_PORT}/api/v1")
    print(f"|   AI API:    http://localhost:{AI_PORT}/api/v1")
    print(f"|   LLM:       {LLM_STATUS} ({LLM_PROVIDER} @ :{LLM_PORT})")
    print("|                                        |")
    print(f"|   Logs: {LOG_DIR}{os.sep}pranataru-*.log")
    print("|   Tekan Ctrl+C untuk stop              |")
    print("+======================================+")

    wait_for_services()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except KeyboardInterrupt:
        sys.exit(130)
