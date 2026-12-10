"""Teşhis 20: kamuilantakvimi ilan sayfası metni."""
import re, json, html
from analiz import Nazik
nz = Nazik()
d = json.load(open("data/ilanlar_mobil.json"))["ilanlar"]
ls = [i["link"] for i in d if "kamuilantakvimi.com/ilanlar/" in (i.get("link") or "")]
ls = [ls[0], ls[5], ls[20]]
for u in ls:
    r = nz.client.get(u, timeout=30)
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", r.text, flags=re.S)
    t = re.sub(r"<[^>]+>", "\n", t); t = html.unescape(t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    a = t.find("Başvuru")
    print("=====", u); print(t[max(0, a - 1500):a + 3500])
