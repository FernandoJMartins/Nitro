#!/usr/bin/env python3
"""Gera avatar.jpg de teste (320x320) — só para o spike ter uma foto válida."""
from PIL import Image, ImageDraw

tam = 320
img = Image.new("RGB", (tam, tam), (34, 34, 34))
d = ImageDraw.Draw(img)
for i in range(tam):
    cor = (60 + i * 60 // tam, 80, 140 + i * 90 // tam)
    d.line([(0, i), (tam, i)], fill=cor)
d.ellipse([tam // 4, tam // 4, 3 * tam // 4, 3 * tam // 4], fill=(240, 240, 240))
d.ellipse([tam // 4 + 6, tam // 4 + 6, 3 * tam // 4 - 6, 3 * tam // 4 - 6], outline=(90, 90, 200), width=8)
d.text((tam // 2 - 28, tam // 2 - 30), "SPIKE", fill=(30, 30, 90))
img.save("avatar.jpg", quality=92)
print("avatar.jpg gerado", img.size)
