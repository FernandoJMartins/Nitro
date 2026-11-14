#!/usr/bin/env python3
"""Últimos commits do signup.py e a release mais nova do fork subzeroid/instagrapi."""
import json

import requests

base = "https://api.github.com/repos/subzeroid/instagrapi"
print("== commits recentes em mixins/signup.py ==")
r = requests.get(base + "/commits?path=instagrapi/mixins/signup.py&per_page=6", timeout=20)
for c in r.json():
    print(c["sha"][:10], c["commit"]["committer"]["date"], "-", c["commit"]["message"].splitlines()[0][:70])
print("== última release ==")
r = requests.get(base + "/releases/latest", timeout=20)
if r.ok:
    d = r.json()
    print(d.get("tag_name"), d.get("published_at"), "-", (d.get("name") or "")[:60])
else:
    print("sem release", r.status_code)
print("== commits do master recentes ==")
r = requests.get(base + "/commits?per_page=5", timeout=20)
for c in r.json():
    print(c["sha"][:10], c["commit"]["committer"]["date"], "-", c["commit"]["message"].splitlines()[0][:70])
