"""Haberler: yaklaşan alım haberleri ve kurum duyuruları -> data/haberler.json
Yalnızca başlık, kaynak adı, tarih ve bağlantı alınır; metin kopyalanmaz. robots.txt'e uyulur."""
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import app
from analiz import Nazik, Yasak

KLASOR = Path(__file__).parent
CIKTI = KLASOR / "data" / "haberler.json"
TR = timezone(timedelta(hours=3))
OMUR_GUN = 30
EN_FAZLA = 150

KAMU = ("kamu", "bakanlık", "belediye", "genel müdürlü", "başkanlığı", "üniversite", "kpss", "memur", "işkur", "iskur",
        "hastane", "jandarma", "emniyet", "polis", "müdürlüğü", "komutanlığı", "valilik", "sgk", "mahkeme", "adliye",
        "devlet", "meb", "diyanet", "tbmm", "kaymakamlık", "tcdd", "ptt", "büyükşehir", "özel idare")
ALIM = ("alım", "alacak", "alınacak", "personel", "kadro", "ilan", "işçi", "sözleşmeli", "başvuru", "kontenjan", "sınav")
ELE_HABER = ("ihale", "satış", "tören", "cenaze", "anma", "kutlama", "ziyaret", "tebrik", "kaza", "dolandır",
             "maaş zammı", "zam", "emekli", "ikramiye", "akademik", "öğretim üyesi", "doçent", "profesör", "borsa", "dolar")


def tr_kucuk(s):
    return app.tr_kucuk(s)


def ilgili(baslik):
    k = tr_kucuk(baslik)
    return any(x in k for x in ALIM) and any(x in k for x in KAMU) and not any(x in k for x in ELE_HABER)


def tarih_of(it):
    try:
        return parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(TR).date().isoformat()
    except Exception:
        return ""


def rss(nz, url, kaynak_adi, google=False):
    r = nz.get(url)
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        baslik = app.temiz(it.findtext("title") or "")
        yayin = ""
        if google:
            src = it.find("source")
            yayin = app.temiz(src.text) if src is not None and src.text else ""
            if yayin and baslik.endswith(" - " + yayin):
                baslik = baslik[: -len(yayin) - 3]
        out.append({"baslik": baslik, "kaynak": yayin or kaynak_adi, "tur": "haber",
                    "link": app.temiz(it.findtext("link") or ""), "tarih": tarih_of(it)})
    return out


def google_haber(sorgu):
    def f(nz):
        return rss(nz, "https://news.google.com/rss/search?q=" + quote(sorgu) + "&hl=tr&gl=TR&ceid=TR:tr", "Google Haberler", True)
    return f


def isinolsa(nz):
    return rss(nz, "https://www.isinolsa.com/feed", "isinolsa.com")


def duyurular(nz):
    out = []
    for i in app.sayfalar_tara(nz):
        out.append({"baslik": i["baslik"], "kaynak": i["kaynak"], "tur": "duyuru", "link": i["link"], "tarih": ""})
    return out


KAYNAKLAR = (
    ("Kurum duyuruları", duyurular),
    ("isinolsa.com", isinolsa),
    ("Google Haberler: personel alımı", google_haber("personel alımı kamu")),
    ("Google Haberler: KPSS", google_haber("KPSS memur alımı")),
    ("Google Haberler: işçi alımı", google_haber("kamu işçi alımı")),
)


def benzer(a, b):
    ka, kb = set(re.findall(r"\w+", tr_kucuk(a))), set(re.findall(r"\w+", tr_kucuk(b)))
    return bool(ka and kb) and len(ka & kb) / len(ka | kb) >= 0.6


def main():
    bugun = datetime.now(TR).date()
    nz = Nazik()
    ham, durum = [], []
    for ad, fn in KAYNAKLAR:
        try:
            s = fn(nz)
            durum.append({"kaynak": ad, "sayi": len(s), "hata": ""})
            ham.extend(s)
            print(f"[haber] {ad}: {len(s)}", flush=True)
        except Yasak:
            durum.append({"kaynak": ad, "sayi": 0, "hata": "robots.txt izin vermiyor"})
            print(f"[haber] {ad}: robots.txt izin vermiyor", flush=True)
        except Exception as e:
            durum.append({"kaynak": ad, "sayi": 0, "hata": f"{type(e).__name__}: {e}"[:200]})
            print(f"[haber] {ad}: HATA {type(e).__name__}: {e}", flush=True)

    eski = {}
    if CIKTI.exists():
        try:
            eski = {h["id"]: h for h in json.loads(CIKTI.read_text("utf-8")).get("haberler", [])}
        except Exception:
            eski = {}

    sinir = (bugun - timedelta(days=OMUR_GUN)).isoformat()
    yeni = []
    for h in ham:
        if not h["baslik"] or not h["link"] or not ilgili(h["baslik"]):
            continue
        hid = hashlib.sha1((h["link"] or h["baslik"]).encode()).hexdigest()[:16]
        onceki = eski.get(hid)
        h["id"] = hid
        h["gorulme"] = onceki["gorulme"] if onceki else bugun.isoformat()
        tarih = h["tarih"] or h["gorulme"]
        if tarih < sinir:
            continue
        h["sirala"] = tarih
        yeni.append(h)

    yeni.sort(key=lambda h: (h["sirala"], h["tur"] == "duyuru"), reverse=True)
    secilen = []
    for h in yeni:  # aynı haberi farklı sitelerden tekrar gösterme
        if any(benzer(h["baslik"], s["baslik"]) for s in secilen):
            continue
        secilen.append(h)
        if len(secilen) >= EN_FAZLA:
            break

    # hata veren kaynağın eski kayıtları kaybolmasın
    hatali = {d["kaynak"] for d in durum if d["hata"]}
    ids = {h["id"] for h in secilen}
    for h in eski.values():
        if h["id"] not in ids and h.get("sirala", "") >= sinir and any(h["kaynak"].startswith(k.split(":")[0]) for k in hatali):
            secilen.append(h)

    if not secilen:
        sys.exit("Hiç haber çıkmadı; mevcut dosya korunuyor.")
    for h in secilen:
        h.pop("sirala", None)
    CIKTI.parent.mkdir(exist_ok=True)
    CIKTI.write_text(json.dumps({"guncelleme": datetime.now(TR).isoformat(timespec="minutes"), "bugun": bugun.isoformat(),
                                 "kaynaklar": durum, "haberler": secilen}, ensure_ascii=False, indent=1), "utf-8")
    print(f"[bitti] {len(secilen)} haber yazıldı.", flush=True)


if __name__ == "__main__":
    main()
