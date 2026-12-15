"""OpenTelemetry spans for Phoenix, mirrored into the answer so the page can show its own trace.

Contract text is never put on a span. Phoenix sees timings, counts and scores only.
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from functools import lru_cache

from opentelemetry import trace

from .config import settings

log = logging.getLogger(__name__)


@lru_cache(1)
def tracer():
    if settings.phoenix:
        try:
            from phoenix.otel import register
            provider = register(project_name="clauselight", endpoint=settings.phoenix, batch=True,
                                set_global_tracer_provider=True, verbose=False)
            return provider.get_tracer("clauselight")
        except Exception as e:  # noqa: BLE001
            log.warning("tracing disabled: %s", e)
    return trace.get_tracer("clauselight")


@contextmanager
def step(name: str, kind: str = "CHAIN", sink: list | None = None):
    """Time a step. The yielded dict collects details for the span and for `sink`."""
    info: dict = {}
    t0 = time.perf_counter()
    with tracer().start_as_current_span(name, attributes={"openinference.span.kind": kind}) as sp:
        try:
            yield info
        finally:
            ms = round((time.perf_counter() - t0) * 1000)
            for k, v in info.items():
                if isinstance(v, (str, int, float, bool)):
                    sp.set_attribute(k, v)
            if sink is not None:
                sink.append({"step": name, "ms": ms, **info})
