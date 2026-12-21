"""Work on uploaded files in a child process, so a crash, a hang or a runaway allocation ends there.

PDFium is C++ and reads files from strangers. A file that crashes it would otherwise take the whole service down,
and after a restart the same job would run again and take it down again. In a child, a crash is one failed file.
"""

from __future__ import annotations

import multiprocessing
import resource
import threading
import time

_context = multiprocessing.get_context("forkserver")
# Children start from a small server process that has already imported the PDF code, not from this one, which holds
# the models, the database pool and many threads.
_context.set_forkserver_preload(["oddclause.pdf"])
_lock = threading.Lock()


class Failed(Exception):
    """The child did not finish: it crashed, ran out of time, or ran out of memory."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


def run(target, *args, seconds: float, memory_mb: int, on_note=None):
    """Call `target(*args, note)` in a child and return what it returns. Exceptions it raises are raised here.

    `note` lets the child report progress; each call reaches `on_note` in this process.
    """
    recv, send = _context.Pipe(duplex=False)
    with _lock:   # starting the server process is not thread safe the first time
        child = _context.Process(target=_child, args=(target, args, send, seconds, memory_mb), daemon=True)
        child.start()
    send.close()
    deadline = time.monotonic() + seconds
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise Failed("timeout")
            if not recv.poll(min(left, 0.5)):
                if not child.is_alive() and not recv.poll(0):
                    raise Failed("crashed")
                continue
            try:
                kind, value = recv.recv()
            except EOFError:
                raise Failed("crashed") from None
            if kind == "note":
                if on_note:
                    on_note(*value)
            elif kind == "done":
                return value
            elif kind == "memory":
                raise Failed("memory")
            else:
                raise value
    finally:
        if child.is_alive():
            child.kill()
        child.join(2)
        recv.close()


def _child(target, args, send, seconds: float, memory_mb: int) -> None:
    limit = memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    cpu = int(seconds) + 5
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 5))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        send.send(("done", target(*args, lambda *note: send.send(("note", note)))))
    except MemoryError:
        send.send(("memory", None))
    except Exception as e:  # noqa: BLE001
        try:
            send.send(("raised", e))
        except Exception:  # noqa: BLE001  (an exception that can't be pickled)
            send.send(("raised", RuntimeError(type(e).__name__)))
    finally:
        send.close()
