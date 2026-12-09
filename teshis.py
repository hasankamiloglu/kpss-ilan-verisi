"""Teşhis 16: AdsByFilter gövdesi."""
import re, json
from analiz import Nazik
nz = Nazik()
j = nz.get("https://www.ilan.gov.tr/main-es2015.cbf38031e623f595be7a.js").text
for k in ["this.currentPage=", "this.skipCount=", "this.adTypeId=", "this.keyword="]:
    ms = list(re.finditer(re.escape(k), j))
    print("###", k, len(ms))
    for m in ms[:1]:
        print(j[max(0, m.start() - 350):m.start() + 450].replace("\n", " "))
for cfg in ["https://www.ilan.gov.tr/assets/appconfig.json", "https://www.ilan.gov.tr/assets/appconfig.production.json"]:
    try:
        r = nz.get(cfg); print(cfg, r.status_code, r.text[:300])
    except Exception as e:
        print(cfg, "HATA", e)
base = "https://www.ilan.gov.tr/api/api/services/app/Ad/AdsByFilter"
for body in [{}, {"currentPage": 1, "pageSize": 3}, {"keys": {"ct": [9]}, "currentPage": 1, "pageSize": 3}]:
    try:
        r = nz.client.post(base, json=body, headers={"Accept": "text/plain"})
        print("POST", body, r.status_code, r.text[:700])
    except Exception as e:
        print("POST HATA", body, e)
