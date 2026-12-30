"""Everything that differs between Linux, Windows and macOS, in one place."""
import ctypes
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys

WINDOWS, MAC = sys.platform in ("win32", "cygwin"), sys.platform == "darwin"
LINUX = not WINDOWS and not MAC
FONT = "Consolas" if WINDOWS else "Menlo" if MAC else "monospace"
# Without this, each program Joe starts would flash a black window on Windows.
QUIETLY = {"creationflags": 0x08000000} if WINDOWS else {}
if WINDOWS:  # the programs that came with Joe's Python, such as the one that reads PDF files
    os.environ["PATH"] = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
    # Last, because some of these have the same names as Windows' own programs.
    os.environ["PATH"] += os.pathsep + os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(sys.executable))), "usr", "bin")  # git


def state_dir():
    """For things that only matter while Joe runs. The same folder as in hook.py, which can't import this."""
    base = os.environ.get("XDG_RUNTIME_DIR") or os.path.expanduser("~/.cache")
    path = os.path.join(base, "joemascot")
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def lock(file, wait=True):
    """Hold a file until it is closed. OSError if another program has it and wait is off."""
    if WINDOWS:
        import msvcrt
        file.seek(0)
        while True:
            try:
                return msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                if not wait:
                    raise
                import time
                time.sleep(0.1)
    import fcntl
    fcntl.flock(file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))


def show(target):
    """Open a folder or a web page with the program you use for it."""
    if WINDOWS:
        os.startfile(target)
    else:
        subprocess.Popen(["open" if MAC else "xdg-open", target], stdin=subprocess.DEVNULL)


# --- memory and processor -----------------------------------------------------
class MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (name, ctypes.c_uint64) for name in ("total", "free", "page_total", "page_free", "virtual", "virtual_free", "extended")]


def windows_memory():
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status


def mac_free(text):
    """Bytes that macOS can give to a program, from what vm_stat prints."""
    size = int(re.search(r"page size of (\d+)", text)[1])
    pages = dict(re.findall(r"Pages ([\w -]+):\s+(\d+)", text))
    return size * sum(int(pages.get(kind, 0)) for kind in ("free", "inactive", "speculative", "purgeable"))


def free_memory():
    """In MB."""
    if WINDOWS:
        return windows_memory().free >> 20
    if MAC:
        return mac_free(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout) >> 20
    with open("/proc/meminfo") as f:
        return next(int(line.split()[1]) // 1024 for line in f if line.startswith("MemAvailable"))


def total_memory():
    """In MB."""
    if WINDOWS:
        return windows_memory().total >> 20
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >> 20


def threads():
    """Half of the processor, so that the laptop stays usable while Joe thinks."""
    return max(1, min(8, (os.cpu_count() or 2) // 2))


# --- the AI engine ------------------------------------------------------------
# It listens on a private socket file. Python can't use those on Windows, so there it listens on this computer
# only (127.0.0.1) with a random password, and the "socket file" holds the port and that password.
def engine_address(path):
    """What to add to the engine's command and its environment so that it listens at path."""
    if os.path.exists(path):
        os.remove(path)
    if not WINDOWS:
        return ["--host", path], {}
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    key = secrets.token_hex(16)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([port, key], f)
    return ["--host", "127.0.0.1", "--port", str(port)], {"LLAMA_API_KEY": key}


def connect(path, timeout):
    """A connection to the engine, and the headers it wants."""
    if not WINDOWS:
        link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        link.settimeout(timeout)
        link.connect(path)
        return link, {}
    try:
        with open(path, encoding="utf-8") as f:
            port, key = json.load(f)
    except ValueError:
        raise OSError("no address yet") from None
    return socket.create_connection(("127.0.0.1", port), timeout), {"Authorization": f"Bearer {key}"}


def start_engine(command, extra):
    """Start it politely, and so that it never outlives Joe, even if Joe crashes."""
    nothing = subprocess.DEVNULL
    given = {"stdin": nothing, "stdout": nothing, "stderr": nothing, "env": {**os.environ, **extra}}
    if WINDOWS:
        process = subprocess.Popen(command, creationflags=0x08000000 | 0x4000, **given)  # no window, below normal priority
        tie(process)
        return process
    if MAC:
        # This small script watches Joe, and stops the engine when he is gone.
        watch = 'joe=$1; shift; nice -n 5 "$@" & e=$!; while kill -0 $joe 2>/dev/null && kill -0 $e 2>/dev/null; do sleep 1; done; kill $e'
        return subprocess.Popen(["/bin/sh", "-c", watch, "joe", str(os.getpid()), *command], start_new_session=True, **given)
    libc = ctypes.CDLL(None)

    def with_joe():
        os.nice(5)
        libc.prctl(1, signal.SIGTERM)
    return subprocess.Popen(command, start_new_session=True, preexec_fn=with_joe, **given)


def stop_engine(process):
    try:
        os.killpg(process.pid, signal.SIGTERM) if MAC else process.terminate()
        process.wait(2)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL) if MAC else process.kill()
        process.wait()
    except ProcessLookupError:
        pass


job = None


def tie(process):
    """Windows ends everything in a "job" when the last program that holds the job is gone. Joe holds it."""
    global job
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    kernel.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    if job is None:
        made = kernel.CreateJobObjectW(None, None)
        limits = (ctypes.c_byte * 144)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on 64 bit
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000  # KILL_ON_JOB_CLOSE
        kernel.SetInformationJobObject(made, 9, limits, 144)
        job = made
    kernel.AssignProcessToJobObject(job, int(process._handle))
