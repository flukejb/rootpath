"""Runs the practice machine: one rootless Podman container with a real shell."""
import asyncio
import fcntl
import hashlib
import os
import pty
import re
import signal
import struct
import termios

from .config import CONTAINER, IMAGE, LAB_DIR

# SYS_ADMIN and NET_ADMIN apply only inside the container's own user and network
# namespaces. That holds for rootless Podman, which is why start() insists on it.
RUN_ARGS = [
    "--hostname", "lab", "--systemd=always", "--network", "none",
    "--cap-add", "NET_ADMIN,NET_RAW,SYS_PTRACE,SYS_ADMIN",
    "--security-opt", "unmask=/proc/sys",
    "--add-host", "web.lab:10.20.0.1",
    "--pids-limit", "512",
]
MEMORY = os.environ.get("LAB_MEMORY", "1g")
SCROLLBACK = 256 * 1024


class LabError(Exception):
    pass


async def podman(*args, stdin=None, timeout=60):
    try:
        proc = await asyncio.create_subprocess_exec(
            "podman", *args,
            stdin=asyncio.subprocess.PIPE if stdin is not None else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        raise LabError("Podman is not installed. On Ubuntu: sudo apt install podman") from None
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise LabError(f"podman {args[0]} took longer than {timeout}s") from None
    return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")


def image_ref():
    digest = hashlib.sha256()
    for path in sorted(p for p in LAB_DIR.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(LAB_DIR)).encode() + b"\0" + path.read_bytes())
    return f"{IMAGE}:{digest.hexdigest()[:12]}"


class Lab:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.terminal = None
        self.status = "stopped"
        self.detail = ""

    async def ensure(self):
        """Make sure the container is up. Safe to call often."""
        async with self.lock:
            code, out, _ = await podman("inspect", "-f", "{{.State.Running}}", CONTAINER)
            if code == 0 and out.strip() == "true":
                self.status = "ready"
                return
            try:
                if code == 0:
                    self.status = "starting"
                    await self._must("start", CONTAINER)
                    await self._booted()
                else:
                    await self._create()
                self.status, self.detail = "ready", ""
            except LabError as err:
                self.status, self.detail = "error", str(err)
                raise

    async def _must(self, *args, **kw):
        code, out, err = await podman(*args, **kw)
        if code:
            raise LabError((err or out).strip()[-600:] or f"podman {args[0]} failed")
        return out

    async def _create(self):
        rootless = (await self._must("info", "-f", "{{.Host.Security.Rootless}}")).strip()
        if rootless != "true":
            raise LabError("Run this as a normal user, not root: the lab needs rootless Podman.")
        ref = image_ref()
        code, _, _ = await podman("image", "exists", ref)
        if code:
            self.status = "building"
            self.detail = "Building the practice machine. This happens once and takes a few minutes."
            await self._must("build", "-t", ref, str(LAB_DIR), timeout=1800)
        self.status, self.detail = "starting", ""
        limits = ["--memory", MEMORY] if MEMORY != "0" else []
        await self._must("run", "-d", "--name", CONTAINER, *RUN_ARGS, *limits, ref)
        await self._booted()

    async def _booted(self):
        for _ in range(60):
            code, out, _ = await podman(
                "exec", CONTAINER, "systemctl", "is-active", "lab-net", "lab-web", timeout=15)
            if code == 0:
                return
            await asyncio.sleep(0.5)
        raise LabError("The practice machine started but did not finish booting.")

    async def reset(self):
        async with self.lock:
            if self.terminal:
                self.terminal.close()
                self.terminal = None
            await self._must("rm", "-f", "-t", "1", "--ignore", CONTAINER)
        await self.ensure()

    async def script(self, body, timeout=25):
        """Run a bash script as root inside the lab, fed on stdin."""
        return await podman(
            "exec", "-i", "-w", "/home/student", "-e", "H=/home/student", CONTAINER,
            "bash", "-s", stdin=body.encode(), timeout=timeout)

    def get_terminal(self, cols=100, rows=30):
        if self.terminal is None or self.terminal.closed:
            self.terminal = Terminal(cols, rows)
        return self.terminal


class Terminal:
    """A shell on a pty. It outlives page reloads and replays recent output."""

    def __init__(self, cols, rows):
        self.closed = False
        self.buffer = bytearray()
        self.listeners = set()
        self.fd, child = pty.openpty()
        self.resize(cols, rows)
        self.pid = os.fork()
        if self.pid == 0:
            try:
                os.setsid()
                fcntl.ioctl(child, termios.TIOCSCTTY, 0)
                for fd in (0, 1, 2):
                    os.dup2(child, fd)
                os.closerange(3, 256)
                os.execvp("podman", [
                    "podman", "exec", "-it", "-u", "student", "-w", "/home/student",
                    "-e", "TERM=xterm-256color", "-e", "USER=student", "-e", "LOGNAME=student",
                    "-e", "COLORTERM=truecolor", CONTAINER, "bash"])
            finally:
                os._exit(127)
        os.close(child)
        os.set_blocking(self.fd, False)
        asyncio.get_running_loop().add_reader(self.fd, self._read)

    def _read(self):
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self.close()
            return
        self.buffer += data
        if len(self.buffer) > SCROLLBACK:
            cut = self.buffer.find(b"\n", len(self.buffer) - SCROLLBACK)
            del self.buffer[:cut + 1 if cut >= 0 else len(self.buffer) - SCROLLBACK]
        for listener in list(self.listeners):
            listener(data)

    def replay(self):
        # Drop "command finished" marks, so a reload does not trigger old checks.
        return re.sub(rb"\x1b\]7777;[^\x07]*\x07", b"", bytes(self.buffer))

    def write(self, data):
        view = memoryview(data)
        while view and not self.closed:
            try:
                view = view[os.write(self.fd, view):]
            except BlockingIOError:
                # The shell is not reading. Hand the rest over when it does.
                rest = bytes(view)
                asyncio.get_running_loop().call_later(0.02, self.write, rest)
                return
            except OSError:
                self.close()

    def resize(self, cols, rows):
        cols, rows = max(10, min(cols, 500)), max(4, min(rows, 300))
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def close(self):
        if self.closed:
            return
        self.closed = True
        asyncio.get_running_loop().remove_reader(self.fd)
        os.close(self.fd)
        try:
            os.kill(self.pid, signal.SIGHUP)
        except ProcessLookupError:
            pass
        asyncio.get_running_loop().run_in_executor(None, self._reap)
        for listener in list(self.listeners):
            listener(None)

    def _reap(self):
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass
