"""Teşhis 12: ilan.gov.tr site haritası."""
import re
from analiz import Nazik
nz = Nazik()
for u in ["https://www.ilan.gov.tr/sitemap/daily-ads.xml", "https://www.ilan.gov.tr/sitemap/categories.xml"]:
    try:
        r = nz.get(u); t = r.text
        print(u, r.status_code, len(t)); print(t[:900])
        ls = re.findall(r"<loc>([^<]+)</loc>", t); print(len(ls), ls[:8])
        for l in ls[:2]:
            if "/ilan/" in l:
                d = nz.get(l); x = re.sub(r"<script[\s\S]*?</script>|<[^>]+>", " ", d.text); print(l, d.status_code, re.sub(r"\s+", " ", x)[:500])
    except Exception as e:
        print(u, "HATA", type(e).__name__, str(e)[:120])
