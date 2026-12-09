"""Teşhis 8: haber kaynaklarından kaç tanesi süzgeçten geçiyor."""
import re, time
import xml.etree.ElementTree as ET
import httpx
from analiz import UA, Nazik
import haber_toplu as h

nz = Nazik()
RSS = ["https://www.cnnturk.com/feed/rss/egitim/news", "https://www.sabah.com.tr/rss/egitim.xml",
       "https://www.hurriyet.com.tr/rss/egitim", "https://www.trthaber.com/sondakika.rss",
       "https://www.aa.com.tr/tr/rss/default?cat=guncel", "https://www.aa.com.tr/tr/rss/default?cat=ekonomi",
       "https://www.cnnturk.com/feed/rss/turkiye/news", "https://www.cnnturk.com/feed/rss/ekonomi/news",
       "https://www.sabah.com.tr/rss/ekonomi.xml", "https://www.sabah.com.tr/rss/gundem.xml",
       "https://www.hurriyet.com.tr/rss/ekonomi", "https://www.hurriyet.com.tr/rss/gundem",
       "https://www.ntv.com.tr/egitim.rss", "https://www.ntv.com.tr/ekonomi.rss", "https://www.ntv.com.tr/turkiye.rss",
       "https://www.milliyet.com.tr/rss/rssnew/gundemrss.xml", "https://www.star.com.tr/rss/rss.asp?cid=18",
       "https://www.yenisafak.com/rss?xml=egitim", "https://www.haber7.com/rss/egitim", "https://www.memurlar.net/rss/haberler/"]
for u in RSS:
    try:
        s = h.rss(nz, u, u.split("/")[2])
        gec = [x for x in s if h.ilgili(x["baslik"])]
        print(f"OK {u} toplam={len(s)} geçen={len(gec)}")
        for x in gec[:4]: print("    ", x["tarih"], x["baslik"][:100])
    except Exception as e:
        print(f"HATA {u}: {type(e).__name__}: {str(e)[:100]}")
try:
    r = nz.get("https://www.kamuilantakvimi.com/haberler")
    from selectolax.lexbor import LexborHTMLParser as P
    t = P(r.text)
    print("kamuilantakvimi haberler:", r.status_code, len(r.text))
    for a in t.css("a")[:80]:
        href = a.attributes.get("href") or ""
        m = " ".join(a.text().split())
        if "haber" in href and len(m) > 20: print("   ", href[:80], "|", m[:90])
    print([c for c in set(re.findall(r'class="([^" ]*(?:card|news|haber)[^" ]*)"', r.text))][:20])
except Exception as e:
    print("HATA kamuilantakvimi", type(e).__name__, str(e)[:120])
