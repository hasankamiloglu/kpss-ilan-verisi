"""Teşhis 18: Resmî Gazete ilan bölümü sunucudan açılıyor mu."""
import re
from analiz import Nazik
nz = Nazik()
for u in ["https://www.resmigazete.gov.tr/robots.txt",
          "https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/12/20261209-4.htm",
          "https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/2026/11/20261123-4.htm"]:
    try:
        r = nz.client.get(u, timeout=30)
        print("GET", r.status_code, len(r.content), u)
        if "robots" in u: print(r.text[:600])
        else:
            print(r.text[:300].replace("\n"," "))
            for m in re.findall(r'href="([^"]+)"[^>]*>([^<]{0,120})', r.text)[:40]: print("  ", m)
    except Exception as e:
        print("HATA", u, type(e).__name__, str(e)[:150])
