"""Teşhis 19: kamuilantakvimi ilan sayfasındaki bağlantılar."""
import re, json
from analiz import Nazik
nz = Nazik()
d = json.load(open("data/ilanlar_mobil.json"))["ilanlar"]
ls = [i["link"] for i in d if "kamuilantakvimi.com/ilanlar/" in (i.get("link") or "")][:3]
for u in ls:
    try:
        r = nz.client.get(u, timeout=30)
        print("GET", r.status_code, len(r.content), u)
        t = r.text
        hs = re.findall(r'(?:href|src|data-[a-z-]+)="([^"#]+)"', t)
        for h in hs:
            if re.search(r'\.pdf|gov\.tr|bel\.tr|indir|download|ek|dosya|upload|media|cdn', h, re.I): print("  ", h[:200])
        for m in re.finditer(r'.{80}(?:PDF|pdf|İlan Metni|ilan metni|Resmi|Resmî).{80}', t.replace("\n", " ")):
            print("  ~", m.group(0)[:200]); break
    except Exception as e:
        print("HATA", u, type(e).__name__, str(e)[:150])
