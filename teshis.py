"""Teşhis: hangi adresler GitHub sunucularından açılıyor? Dürüst User-Agent ile, nazik aralıkla."""
import time
import httpx
from analiz import UA

URLLER = [
    "https://www.kamuilantakvimi.com/robots.txt",
    "https://www.kamuilantakvimi.com/ilanlar?Sort=newest&PageSize=50&Page=1",
    "https://www.kamuilantakvimi.com/sitemap.xml",
    "https://www.kamuilantakvimi.com/rss",
    "https://kpssvakti.com/robots.txt",
    "https://kpssvakti.com/ilanlar?education=ortaogretim",
    "https://kpssvakti.com/sitemap.xml",
    "https://kamuilan.sbb.gov.tr/robots.txt",
    "https://kamuilan.sbb.gov.tr/",
    "https://www.ilan.gov.tr/robots.txt",
    "https://www.ilan.gov.tr/",
    "https://www.ilan.gov.tr/sitemap.xml",
    "https://kariyerkapisi.gov.tr/robots.txt",
]
with httpx.Client(headers={"User-Agent": UA}, timeout=25, follow_redirects=True) as c:
    for u in URLLER:
        for deneme in (1, 2):
            try:
                r = c.get(u)
                g = {k: r.headers.get(k, "") for k in ("server", "content-type", "cf-ray", "cf-mitigated", "retry-after")}
                govde = " ".join(r.text[:160].split())
                print(f"[{deneme}] {r.status_code} {u}\n    {g}\n    {govde}", flush=True)
                if r.status_code < 500:
                    break
            except Exception as e:
                print(f"[{deneme}] HATA {u}: {type(e).__name__}: {e}"[:300], flush=True)
            time.sleep(8)
        time.sleep(2)
