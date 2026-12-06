"""Teşhis 2: ilan.gov.tr yapısı (sitemap, ilan sayfası, sayfanın kullandığı veri adresleri)."""
import re
import time
import httpx
from analiz import UA

with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
    def al(u, n=300):
        r = c.get(u)
        print(f"{r.status_code} {u} ({len(r.content)} bayt, {r.headers.get('content-type','')})", flush=True)
        time.sleep(2)
        return r
    r = al("https://www.ilan.gov.tr/robots.txt"); print(r.text[:700])
    r = al("https://www.ilan.gov.tr/sitemap/ads.xml")
    print(" ".join(r.text[:900].split()))
    locs = re.findall(r"<loc>([^<]+)</loc>", r.text)
    print("loc sayısı:", len(locs), locs[:5])
    if locs:
        alt = al(locs[0])
        print(" ".join(alt.text[:900].split()))
        sayfalar = re.findall(r"<loc>([^<]+)</loc>", alt.text)
        print("alt loc sayısı:", len(sayfalar), sayfalar[:5])
        if sayfalar:
            p = al(sayfalar[0])
            print(" ".join(p.text[:1200].split()))
    ana = al("https://www.ilan.gov.tr/")
    js = re.findall(r'src="([^"]+\.js)"', ana.text)
    print("js dosyaları:", js[:8])
    for j in js[:6]:
        u = j if j.startswith("http") else "https://www.ilan.gov.tr/" + j.lstrip("/")
        t = al(u).text
        for m in sorted(set(re.findall(r'["\'`](/?(?:api|services)/[A-Za-z0-9_/\-\.]{3,80})', t)))[:25]:
            print("   uç:", m)
