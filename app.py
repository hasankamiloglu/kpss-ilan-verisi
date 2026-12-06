"""KPSS ilan takip paneli: sunucu + tarayıcılar + uygunluk kuralları + zamanlayıcı. Tamamen yerel çalışır."""
import hashlib
import json
import re
import socket
import sys
import threading
import time
import unicodedata
import webbrowser
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import defusedxml.ElementTree as ET

import analiz
from analiz import Nazik, Yasak

KLASOR = Path(__file__).parent
DATA = KLASOR / "data"
DATA.mkdir(exist_ok=True)
(DATA / "metin").mkdir(exist_ok=True)
F_ILAN = DATA / "ilanlar.json"
F_DURUM = DATA / "durum.json"
F_AYAR = DATA / "ayarlar.json"
F_ISKUR = DATA / "iskur_onbellek.json"
F_PROFIL = KLASOR / "profil.json"
F_SAYFALAR = KLASOR / "izlenen_sayfalar.json"
LOCK = threading.Lock()

AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}


# ------------------------------------------------------------ yardımcılar

def tr_kucuk(s):
    """str.lower() 'İ' harfini bozar: İ→i, I→ı."""
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def norm(s):
    """Karşılaştırma anahtarı: küçük harf, aksansız, sadece harf/rakam."""
    s = tr_kucuk(s).replace("ı", "i")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", s)


def tarih_coz(s):
    """'12 Aralık 2026', '12.12.2026', '2026-12-12' → 'YYYY-MM-DD' (bulunamazsa '')."""
    if not s:
        return ""
    s = str(s).strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", s)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return ""
    m = re.search(r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)(?!\s*\d{4})(?:\s|$|\))", s)
    if m and AYLAR.get(tr_kucuk(m.group(2))) and not re.search(r"\d{4}", s):
        ay, gun_ = AYLAR[tr_kucuk(m.group(2))], int(m.group(1))
        for yil in (date.today().year, date.today().year + 1):
            try:
                d = date(yil, ay, gun_)
            except ValueError:
                continue
            if d >= date.today() - timedelta(days=30):
                return d.isoformat()
        return ""
    m = re.search(r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(\d{4})", s)
    if m:
        ay = AYLAR.get(tr_kucuk(m.group(2)))
        if ay:
            try:
                return date(int(m.group(3)), ay, int(m.group(1))).isoformat()
            except ValueError:
                return ""
    return ""


def bugun():
    return date.today().isoformat()


def simdi():
    return datetime.now().isoformat(timespec="seconds")


def oku_json(yol, varsayilan):
    try:
        return json.loads(Path(yol).read_text(encoding="utf-8"))
    except Exception:
        return varsayilan


def yaz_json(yol, veri):
    with LOCK:
        Path(yol).write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")


def temiz(s):
    return re.sub(r"\s+", " ", s or "").strip()


def yeni_ilan(**kw):
    d = {"baslik": "", "kurum": "", "il": "", "kontenjan": "", "ogrenim": "", "kpss": "", "kadro_turu": "",
         "bolum": "", "son_tarih": "", "yayin_tarihi": "", "link": "", "kaynak": "", "tur": "ilan",
         "diger_kaynaklar": []}
    d.update(kw)
    return d


# ------------------------------------------------------------ kaynaklar

def kpssvakti_tara(nz):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    profil = oku_json(F_PROFIL, {})
    egitim = {"ortaogretim": "ortaogretim", "onlisans": "onlisans", "lisans": "lisans"}.get(
        profil.get("ogrenim_seviyesi", "ortaogretim"), "ortaogretim")
    url = f"https://kpssvakti.com/ilanlar?education={egitim}"
    r = nz.get(url)
    r.raise_for_status()
    out = []
    for a in HTMLParser(r.text).css('a[class*="card_titleLink"]'):
        satirlar = [temiz(x) for x in (a.attributes.get("title") or "").split("\n") if temiz(x)]
        if not satirlar:
            continue
        il = yeni_ilan(baslik=satirlar[0], kaynak="kpssvakti.com",
                       link=urljoin(url, a.attributes.get("href") or ""))
        if len(satirlar) > 1:
            parca = satirlar[1].rsplit(",", 1)
            il["kurum"] = temiz(parca[0])
            il["il"] = temiz(parca[1]) if len(parca) > 1 else ""
        for s in satirlar[2:]:
            if s.startswith("Öğrenim:"):
                il["ogrenim"] = temiz(s[8:])
            elif s.startswith("KPSS:"):
                il["kpss"] = temiz(s[5:])
            elif s.startswith("Kadro Türü:"):
                il["kadro_turu"] = temiz(s[11:])
            elif s.startswith("Aranan Bölüm:"):
                il["bolum"] = temiz(s[13:])
        aria = a.attributes.get("aria-label") or ""
        m = re.search(r"\(([^()]*)\)\s*$", aria)
        if m:
            il["son_tarih"] = tarih_coz(m.group(1))
            k = re.search(r"(\d+)\s*kişi", m.group(1), re.I)
            if k:
                il["kontenjan"] = k.group(1)
        if not il["son_tarih"]:
            il["son_tarih"] = tarih_coz(aria)
        if not il["kontenjan"]:
            k = re.search(r"(\d+)\s*kişi", aria, re.I)
            il["kontenjan"] = k.group(1) if k else ""
        out.append(il)
    return out


def kamuilantakvimi_tara(nz):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    out = []
    sinir = date.today() - timedelta(days=14)
    for sayfa in range(1, 7):
        url = f"https://www.kamuilantakvimi.com/ilanlar?Sort=newest&PageSize=50&Page={sayfa}"
        r = nz.get(url)
        r.raise_for_status()
        kartlar = HTMLParser(r.text).css("article.job-news-card")
        if not kartlar:
            break
        for c in kartlar:
            b = c.css_first("h3.job-news-card__title a")
            if not b:
                continue
            il = yeni_ilan(baslik=temiz(b.text()), kaynak="kamuilantakvimi.com",
                           link=urljoin(url, b.attributes.get("href") or ""))
            k = c.css_first(".job-news-card__institution span")
            il["kurum"] = temiz(k.text()) if k else ""
            l = c.css_first(".job-location-badge")
            il["il"] = temiz(l.text()) if l else ""
            d = c.css_first(".deadline-date")
            if d is None:
                d = c.css_first(".job-news-card__deadline")
            il["son_tarih"] = tarih_coz(d.text()) if d else ""
            etiketler = [temiz(e.text()) for e in c.css(".job-meta-tag")]
            for e in etiketler:
                if re.search(r"\d+\s*kişi", e, re.I):
                    il["kontenjan"] = re.search(r"\d+", e).group(0)
                elif "kpss" in tr_kucuk(e):
                    il["kpss"] = e.replace("KPSS", "").replace("/", ",").strip()
                elif not il["ogrenim"]:
                    il["ogrenim"] = e
            metin = tr_kucuk(il["baslik"] + " " + " ".join(etiketler))
            if "akademik" in metin:
                continue
            if il["son_tarih"] and il["son_tarih"] < sinir.isoformat():
                continue
            out.append(il)
    return out


def sbb_tara(nz):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    url = "https://kamuilan.sbb.gov.tr/"
    r = nz.get(url)
    r.raise_for_status()
    html = r.content.decode("utf-8", errors="replace")
    out = []
    for a in HTMLParser(html).css("a.xx"):
        k, b, d = a.css_first(".black"), a.css_first(".patrol"), a.css_first(".h5date")
        if not b:
            continue
        tarih = temiz(d.text()) if d else ""
        tum = re.findall(r"\d{1,2}[./]\d{1,2}[./]\d{4}", tarih)
        out.append(yeni_ilan(baslik=temiz(b.text()), kurum=temiz(k.text()) if k else "",
                             son_tarih=tarih_coz(tum[-1]) if tum else tarih_coz(tarih),
                             kaynak="kamuilan.sbb.gov.tr", link=url, kadro_turu="Cumhurbaşkanlığı resmî liste"))
    return out


KK_ATLA = ("a grubu", "görevde yükselme", "unvan değişikliği", "yurt dışı", "yurtdışı")


def kariyerkapisi_tara(nz):
    r = nz.get("https://kariyerkapisi.gov.tr/RSS")
    r.raise_for_status()
    kok = ET.fromstring(r.content)
    out = []
    sinir = date.today() - timedelta(days=60)
    for it in kok.iter("item"):
        baslik = temiz((it.findtext("title") or ""))
        kat = " ".join(temiz(c.text or "") for c in it.findall("category"))
        aciklama = temiz(it.findtext("description") or "")
        tum = tr_kucuk(baslik + " " + kat + " " + aciklama)
        if any(x in tum for x in KK_ATLA):
            continue
        yayin = ""
        try:
            from email.utils import parsedate_to_datetime
            yayin = parsedate_to_datetime(it.findtext("pubDate") or "").date().isoformat()
        except Exception:
            pass
        if yayin and yayin < sinir.isoformat():
            continue
        # kurum: başlık genelde "Kurum - Unvan" biçiminde
        kurum = baslik.split(" - ")[0] if " - " in baslik else ""
        out.append(yeni_ilan(baslik=baslik, kurum=kurum, yayin_tarihi=yayin, kaynak="Kariyer Kapısı",
                             link=temiz(it.findtext("link") or ""), kadro_turu=kat))
    return out


ISKUR_URLLER = (
    ("kurum dışı kamu işçi alım", "https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/"),
    ("kamu memur alım", "https://www.iskur.gov.tr/ilanlar/kamu-memur-alim-ilanlari/"),
)


def iskur_tara(nz):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    onb = oku_json(F_ISKUR, {})
    out = []
    for ad, taban in ISKUR_URLLER:
        r = nz.get(taban)
        r.raise_for_status()
        agac = HTMLParser(r.text)
        iller = []
        for o in agac.css("#city-dropdown option"):
            m = re.match(r"\s*(.+?)\s*\((\d+)\)\s*$", o.text() or "")
            did = o.attributes.get("data-id")
            if m and did and int(m.group(2)) > 0:
                iller.append((m.group(1), int(m.group(2)), did))
        memur = "memur" in ad
        for il_ad, sayi, did in iller:
            anahtar = f"{ad}|{did}"
            e = onb.get(anahtar)
            url = f"{taban}?idId={did}&il={did}"
            if not nz.izin(url):
                # robots.txt il sayfalarının taranmasına izin vermiyor: sadece bağlantı ver
                out.append(yeni_ilan(
                    baslik=f"İŞKUR {'kamu memur' if memur else 'kurum dışı kamu işçi'} alım ilanları: {il_ad} ({sayi} ilan). Listeyi İŞKUR'da aç",
                    kurum="İŞKUR", il=il_ad, kaynak="İŞKUR", link=url, metin_yok=True,
                    kadro_turu="Memur" if memur else "İşçi", kpss="" if memur else "Şartsız"))
                continue
            if e and e.get("sayi") == sayi and time.time() - e.get("ts", 0) < 3 * 3600:
                satirlar = e["satirlar"]
            else:
                try:
                    rr = nz.get(url)
                    rr.raise_for_status()
                except Yasak:
                    raise
                except Exception:
                    continue
                satirlar = []
                for tr in HTMLParser(rr.text).css("tr.clickable-row"):
                    td = tr.css("td")
                    if len(td) < 2:
                        continue
                    satirlar.append({"tarih": temiz(td[0].text()), "baslik": temiz(td[1].text()),
                                     "pdf": tr.attributes.get("data-file-url") or ""})
                onb[anahtar] = {"sayi": sayi, "ts": time.time(), "satirlar": satirlar}
                yaz_json(F_ISKUR, onb)
            for s in satirlar:
                link = urljoin(taban, s["pdf"]) if s["pdf"] else taban
                # başlık: "KURUM ... (Unvan)" biçimi
                kurum = s["baslik"].split(" - ")[0] if " - " in s["baslik"] else s["baslik"].split("(")[0].strip()
                out.append(yeni_ilan(
                    baslik=s["baslik"], kurum=kurum, il=il_ad, son_tarih=tarih_coz(s["tarih"]),
                    kaynak="İŞKUR", link=link,
                    kadro_turu="Memur" if memur else "İşçi", kpss="" if memur else "Şartsız"))
    return out


ANAHTAR = ("alım", "alacak", "sınav", "kadro", "memur", "sözleşmeli", "kpss", "mülakat", "başvuru", "işçi", "ilan")
ELE = ("ihale", "satış", "basın", "tören", "sonuç", "mevzuat", "hâkim", "hakim", "savcı", "cenaze", "anma",
       "kutlama", "ziyaret", "tebrik")


def sayfalar_tara(nz):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    out = []
    hata = []
    for s in oku_json(F_SAYFALAR, []):
        try:
            r = nz.get(s["url"])
            r.raise_for_status()
            for a in HTMLParser(r.text).css("a"):
                m = temiz(a.text())
                if len(m) < 25:
                    continue
                k = tr_kucuk(m)
                if not any(x in k for x in ANAHTAR) or any(x in k for x in ELE):
                    continue
                href = a.attributes.get("href") or ""
                if not href or href.startswith(("#", "javascript:")):
                    continue
                out.append(yeni_ilan(baslik=m, kurum=s["ad"], kaynak=s["ad"], tur="duyuru",
                                     link=urljoin(s["url"], href), kadro_turu="Duyuru"))
        except Exception as e:
            hata.append(f"{s.get('ad')}: {type(e).__name__} {e}")
    for h in hata:  # bir sayfa bozuksa diğerleri çalışmaya devam eder
        TARAMA["hatalar"].append({"kaynak": "Kurum sayfaları", "neden": h[:300]})
    return out


def haber_tara(nz):
    r = nz.get("https://www.isinolsa.com/feed")
    r.raise_for_status()
    kok = ET.fromstring(r.content)
    out = []
    for it in kok.iter("item"):
        yayin = ""
        try:
            from email.utils import parsedate_to_datetime
            yayin = parsedate_to_datetime(it.findtext("pubDate") or "").date().isoformat()
        except Exception:
            pass
        out.append(yeni_ilan(baslik=temiz(it.findtext("title") or ""), kaynak="isinolsa.com", tur="haber",
                             link=temiz(it.findtext("link") or ""), yayin_tarihi=yayin))
    return out


# yeni kaynak = bir satır
KAYNAKLAR = (
    ("kpssvakti.com", kpssvakti_tara),
    ("kamuilantakvimi.com", kamuilantakvimi_tara),
    ("kamuilan.sbb.gov.tr", sbb_tara),
    ("Kariyer Kapısı", kariyerkapisi_tara),
    ("İŞKUR", iskur_tara),
    ("Kurum sayfaları", sayfalar_tara),
    ("Haber (isinolsa.com)", haber_tara),
)


# ------------------------------------------------------------ birleştirme

def _anahtar(il):
    return norm(il["kurum"])[:14] + "|" + il["son_tarih"]


def _bos_doldur(hedef, kaynak):
    for alan in ("kpss", "kontenjan", "bolum", "kadro_turu", "il", "ogrenim"):
        if not hedef.get(alan) and kaynak.get(alan):
            hedef[alan] = kaynak[alan]


def _iskur_unvan(baslik):
    m = re.search(r"\(([^()]+)\)", baslik)
    return norm(m.group(1)) if m else ""


def birlestir(liste):
    """Aynı ilan: kurum normalize ilk 14 karakter + aynı son başvuru tarihi."""
    tarihli = [i for i in liste if i["tur"] == "ilan" and i["son_tarih"] and i["kurum"]]
    tarihsiz = [i for i in liste if i["tur"] == "ilan" and not (i["son_tarih"] and i["kurum"])]
    diger = [i for i in liste if i["tur"] != "ilan"]
    sonuc = []
    harita = {}
    for il in tarihli:
        k = _anahtar(il)
        hedef = None
        for aday in harita.get(k, []):
            iskur_a, iskur_b = aday["kaynak"] == "İŞKUR", il["kaynak"] == "İŞKUR"
            if iskur_a and iskur_b:
                ok = norm(aday["baslik"]) == norm(il["baslik"])
            elif iskur_a or iskur_b:
                isk, dig = (aday, il) if iskur_a else (il, aday)
                unvan = _iskur_unvan(isk["baslik"])
                ok = (not unvan) or unvan in norm(dig["baslik"])
            else:
                ok = True
            if ok:
                hedef = aday
                break
        if hedef is None:
            il["_anahtar"] = k
            harita.setdefault(k, []).append(il)
            sonuc.append(il)
        else:
            if hedef["kaynak"] != il["kaynak"] and not any(d["kaynak"] == il["kaynak"] for d in hedef["diger_kaynaklar"]):
                hedef["diger_kaynaklar"].append({"kaynak": il["kaynak"], "link": il["link"]})
            _bos_doldur(hedef, il)
    # ikinci tur: tarihsiz kayıtlar (Kariyer Kapısı)
    for il in tarihsiz:
        n = norm(il["kurum"])[:14]
        adaylar = [s for s in sonuc if n and norm(s["kurum"])[:14] == n]
        if len(adaylar) == 1 and il["kaynak"] != "İŞKUR":
            hedef = adaylar[0]
            if not any(d["kaynak"] == il["kaynak"] for d in hedef["diger_kaynaklar"]):
                hedef["diger_kaynaklar"].append({"kaynak": il["kaynak"], "link": il["link"]})
            _bos_doldur(hedef, il)
        else:
            il["_anahtar"] = "tarihsiz|" + norm(il["kaynak"] + il["baslik"] + il["kurum"])
            sonuc.append(il)
    for il in diger:
        il["_anahtar"] = il["tur"] + "|" + norm(il["kaynak"] + il["baslik"])
        sonuc.append(il)
    for il in sonuc:
        if il["kaynak"] == "İŞKUR" or il["tur"] == "ilan" and "_anahtar" in il and il["_anahtar"].startswith("tarihsiz"):
            il["_anahtar"] += "|" + norm(il["baslik"])
        il["id"] = hashlib.sha1(il.pop("_anahtar").encode("utf-8")).hexdigest()[:16]
    return sonuc


# ------------------------------------------------------------ uygunluk

LISANS_UNVAN = ("mühendis", "psikolog", "avukat", "hekim", "doktor", "öğretim", "müfettiş", "kontrolör",
                "uzman yardımcısı", "mimar", "eczacı", "diş tabibi", "sosyolog", "ekonomist", "denetçi",
                "araştırmacı", "şehir plancısı", "diyetisyen", "fizyoterapist", "biyolog", "kimyager", "istatistikçi")
EHLIYET_UNVAN = ("otobüs", "kamyon", "tır ", "tır şoför", "çekici", "iş makinesi", "forklift", "vinç",
                 "greyder", "dozer", "ekskavatör", "kepçe", "ağır vasıta", "minibüs şoför")
MESLEK_UNVAN = ("aşçı", "kaynakçı", "hemşire", "öğretmen", "veteriner", "ebe", "tekniker", "teknisyen yardımcısı",
                "usta", "kalfa", "elektrikçi", "tesisatçı", "marangoz", "tornacı", "kasap", "berber", "terzi",
                "sağlık teknikeri", "ameliyathane", "anestezi", "paramedik", "itfaiye eri")
FIZIKSEL = ("beden işçi", "temizlik", "çöp", "çevre temizlik", "park bahçe", "bahçıvan", "yükleyici", "hamal",
            "inşaat", "betonarme", "kaynak", "tarım", "orman işçi", "sera", "hayvan bakıcı", "barınak", "itfaiye",
            "güvenlik görevlisi", "koruma ve güvenlik", "bekçi", "şoför", "sürücü", "operatör", "boyacı", "kasap",
            "yangın söndürme", "mezarlık", "cenaze", "su sayacı", "tesisatçı", "elektrik ustası", "usta")
MASABASI = ("büro", "bilgisayar", "veri hazırlama", "veri giriş", "destek personeli", "zabıt", "kâtip", "katip",
            "sekreter", "santral", "idari", "işletmeni", "ofis", "tekniker", "teknisyen", "memur", "sözleşmeli personel")
ASKERI = ("uzman erbaş", "astsubay", "subay", "komando", "jandarma uzman", "sözleşmeli er", "polis meslek")
OZEL_KOTA = ("engelli", "malul", "eski hükümlü", "terör mağduru", "şehit yakını", "şehit ve gazi")


def kpss_grubu(il):
    t = tr_kucuk(il["baslik"] + " " + il["kadro_turu"] + " " + il["kpss"])
    if "şartsız" in t or "kpss şartı aranmamaktadır" in t:
        return "sartsiz"
    if re.search(r"\bişçi\b|işçi alım|sürekli işçi|geçici işçi", t):
        return "sartsiz"
    if re.search(r"memur|sözleşmeli|zabıt kâtib|zabıt katib|koruma|güvenlik|uzman erbaş|astsubay|subay|p\s?\d{1,3}", t):
        return "sartli"
    return "belirsiz"


def _kapsar(ogrenim):
    """Öğrenim alanı lise düzeyini kapsıyor mu? True / False / None (boş)."""
    o = norm(ogrenim)
    if not o:
        return None
    if any(x in o for x in ("ortaogretim", "lise", "ilkogretim", "ortaokul", "ilkokul", "okurYazar".lower())):
        return True
    return False


def uygunluk(il, profil=None):
    """(durum, nedenler): durum uygun / kontrol / degil."""
    profil = profil or oku_json(F_PROFIL, {})
    baslik = tr_kucuk(il["baslik"])
    unvan_metni = baslik + " " + tr_kucuk(il.get("bolum", ""))
    nedenler = []
    kontrol, degil = [], []
    ilgili = any(x in unvan_metni for x in profil.get("ilgili_unvanlar", []) if len(x) > 3)

    if "iptal" in baslik or "düzeltme ilanı" in baslik:
        return "degil", ["Başlıkta iptal / düzeltme ilanı ifadesi var"]
    if not profil.get("ozel_durum") and any(x in baslik for x in OZEL_KOTA):
        return "degil", ["Özel kota ilanı (engelli/malul/eski hükümlü vb.); sende özel durum yok"]
    for x in profil.get("istenmeyen_kadrolar", []):
        if x and tr_kucuk(x) in baslik:
            return "degil", [f"İstemediğin kadro: {x}"]

    # --- çalışma tercihi: masa başı, yormayan iş; maaş en az memur maaşı kadar (işçi kadroları altında kalır)
    kadro = baslik + " " + tr_kucuk(il.get("kadro_turu", ""))
    masa = any(x in unvan_metni for x in MASABASI)
    isci = bool(re.search(r"\bişçi", kadro))
    if any(x in baslik for x in FIZIKSEL) and not any(x in baslik for x in ("büro", "bilgisayar", "veri", "destek personeli")):
        return "degil", ["Ağır/fiziksel veya vardiyalı iş; masa başı yormayan iş istiyorsun"]
    if isci and not masa:
        return "degil", ["İşçi kadrosu: maaş memur maaşının altında kalır (isteğin: en az memur maaşı)"]
    if isci and masa:
        kontrol.append("İşçi statüsü ama büro/bilgisayar işi; maaşı ve statüyü ilandan doğrula (memur maaşından düşük olabilir)")
    elif "hizmetli" in baslik:
        kontrol.append("Hizmetli kadrosu: memur maaşı ama bazı işleri fiziksel olabilir, ilan metnine bak")
    elif masa and re.search(r"memur|sözleşmeli|destek personeli", kadro):
        nedenler.append("Masa başı memur/sözleşmeli kadro: maaş memur ölçeğinde")

    kapsam = _kapsar(il["ogrenim"])
    if kapsam is None:
        if any(x in baslik for x in LISANS_UNVAN) and not profil.get("ogrenim_seviyesi") == "lisans":
            degil.append("Öğrenim bilgisi yok ama unvan lisans/uzmanlık istiyor gibi")
    elif kapsam is False:
        degil.append(f"Öğrenim: «{il['ogrenim']}» lise düzeyini kapsamıyor (sen lise mezunusun, ön lisansı henüz bitirmedin)")
    else:
        nedenler.append(f"Öğrenim uygun: {il['ogrenim']}")

    if any(x in baslik for x in EHLIYET_UNVAN):
        degil.append("C-D-E sınıfı ehliyet gerekir, sende B var")
    if not ilgili and any(x in baslik for x in MESLEK_UNVAN):
        degil.append("Belge/deneyim isteyen meslek unvanı")

    if any(x in baslik for x in ASKERI) or "astsubay" in tr_kucuk(il["kadro_turu"]):
        kontrol.append("Askerî kadro: yaş, boy-kilo (BKİ ~29,7) ve askerlik durumu ayrıca incelenmeli")

    kpss = tr_kucuk(il["kpss"])
    ptur = profil.get("puan_turu", "").lower()
    if "şartsız" in kpss:
        nedenler.append("KPSS şartsız: puan düşmez")
    elif ptur and re.search(rf"\b{ptur}\b", kpss.replace(" ", "")) or (ptur and ptur in kpss.replace(" ", "")):
        nedenler.append(f"{ptur.upper()} geçiyor: puanın yeterli olabilir, alt puanı doğrula")
    elif re.search(r"p\s?\d{1,3}", kpss):
        kontrol.append(f"KPSS puan türü farklı ({il['kpss']}); sende {ptur.upper()} var")
    elif not kpss:
        kontrol.append("KPSS bilgisi yok")

    if degil:
        return "degil", degil + nedenler
    if kontrol or kapsam is None or not kpss:
        if kapsam is None:
            kontrol.append("Öğrenim bilgisi yok")
        return "kontrol", kontrol + nedenler
    return "uygun", nedenler


def tercih(il, profil):
    """Tercih edilen il ve kadro rozetleri."""
    t = []
    ilmetin = tr_kucuk(il.get("il", "") + " " + il.get("baslik", ""))
    for i in profil.get("tercih_iller", []):
        if tr_kucuk(i) in ilmetin:
            t.append(f"Tercih ili: {i}")
            break
    kmetin = tr_kucuk(il.get("baslik", "") + " " + il.get("kurum", "") + " " + il.get("kadro_turu", ""))
    for x in profil.get("istenen_kadrolar", []):
        if x and tr_kucuk(x) in kmetin:
            t.append(f"Tercih edilen kadro: {x}")
            break
    return t


def son_durum(il, profil):
    d, n = uygunluk(il, profil)
    a = il.get("analiz") or {}
    nedenler = list(n)
    kanitlar = []
    for b in a.get("bulgu", []):
        kanitlar.append(b)
    if a.get("durum") == "ret":
        d = "degil"
    elif d == "uygun" and any(b["seviye"] == "uyari" and not b.get("hafif") for b in a.get("bulgu", [])):
        d = "kontrol"
    if a.get("neden"):
        nedenler.append(a["neden"])
    return d, nedenler, kanitlar


# ------------------------------------------------------------ tarama

TARAMA = {"calisiyor": False, "mesaj": "", "son": "", "hatalar": [], "sayilar": {}, "baslangic": 0}
AYAR = {"otomatik_tarama_dk": 60}
SONRAKI = {"zaman": ""}


def tarama():
    if TARAMA["calisiyor"]:
        return
    TARAMA.update(calisiyor=True, mesaj="Kaynaklar taranıyor…", hatalar=[], sayilar={}, baslangic=time.time())
    try:
        nz = Nazik()
        profil = oku_json(F_PROFIL, {})
        toplam = []
        for ad, fn in KAYNAKLAR:
            TARAMA["mesaj"] = f"Taranıyor: {ad}…"
            try:
                sonuc = fn(nz)
                print(f"[tara] {ad}: {len(sonuc)} ilan", flush=True)
                TARAMA["sayilar"][ad] = len(sonuc)
                toplam.extend(sonuc)
            except Yasak as e:
                TARAMA["hatalar"].append({"kaynak": ad, "neden": f"robots.txt tarama izni vermiyor: {e}"})
                print(f"[tara] {ad}: HATA {e}", flush=True)
            except Exception as e:
                TARAMA["hatalar"].append({"kaynak": ad, "neden": f"{type(e).__name__}: {e}"[:300]})
                print(f"[tara] {ad}: HATA {type(e).__name__}: {e}", flush=True)
        birlesik = birlestir(toplam)
        kayit = oku_json(F_ILAN, {"meta": {}, "ilanlar": {}})
        eski = kayit.get("ilanlar", {})
        ilk = not kayit.get("meta", {}).get("ilk_tarama")
        if ilk:
            kayit["meta"]["ilk_tarama"] = simdi()
        zaman, gun = simdi(), bugun()
        yeni = {}
        for il in birlesik:
            e = eski.get(il["id"])
            il["first_seen"] = e["first_seen"] if e else zaman
            il["last_seen"] = zaman
            il["ilk_tarama_ilani"] = e.get("ilk_tarama_ilani", False) if e else ilk
            if e and e.get("analiz"):
                il["analiz"] = e["analiz"]
            yeni[il["id"]] = il
        # bu taramada görülmeyenleri koru (kaynak hata verdiyse kaybolmasın)
        for k, e in eski.items():
            if k not in yeni:
                yeni[k] = e
        for il in yeni.values():
            il["uygunluk"], il["nedenler"] = uygunluk(il, profil)
        # analiz
        try:
            gorulen = [il for il in yeni.values() if il["last_seen"] == zaman]
            analiz.analiz_calistir(gorulen, profil, nz, lambda i: uygunluk(i, profil), gun,
                                   lambda m: TARAMA.update(mesaj=m))
        except Exception as e:
            TARAMA["hatalar"].append({"kaynak": "İlan metni analizi", "neden": f"{type(e).__name__}: {e}"[:300]})
        kayit["ilanlar"] = yeni
        kayit["meta"]["son_tarama"] = simdi()
        yaz_json(F_ILAN, kayit)
        TARAMA["son"] = simdi()
    except Exception as e:
        TARAMA["hatalar"].append({"kaynak": "Tarama", "neden": f"{type(e).__name__}: {e}"[:300]})
    finally:
        TARAMA.update(calisiyor=False, mesaj="")
        planla()


def tarama_baslat():
    if not TARAMA["calisiyor"]:
        threading.Thread(target=tarama, daemon=True).start()


def planla():
    dk = AYAR.get("otomatik_tarama_dk", 60)
    SONRAKI["zaman"] = (datetime.now() + timedelta(minutes=dk)).isoformat(timespec="seconds") if dk else ""


def zamanlayici():
    while True:
        time.sleep(30)
        try:
            if AYAR.get("otomatik_tarama_dk") and SONRAKI["zaman"] and not TARAMA["calisiyor"]:
                if datetime.now() >= datetime.fromisoformat(SONRAKI["zaman"]):
                    tarama_baslat()
        except Exception:
            pass


# ------------------------------------------------------------ API

def api_ilanlar():
    profil = oku_json(F_PROFIL, {})
    durum = oku_json(F_DURUM, {})
    kayit = oku_json(F_ILAN, {"meta": {}, "ilanlar": {}})
    gun = bugun()
    ilk = kayit.get("meta", {}).get("ilk_tarama", "")
    liste = []
    for il in kayit.get("ilanlar", {}).values():
        if il["tur"] == "ilan" and il["son_tarih"] and il["son_tarih"] < gun:
            continue
        gorulme = il["last_seen"][:10]
        if il["tur"] == "ilan" and not il["son_tarih"]:
            if (date.today() - date.fromisoformat(gorulme)).days >= 3:
                continue
        if il["tur"] == "duyuru" and (date.today() - date.fromisoformat(il["first_seen"][:10])).days > 14:
            continue
        d, nedenler, kanit = son_durum(il, profil)
        x = {k: v for k, v in il.items() if k not in ("analiz", "nedenler", "uygunluk")}
        x.update(uygunluk=d, nedenler=nedenler, kanit=kanit, kpss_grubu=kpss_grubu(il), tercih=tercih(il, profil))
        a = il.get("analiz") or {}
        x["analiz_durumu"] = a.get("metin_durumu", "")
        age = (date.today() - date.fromisoformat(il["first_seen"][:10])).days
        x["yeni"] = bool(not il.get("ilk_tarama_ilani") and age < 3)
        x["kalan_gun"] = (date.fromisoformat(il["son_tarih"]) - date.today()).days if il["son_tarih"] else None
        x["isaret"] = durum.get(il["id"], {})
        liste.append(x)
    liste.sort(key=lambda i: (0 if any(t.startswith("Tercih edilen kadro") for t in i["tercih"]) else 1,
                              i["son_tarih"] or "9999-99-99", i["baslik"]))
    return {"profil": {k: profil.get(k) for k in ("ad", "puan", "puan_turu", "yas", "ogrenim_seviyesi")},
            "ayar": AYAR, "sonraki_tarama": SONRAKI["zaman"], "bugun": gun, "ilanlar": liste,
            "tarama": {k: TARAMA[k] for k in ("calisiyor", "mesaj", "son", "hatalar", "sayilar")}}


class Handler(BaseHTTPRequestHandler):
    server_version = "KPSSPanel/1.0"

    def log_message(self, *a):
        pass

    def _gonder(self, kod, govde, tip="application/json; charset=utf-8"):
        b = govde if isinstance(govde, bytes) else govde.encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", tip)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        yol = urlsplit(self.path).path
        if yol in ("/", "/index.html"):
            self._gonder(200, (KLASOR / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif yol == "/api/ilanlar":
            self._gonder(200, json.dumps(api_ilanlar(), ensure_ascii=False))
        else:
            self._gonder(404, "{}")

    def do_POST(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        if self.headers.get("X-Panel") != "1" or host not in ("127.0.0.1", "localhost"):
            self._gonder(403, '{"hata":"yasak"}')
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            veri = json.loads(self.rfile.read(n) or b"{}") if n < 20000 else {}
        except Exception:
            veri = {}
        yol = urlsplit(self.path).path
        if yol == "/api/yenile":
            tarama_baslat()
            self._gonder(200, '{"ok":true}')
        elif yol == "/api/ayar":
            dk = veri.get("otomatik_tarama_dk")
            if dk in (0, 30, 60, 180):
                AYAR["otomatik_tarama_dk"] = dk
                yaz_json(F_AYAR, AYAR)
                planla()
                self._gonder(200, '{"ok":true}')
            else:
                self._gonder(400, '{"hata":"gecersiz"}')
        elif yol == "/api/isaret":
            alan, deger, iid = veri.get("alan"), veri.get("deger"), str(veri.get("id", ""))
            if alan not in ("takip", "basvurdum", "gizli", "not") or not iid:
                self._gonder(400, '{"hata":"gecersiz"}')
                return
            if alan == "not":
                deger = str(deger or "")[:2000]
            else:
                deger = bool(deger)
            d = oku_json(F_DURUM, {})
            d.setdefault(iid, {})[alan] = deger
            yaz_json(F_DURUM, d)
            self._gonder(200, '{"ok":true}')
        else:
            self._gonder(404, "{}")


def sunucu_ac():
    for port in range(8765, 8775):
        try:
            return ThreadingHTTPServer(("127.0.0.1", port), Handler), port
        except OSError:
            continue
    raise SystemExit("8765-8774 arası tüm portlar dolu.")


def main():
    AYAR.update(oku_json(F_AYAR, {"otomatik_tarama_dk": 60}))
    if "--bir-kez" in sys.argv:  # doğrulama: tara, dağılımı yaz, çık
        tarama()
        d = api_ilanlar()
        dag = {}
        for i in d["ilanlar"]:
            dag[i["uygunluk"]] = dag.get(i["uygunluk"], 0) + 1
        print("[dagilim]", dag)
        for i in [x for x in d["ilanlar"] if x["uygunluk"] == "degil"][:3]:
            print("[elenen]", i["baslik"][:80], "→", "; ".join(i["nedenler"])[:200])
        print("[hatalar]", d["tarama"]["hatalar"])
        return
    srv, port = sunucu_ac()
    print(f"KPSS Panel: http://127.0.0.1:{port}  (kapatmak için bu pencereyi kapat)", flush=True)
    threading.Thread(target=zamanlayici, daemon=True).start()
    planla()
    if "--tarayici-acma" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")).start()
    tarama_baslat()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
