"""Optional live feed for demos: when AUTOSE_LIVE names a file, steps append one JSON line per event to it
(the locating agent's and the fixer's tool calls, as they happen). Observability only: unset, nothing is written,
and nothing here changes what the pipeline does."""
from __future__ import annotations

import json
import os
import time


def emit(kind: str, **data) -> None:
    path = os.environ.get("AUTOSE_LIVE")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "kind": kind, **data}, default=str)[:20000] + "\n")
    except OSError:
        pass


class LiveLog(list):
    """A list that also emits every item appended to it (the agents' trajectory log)."""

    def __init__(self, kind: str):
        super().__init__()
        self.kind = kind

    def append(self, item) -> None:
        super().append(item)
        emit(self.kind, **(item if isinstance(item, dict) else {"item": item}))
