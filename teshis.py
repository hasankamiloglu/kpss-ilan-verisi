"""Teşhis 10: kamuilantakvimi haber detay sayfası yapısı."""
import json, re
from analiz import Nazik
nz = Nazik()
h = json.load(open("data/haberler.json", encoding="utf-8"))
ls = [x["link"] for x in h["haberler"] if "kamuilantakvimi" in x["link"]][:3]
for l in ls:
    print("=" * 70, l)
    try:
        r = nz.get(l)
        t = r.text if hasattr(r, "text") else str(r)
        t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", t)
        t = re.sub(r"<[^>]+>", " ", t)
        t = re.sub(r"\s+", " ", t)
        i = t.find("başvuru")
        print(len(t)); print(t[max(0, i - 600):i + 1400])
    except Exception as e:
        print("HATA", type(e).__name__, e)
