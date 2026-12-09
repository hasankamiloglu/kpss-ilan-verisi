"""Teşhis 15: ilan.gov.tr AdsByFilter istek biçimi."""
import re
from analiz import Nazik
nz = Nazik()
j = nz.get("https://www.ilan.gov.tr/main-es2015.cbf38031e623f595be7a.js").text
for k in ["Ad/AdsByFilter", "AdDetail/GetAdDetail", "apiUrl", "remoteServiceBaseUrl"]:
    for m in list(re.finditer(re.escape(k), j))[:2]:
        print("=== ", k, "\n", j[max(0, m.start() - 500):m.start() + 700].replace("\n", " "))
