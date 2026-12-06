"""Teşhis 3: ilan.gov.tr ilan listesi isteği nasıl yapılıyor?"""
import json
import re
import time
import httpx
from analiz import UA

B = "https://www.ilan.gov.tr"
with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
    t = c.get(B + "/main-es2015.cbf38031e623f595be7a.js").text
    print("js boyutu", len(t), flush=True)
    for anahtar in ("Ad/AdsByFilter", "AdDetail/GetAdDetail", "AdHomePage/GetAdsByPublishTime"):
        for m in list(re.finditer(re.escape(anahtar), t))[:2]:
            print("=== ", anahtar, "\n", t[max(0, m.start()-400): m.end()+500].replace("\n", " "), flush=True)
    for m in list(re.finditer(r"categoryId|adTypeIds|cityIds|maxResultCount|skipCount", t))[:6]:
        print("--- alan:", t[max(0, m.start()-150): m.end()+200].replace("\n", " "), flush=True)
    time.sleep(2)
    for yol, govde in (
        ("/api/services/app/Ad/AdsByFilter", {"keyword": "personel alımı", "skipCount": 0, "maxResultCount": 5}),
        ("/api/services/app/AdHomePage/GetAdsByPublishTime", {}),
    ):
        for yontem in ("POST", "GET"):
            try:
                if yontem == "POST":
                    r = c.post(B + yol, json=govde, headers={"Accept": "application/json"})
                else:
                    r = c.get(B + yol, params=govde, headers={"Accept": "application/json"})
                print(f"{yontem} {yol} -> {r.status_code} {r.headers.get('content-type','')}\n   {' '.join(r.text[:700].split())}", flush=True)
            except Exception as e:
                print(f"{yontem} {yol} HATA {type(e).__name__}: {e}", flush=True)
            time.sleep(3)
