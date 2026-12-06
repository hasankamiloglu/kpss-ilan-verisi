"""Teşhis 4: ilan.gov.tr API'nin kök adresi nedir?"""
import re
import time
import httpx
from analiz import UA

B = "https://www.ilan.gov.tr"
with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as c:
    ana = c.get(B + "/").text
    print(" ".join(ana[:2500].split()), flush=True)
    t = c.get(B + "/main-es2015.cbf38031e623f595be7a.js").text
    for m in sorted(set(re.findall(r'https?://[A-Za-z0-9\./\-_]*ilan[A-Za-z0-9\./\-_]*', t)))[:30]:
        print("url:", m, flush=True)
    for m in list(re.finditer(r"API_BASE_URL|apiBaseUrl|appBaseUrl|remoteServiceBaseUrl|serverUrl", t))[:8]:
        print("--- ", t[max(0, m.start()-200): m.end()+300].replace("\n", " "), flush=True)
    for yol in ("/ilan/api/services/app/AdHomePage/GetAdsByPublishTime", "/api/ilan/services/app/AdHomePage/GetAdsByPublishTime",
                "/ilan/api/api/services/app/AdHomePage/GetAdsByPublishTime"):
        time.sleep(3)
        r = c.get(B + yol, headers={"Accept": "application/json"})
        print(r.status_code, yol, r.headers.get("content-type", ""), " ".join(r.text[:500].split()), flush=True)
