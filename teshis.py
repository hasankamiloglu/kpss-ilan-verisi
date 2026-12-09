"""Teşhis 13: kamuilantakvimi ilan detay sayfası."""
import json, re, html
from analiz import Nazik
nz = Nazik()
d = json.load(open("data/ilanlar_mobil.json", encoding="utf-8"))["ilanlar"]
ls = [i["link"] for i in d if i["kaynak"].startswith("kamu") and not i["kpss"]][:2]
for l in ls:
    r = nz.get(l)
    t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", r.text)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)); t = re.sub(r"\s+", " ", t)
    print("=" * 60, l, len(t))
    for m in re.finditer(r"KPSS", t):
        print("...", t[max(0, m.start() - 150):m.start() + 250]); break
    i = t.find("Başvuru"); print("BAŞ:", t[max(0, i - 200):i + 600])
    print("HEAD:", t[:400])
