"""Teşhis 11: resmî kaynak uç noktaları."""
from analiz import Nazik
nz = Nazik()
for u in ["https://www.ilan.gov.tr/robots.txt", "https://www.ilan.gov.tr/ilan/kategori/9/personel-alimi",
          "https://www.ilan.gov.tr/api/api/services/app/Ad/AdsByFilter?skipCount=0&maxResultCount=5",
          "https://kariyerkapisi.gov.tr/", "https://kariyerkapisi.gov.tr/robots.txt",
          "https://kamuilan.sbb.gov.tr/robots.txt", "https://www.resmigazete.gov.tr/robots.txt"]:
    try:
        r = nz.get(u)
        print(u, r.status_code, r.headers.get("content-type"), len(r.text)); print(r.text[:300].replace("\n", " "))
    except Exception as e:
        print(u, "HATA", type(e).__name__, str(e)[:120])
