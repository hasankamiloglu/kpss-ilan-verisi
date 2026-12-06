"""Teşhis 6: altı resmî sitenin erişilebilirliği."""
import re
import time
import httpx
from analiz import UA

URLLER = [
    "https://kariyerkapisi.gov.tr/isealim",
    "https://isealimkariyerkapisi.cbiko.gov.tr/",
    "https://isealimkariyerkapisi.cbiko.gov.tr/robots.txt",
    "https://www.ilan.gov.tr/ilan/kategori/",
    "https://kamuilan.sbb.gov.tr/",
    "https://www.iskur.gov.tr/robots.txt",
    "https://www.resmigazete.gov.tr/robots.txt",
    "https://www.resmigazete.gov.tr/",
    "https://www.resmigazete.gov.tr/ilanlar",
    "https://yerelyonetimler.csb.gov.tr/robots.txt",
    "https://yerelyonetimler.csb.gov.tr/",
    "https://yerelyonetimler.csb.gov.tr/personel-alim-ilanlari",
]
with httpx.Client(headers={"User-Agent": UA}, timeout=25, follow_redirects=True) as c:
    for u in URLLER:
        try:
            r = c.get(u)
            govde = " ".join(r.text[:260].split())
            baslik = re.search(r"<title>([^<]*)", r.text)
            linkler = [l for l in re.findall(r'href="([^"]+)"', r.text) if re.search(r"ilan|personel|alim|alım|duyuru", l, re.I)][:8]
            print(f"{r.status_code} {u}\n   tür={r.headers.get('content-type','')} boyut={len(r.content)} başlık={baslik.group(1).strip() if baslik else ''}\n   {govde}\n   ilgili bağlantılar: {linkler}", flush=True)
        except Exception as e:
            print(f"HATA {u}: {type(e).__name__}: {e}"[:300], flush=True)
        time.sleep(3)
