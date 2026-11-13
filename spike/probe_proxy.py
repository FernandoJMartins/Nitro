#!/usr/bin/env python3
"""Smoke test do proxy: abre o Chromium pelo proxy e mostra o IP de saída."""
import json
import sys

sys.path.insert(0, ".")
from run_spike import proxy_dict  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

cfg = json.load(open("config.json"))
pd = proxy_dict(cfg.get("proxy", ""))
print("proxy:", (pd or {}).get("server", "(direto)"))
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--no-sandbox"], proxy=pd)
    ctx = b.new_context()
    pg = ctx.new_page()
    pg.goto("https://api.ipify.org?format=json", timeout=30000)
    print("IP de saída:", pg.inner_text("body"))
    b.close()
