"""Teşhis 17: AdsByFilter, tarayıcının gönderdiği standart başlıklarla (Origin/Referer)."""
from analiz import Nazik
nz = Nazik()
base = "https://www.ilan.gov.tr/api/api/services/app/Ad/AdsByFilter"
h = {"Accept": "text/plain", "Content-Type": "application/json-patch+json",
     "Origin": "https://www.ilan.gov.tr", "Referer": "https://www.ilan.gov.tr/ilan/kategori/9/personel-alimi"}
for body in [{"keys": {}, "skipCount": 0, "maxResultCount": 3}]:
    r = nz.client.post(base, content=__import__("json").dumps(body), headers=h)
    print("POST", r.status_code, dict(r.headers).get("server"), r.text[:900])
