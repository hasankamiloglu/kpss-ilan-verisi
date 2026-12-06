"""Teşhis 5: ilan.gov.tr API kök adresi /ilan/api; doğru Accept başlığıyla dene."""
import json
import re
import time
import httpx
from analiz import UA

B = "https://www.ilan.gov.tr/ilan/api"
H = {"Accept": "text/plain"}
with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
    def g(yol, **kw):
        time.sleep(3)
        r = c.get(B + yol, headers=H, **kw)
        print(f"GET {yol} -> {r.status_code} {r.headers.get('content-type','')}\n   {' '.join(r.text[:900].split())}", flush=True)
        return r
    g("/services/app/AdHomePage/GetAdsByPublishTime")
    g("/services/app/AdHomePage/GetCategoryByStats")
    r = g("/swagger/v1/swagger.json")
    if r.status_code == 200:
        try:
            sw = r.json()
            for p, v in sw.get("paths", {}).items():
                if "/Ad/" in p or "AdsByFilter" in p:
                    print("SW", p, list(v.keys()), flush=True)
            for ad in ("AdsByFilterInput", "AdFilterInput", "GetAdsByFilterInput"):
                if ad in sw.get("components", {}).get("schemas", {}):
                    print(ad, json.dumps(sw["components"]["schemas"][ad])[:1500])
        except Exception as e:
            print("swagger okunamadı", e)
