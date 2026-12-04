---
type: regex
target: {source: file, path: hardware/pixel_badge/board.py}
match: not_contains
flags: m
---

^[^#\n]*(HEAT_FAIL_C|HEAT_WARN_C|IPC_CHECKS|heating)
