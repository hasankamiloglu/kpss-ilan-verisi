"""Teşhis 14: ilan.gov.tr SPA'nın API uç noktasını bul."""
import re
from analiz import Nazik
nz = Nazik()
r = nz.get("https://www.ilan.gov.tr/ilan/kategori/9/personel-alimi")
srcs = re.findall(r'<script[^>]+src="([^"]+)"', r.text)
print("scripts:", srcs)
for s in srcs:
    u = s if s.startswith("http") else "https://www.ilan.gov.tr/" + s.lstrip("/")
    try:
        j = nz.get(u).text
    except Exception as e:
        print(u, "HATA", e); continue
    print(u, len(j))
    for m in set(re.findall(r'["\'`]((?:https?:)?//[^"\'` ]*api[^"\'` ]*|/?api/[^"\'` ]{3,80})["\'`]', j)):
        print("  API?", m[:140])
    for m in list(set(re.findall(r'(?:ads?|ilan|Ad)[A-Za-z]*(?:Search|Filter|List|ByFilter)[A-Za-z]*', j)))[:15]:
        print("  ad:", m)
