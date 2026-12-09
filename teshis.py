"""Teşhis 9: İŞKUR PDF formları, metin örnekleri."""
import json, re
from analiz import Nazik, metin_indir
d = json.load(open("data/ilanlar_mobil.json", encoding="utf-8"))
iskur = [i for i in d["ilanlar"] if i["kaynak"] == "İŞKUR" and i["link"].lower().endswith(".pdf")]
print("toplam İŞKUR pdf:", len(iskur))
nz = Nazik()
for i in iskur[:14]:
    m, neden = metin_indir(nz, i["link"])
    print("=" * 80)
    print(i["baslik"][:100], "| uzunluk", len(m), neden)
    print(re.sub(r"[ \t]+", " ", m)[:1500])
