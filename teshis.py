"""Teşhis 7: haber/duyuru kaynakları."""
import re, time
import httpx
from analiz import UA

URLLER = [
    "https://www.isinolsa.com/feed",
    "https://news.google.com/rss/search?q=personel+al%C4%B1m%C4%B1+kamu&hl=tr&gl=TR&ceid=TR:tr",
    "https://news.google.com/rss/search?q=KPSS+memur+al%C4%B1m%C4%B1&hl=tr&gl=TR&ceid=TR:tr",
    "https://www.memurlar.net/rss/",
    "https://www.memurlar.net/haber/rss/",
    "https://www.kamuilantakvimi.com/robots.txt",
    "https://www.kamuilantakvimi.com/haberler",
    "https://www.kamuilantakvimi.com/rss",
    "https://www.aa.com.tr/tr/rss/default?cat=ekonomi",
    "https://www.trthaber.com/sondakika.rss",
    "https://www.hurriyet.com.tr/rss/egitim",
    "https://www.sabah.com.tr/rss/egitim.xml",
    "https://www.haberturk.com/rss/kategori/egitim.xml",
    "https://www.milliyet.com.tr/rss/rssnew/egitimrss.xml",
    "https://www.cnnturk.com/feed/rss/egitim/news",
    "https://www.kariyerkapisi.gov.tr/",
    "https://www.gsb.gov.tr/duyurular",
    "https://www.adalet.gov.tr/duyurular",
    "https://www.jandarma.gov.tr/duyurular",
    "https://www.egm.gov.tr/duyurular",
    "https://www.sgk.gov.tr/Duyuru/Index",
    "https://csb.gov.tr/duyurular",
    "https://www.ogm.gov.tr/tr/duyurular",
]
with httpx.Client(headers={"User-Agent": UA}, timeout=25, follow_redirects=True) as c:
    for u in URLLER:
        try:
            r = c.get(u)
            ilk = " ".join(r.text[:200].split())
            n_item = len(re.findall(r"<item[ >]", r.text))
            basliklar = re.findall(r"<title>(?:<!\[CDATA\[)?([^<\]]{8,120})", r.text)[:3]
            print(f"{r.status_code} {u}\n   tür={r.headers.get('content-type','')[:30]} boyut={len(r.content)} item={n_item}\n   {basliklar or ilk}", flush=True)
        except Exception as e:
            print(f"HATA {u}: {type(e).__name__}: {e}"[:250], flush=True)
        time.sleep(1.5)
