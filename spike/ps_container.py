#!/usr/bin/env python3
"""Lista processos rodando no container (run_spike vivo?)."""
import os

for p in os.listdir("/proc"):
    if not p.isdigit():
        continue
    try:
        cmd = open(f"/proc/{p}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
        if "run_spike" in cmd or "Xvfb" in cmd:
            print(p, cmd[:140])
    except Exception:  # noqa: BLE001
        pass
