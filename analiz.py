"""İlan metnini indirir ve profile göre eleme yapar. Ortak nazik HTTP istemcisi de burada."""
import hashlib
import io
import json
import re
import threading
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ANALIZ_SURUMU = 2
UA = "KPSS-Rehber-ilan-tarayici/1.0 (kisisel, nazik, robots.txt kurallarina uyar; +https://github.com/hasankamiloglu/kpss-ilan-verisi)"
BEKLEME = 1.5
KLASOR = Path(__file__).parent
METIN_DIR = KLASOR / "data" / "metin"
ONBELLEK_SN = 3 * 24 * 3600
MAX_BAYT = 6 * 1024 * 1024
ATLANAN_HOSTLAR = ("kamuilan.sbb.gov.tr", "kariyerkapisi.gov.tr", "ilan.gov.tr")


class Yasak(Exception):
    """robots.txt izin vermiyor."""


class Nazik:
    """User-Agent, istekler arası bekleme ve robots.txt kuralına uyan istemci."""

    def __init__(self):
        self.client = httpx.Client(headers={"User-Agent": UA}, timeout=25, follow_redirects=True)
        self._son = 0.0
        self._robots = {}
        self._lock = threading.Lock()

    def _bekle(self):
        with self._lock:
            gecen = time.time() - self._son
            if gecen < BEKLEME:
                time.sleep(BEKLEME - gecen)
            self._son = time.time()

    def izin(self, url):
        p = urlsplit(url)
        taban = f"{p.scheme}://{p.netloc}"
        if taban not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._bekle()
                r = self.client.get(taban + "/robots.txt")
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                elif r.status_code in (401, 403):
                    rp.disallow_all = True
                else:
                    rp.allow_all = True
            except Exception:
                rp.allow_all = True
            self._robots[taban] = rp
        return self._robots[taban].can_fetch(UA, url)

    def get(self, url, **kw):
        if not self.izin(url):
            raise Yasak(f"robots.txt izin vermiyor: {url}")
        self._bekle()
        return self.client.get(url, **kw)

    def get_sinirli(self, url, limit=MAX_BAYT):
        """Boyut sınırıyla indir; limit aşılırsa None döner."""
        if not self.izin(url):
            raise Yasak(f"robots.txt izin vermiyor: {url}")
        self._bekle()
        with self.client.stream("GET", url) as r:
            r.raise_for_status()
            if int(r.headers.get("content-length", 0) or 0) > limit:
                return None, r
            veri = bytearray()
            for parca in r.iter_bytes():
                veri.extend(parca)
                if len(veri) > limit:
                    return None, r
            return bytes(veri), r


# ---------------------------------------------------------------- metin indirme

def _hash(url):
    return hashlib.sha1(url.encode("utf-8")).hexdigest()


def onbellekten(url):
    f = METIN_DIR / (_hash(url) + ".json")
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _kaydet(url, metin, neden):
    METIN_DIR.mkdir(parents=True, exist_ok=True)
    (METIN_DIR / (_hash(url) + ".json")).write_text(
        json.dumps({"url": url, "ts": time.time(), "metin": metin, "neden": neden}, ensure_ascii=False),
        encoding="utf-8")


def onbellek_temizle():
    if not METIN_DIR.exists():
        return
    for f in METIN_DIR.glob("*.json"):
        if time.time() - f.stat().st_mtime > ONBELLEK_SN:
            try:
                f.unlink()
            except OSError:
                pass


def _html_metin(html):
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    agac = HTMLParser(html)
    for sel in ("script", "style", "nav", "header", "footer", "noscript"):
        for n in agac.css(sel):
            n.decompose()
    govde = agac.body or agac.root
    t = govde.text(separator="\n") if govde else ""
    return re.sub(r"\n\s*\n+", "\n", t).strip()


def _pdf_metin(veri):
    from pypdf import PdfReader
    okuyucu = PdfReader(io.BytesIO(veri))
    parcalar = []
    for sayfa in okuyucu.pages[:15]:
        try:
            parcalar.append(sayfa.extract_text() or "")
        except Exception:
            pass
    return "\n".join(parcalar).strip()


OCR_DOSYA = Path("data/ocr_onbellek.json")


def _ocr_oku():
    try:
        return json.loads(OCR_DOSYA.read_text("utf-8"))
    except Exception:
        return {}


def _ocr_pdf(veri):
    """Taranmış PDF'in ilk 2 sayfasını tesseract ile okur. Araç yoksa '' döner."""
    import shutil, subprocess, tempfile
    if not (shutil.which("tesseract") and shutil.which("pdftoppm")):
        return ""
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "a.pdf"
        pdf.write_bytes(veri)
        try:
            subprocess.run(["pdftoppm", "-r", "200", "-l", "2", "-png", str(pdf), str(Path(d) / "s")],
                           check=True, timeout=90, capture_output=True)
        except Exception:
            return ""
        metin = []
        for png in sorted(Path(d).glob("s*.png")):
            try:
                r = subprocess.run(["tesseract", str(png), "-", "-l", "tur", "--psm", "6"],
                                   timeout=90, capture_output=True, text=True)
                metin.append(r.stdout)
            except Exception:
                pass
        return "\n".join(metin).strip()


def metin_indir(nazik, url):
    """(metin, neden) döner. Metin okunamazsa metin '' ve neden dolu olur. 3 gün önbellek."""
    c = onbellekten(url)
    if c and time.time() - c["ts"] < ONBELLEK_SN:
        return c["metin"], c["neden"]
    try:
        veri, r = nazik.get_sinirli(url)
    except Yasak as e:
        return "", f"robots.txt yasak ({e})"
    except Exception as e:
        return "", f"indirilemedi: {type(e).__name__}"
    if veri is None:
        return "", "dosya 6 MB'dan büyük"
    tip = r.headers.get("content-type", "").lower()
    try:
        if "pdf" in tip or url.lower().split("?")[0].endswith(".pdf") or veri[:4] == b"%PDF":
            metin = _pdf_metin(veri)
            neden = "" if len(metin) >= 300 else "PDF taranmış görüntü"
            if len(metin) < 300:
                oc = _ocr_oku()
                anahtar = hashlib.sha1(url.encode()).hexdigest()[:16]
                if anahtar in oc:
                    metin = oc[anahtar]
                else:
                    metin = _ocr_pdf(veri)
                    if metin:
                        oc[anahtar] = metin
                        OCR_DOSYA.parent.mkdir(exist_ok=True)
                        OCR_DOSYA.write_text(json.dumps(oc, ensure_ascii=False), "utf-8")
                neden = "OCR ile okundu" if len(metin) >= 150 else "PDF taranmış görüntü (OCR okuyamadı)"
                if len(metin) >= 150:
                    _kaydet(url, metin, neden)
                    return metin, neden
        else:
            html = veri.decode(r.encoding or "utf-8", errors="replace")
            metin = _html_metin(html)
            neden = "" if len(metin) >= 300 else "sayfa JavaScript ile yükleniyor"
    except Exception as e:
        return "", f"metin çıkarılamadı: {type(e).__name__}"
    if len(metin) < 300:
        metin = ""
    _kaydet(url, metin, neden)
    return metin, neden


# ---------------------------------------------------------------- analiz

def _kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def _kanit(metin, bas, son):
    a = max(0, bas - 90)
    b = min(len(metin), son + 110)
    return re.sub(r"\s+", " ", metin[a:b]).strip()[:220]


def _say(s):
    return float(s.replace(",", "."))


def analiz_et(metin, profil, baslik=""):
    """{"durum": ret|uyari|ok, "bulgu": [{"seviye","metin","kanit"}]} döner. Sadece açık şartta 'ret'."""
    bulgu = []

    def ekle(seviye, m, mt=None, hafif=False):
        if any(b["metin"] == m for b in bulgu):
            return
        b = {"seviye": seviye, "metin": m, "kanit": _kanit(metin, mt.start(), mt.end()) if mt else ""}
        if hafif:
            b["hafif"] = True  # bilgi amaçlı uyarı: ilanı "Uygun"dan düşürmez
        bulgu.append(b)

    cok_kadro = bool(re.search(r"personel|kadrolar|ve\s+diğer|çeşitli", _kucuk(baslik or "")))

    t = metin
    k = _kucuk(metin)
    yas = profil.get("yas")
    puan = profil.get("puan")
    ptur = (profil.get("puan_turu") or "").upper()
    boy = profil.get("boy_cm")
    kilo = profil.get("kilo")
    bki = round(kilo / ((boy / 100) ** 2), 1) if boy and kilo else None

    # --- yaş
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]*\)\s*)?yaşını\s+(?:doldurmuş|tamamlamış|bitirmiş)", k):
        alt = int(m.group(1))
        if yas is not None and yas < alt:
            ekle("ret", f"Alt yaş sınırı {alt}, sen {yas} yaşındasın", m)
        else:
            ekle("ok", f"Alt yaş sınırı {alt}: sorun yok", m)
    for m in re.finditer(r"(\d{2})\s*(?:\([^)]*\)\s*)?yaşını\s+(?:geçirmemiş|doldurmamış|aşmamış)\s*olmak"
                         r"|(\d{2})\s*yaşından\s+gün\s+almamış", k):
        ust = int(m.group(1) or m.group(2))
        if yas is not None and yas > ust:
            ekle("ret", f"Üst yaş sınırı {ust}, sen {yas} yaşındasın", m)
        else:
            ekle("ok", f"Üst yaş sınırı {ust}: sorun yok", m)

    # --- cinsiyet
    cins = profil.get("cinsiyet")
    for m in re.finditer(r"(?:yalnızca|sadece)\s+(erkek|kadın)|(erkek|kadın)\s+adaylar(?:ın)?\s+(?:başvur|arasından)", k):
        g = m.group(1) or m.group(2)
        if cins and g != cins:
            ekle("ret", f"İlan yalnızca {g} adaylar için", m)
        else:
            ekle("ok", f"İlan {g} adaylar için, sen uygunsun", m)
        break

    # --- sürücü belgesi
    sahip = {e.upper() for e in profil.get("ehliyet", [])}
    gerek = set()
    ilk = None
    for m in re.finditer(r"\b(b|c1e|c1|ce|c|d1e|d1|de|d|e)\s*(?:sınıfı|sınıf)\s*(?:sürücü|ehliyet)?", k):
        gerek.add(m.group(1).upper())
        ilk = ilk or m
    if gerek:
        eksik = {g for g in gerek if g not in sahip}
        if eksik and not (gerek & sahip):
            ekle("uyari" if cok_kadro else "ret",
                 f"{'/'.join(sorted(gerek))} sınıfı sürücü belgesi isteniyor, sende {'/'.join(sorted(sahip))} var"
                 + (" (ilan birden çok kadro içeriyor, bazıları için olabilir)" if cok_kadro else ""), ilk)
        elif eksik:
            ekle("uyari", f"Birden fazla ehliyet sınıfı geçiyor ({'/'.join(sorted(gerek))}); kendi sınıfın var, ayrıntıyı kontrol et", ilk)
        else:
            ekle("ok", "İstenen sürücü belgesi sende var", ilk)
    elif re.search(r"sürücü\s+belgesi|ehliyet", k):
        m = re.search(r"sürücü\s+belgesi|ehliyet", k)
        ekle("uyari", "Sürücü belgesi şartı geçiyor, sınıfı belirsiz", m, hafif=True)

    # --- KPSS puan türü ve asgari puan
    turler = {x.upper() for x in re.findall(r"kpss\s*\(?\s*(p\s?\d{1,3})", k)}
    turler = {x.replace(" ", "") for x in turler}
    if turler:
        m = re.search(r"kpss\s*\(?\s*p\s?\d{1,3}", k)
        if ptur in turler:
            ekle("ok", f"KPSS puan türü {ptur} geçiyor", m)
        else:
            ekle("uyari", f"İlan {'/'.join(sorted(turler))} puan türünü anıyor; sende {ptur} var, doğrula", m)
    asgariler = []
    for m in re.finditer(r"kpss[^.\n]{0,120}?(\d{2}(?:[.,]\d+)?)\s*(?:ve\s+üzeri|puan|veya\s+üzeri)", k):
        try:
            a = _say(m.group(1))
        except ValueError:
            continue
        if 30 <= a <= 100:
            asgariler.append((a, m))
    if asgariler and puan is not None:
        en_dusuk = min(asgariler, key=lambda x: x[0])
        en_yuksek = max(asgariler, key=lambda x: x[0])
        if en_dusuk[0] > puan:
            ekle("ret", f"Asgari KPSS puanı {en_dusuk[0]:g}, senin puanın {puan:.2f}", en_dusuk[1])
        elif en_yuksek[0] > puan:
            ekle("uyari", f"Bazı kadrolarda asgari KPSS puanı {en_yuksek[0]:g} (senin puanın {puan:.2f}); kendi kadronu kontrol et", en_yuksek[1])
        else:
            ekle("ok", f"Asgari KPSS puanı en çok {en_yuksek[0]:g}, puanın {puan:.2f} yeterli", en_yuksek[1])

    # --- öğrenim düzeyi
    m = re.search(r"en\s+az\s+(lisans|ön\s*lisans|yüksekokul|fakülte)", k)
    if m and re.search(r"ortaöğretim|lise\s+mezunu|lise\s+ve\s+dengi", k):
        ekle("uyari", f"Metinde hem lise hem 'en az {m.group(1)}' düzeyi geçiyor; kendi kadronu kontrol et", m)
    elif m:
        ekle("ret", f"En az {m.group(1)} mezunu isteniyor; sen lise mezunusun (ön lisans öğrencisisin, henüz mezun değilsin)", m)
    else:
        m = re.search(r"ortaöğretim|lise\s+mezunu|lise\s+ve\s+dengi", k)
        if m:
            ekle("ok", "Ortaöğretim (lise) düzeyi geçiyor", m)

    # --- deneyim
    m = re.search(r"en\s+az\s+(\d+)\s*(?:\([^)]*\)\s*)?yıl[^.\n]{0,60}?(?:deneyim|tecrübe|çalışmış)", k)
    if m:
        ekle("ret", f"En az {m.group(1)} yıl deneyim şartı var", m)
    else:
        m = re.search(r"deneyim(?:e)?\s+sahip|tecrübe(?:li)?|iş\s+deneyimi", k)
        if m:
            ekle("uyari", "Deneyim şartı geçiyor, ayrıntıyı kontrol et", m)

    # --- boy / kilo / BKİ
    for m in re.finditer(r"boy[^.\n]{0,60}?(?:en\s+az\s+)?(1[.,]\d{2}|\d{3})\s*(?:m\b|cm|metre|santim)?", k):
        v = m.group(1)
        cm = int(round(_say(v) * 100)) if "," in v or "." in v else int(v)
        if 140 <= cm <= 210 and boy:
            if re.search(r"en\s+az|asgari|az\s+olma", m.group(0)) and boy < cm:
                ekle("ret", f"Boy şartı en az {cm} cm, sen {boy} cm'sin", m)
            else:
                ekle("uyari", f"Boy şartı geçiyor ({cm} cm), senin boyun {boy} cm", m)
            break
    m = re.search(r"(?:vücut\s+kitle\s+indeks\w*|bki)[^.\n]{0,100}?(\d{2}(?:[.,]\d)?)\s*(?:-|ile|ila|ve)\s*(\d{2}(?:[.,]\d)?)", k)
    if m and bki:
        lo, hi = _say(m.group(1)), _say(m.group(2))
        if lo > hi:
            lo, hi = hi, lo
        if bki > hi or bki < lo:
            ekle("ret", f"BKİ aralığı {lo:g}-{hi:g}, senin BKİ'n {bki}", m)
        else:
            ekle("ok", f"BKİ aralığı {lo:g}-{hi:g}, senin BKİ'n {bki}: uygun", m)
    elif re.search(r"vücut\s+kitle|bki|kilo", k):
        m = re.search(r"vücut\s+kitle|bki|kilo", k)
        ekle("uyari", f"Boy/kilo/BKİ ifadesi geçiyor (senin BKİ'n {bki}), kontrol et", m, hafif=True)

    # --- askerlik
    m = re.search(r"askerlik[^.\n]{0,100}?(?:yapmış|muaf|ilişiği)", k)
    if m:
        ekle("uyari", f"Askerlik şartı geçiyor; senin durumun: {profil.get('askerlik')}. Tecilli adayın başvurabilmesi ilana bağlı", m, hafif=True)

    # --- özel kota
    if not profil.get("ozel_durum"):
        m = re.search(r"engelli\s+(?:adaylar|kontenjan|kadro)|eski\s+hükümlü|terör\s+mağdur|şehit\s+(?:yakın|eş|çocuk)", k)
        if m:
            ekle("uyari", "Özel kota ifadesi geçiyor; genel kadro dışında olabilir", m, hafif=True)

    if any(b["seviye"] == "ret" for b in bulgu):
        durum = "ret"
    elif any(b["seviye"] == "uyari" for b in bulgu):
        durum = "uyari"
    else:
        durum = "ok"
    return {"durum": durum, "bulgu": bulgu}


# ---------------------------------------------------------------- toplu çalıştırma

def analiz_calistir(ilanlar, profil, nazik, uygunluk_fn, bugun, durum_cb=None, max_ilan=25):
    """Son başvurusu en yakın, elenmemiş en fazla 25 ilanın metnini inceler; sonucu ilan['analiz'] içine yazar.
    Başarısızlık taramayı bozmaz."""
    adaylar = []
    for il in ilanlar:
        if il.get("tur") != "ilan" or il.get("metin_yok"):
            continue
        if il.get("son_tarih") and il["son_tarih"] < bugun:
            continue
        if uygunluk_fn(il)[0] == "degil":
            continue
        adaylar.append(il)
    adaylar.sort(key=lambda x: x.get("son_tarih") or "9999-99-99")
    adaylar = adaylar[:max_ilan]
    toplam = len(adaylar)
    for i, il in enumerate(adaylar, 1):
        if durum_cb:
            durum_cb(f"İlan metinleri inceleniyor ({i}/{toplam})…")
        try:
            eski = il.get("analiz")
            if eski and eski.get("surum") == ANALIZ_SURUMU and eski.get("metin_durumu") == "ok":
                continue
            linkler = [il.get("link")] + [d.get("link") for d in il.get("diger_kaynaklar", [])]
            linkler = [u for u in linkler if u and urlsplit(u).hostname not in ATLANAN_HOSTLAR]
            if not linkler:
                il["analiz"] = {"surum": ANALIZ_SURUMU, "metin_durumu": "link yok",
                                "durum": "ok", "bulgu": [], "neden": "Metin indirilecek uygun bağlantı yok"}
                continue
            metin, neden, kullanilan = "", "", None
            for u in linkler:
                kes = onbellekten(u) if eski and eski.get("surum") != ANALIZ_SURUMU else None
                if kes and kes.get("metin"):
                    metin, neden, kullanilan = kes["metin"], "", u
                    break
                metin, neden = metin_indir(nazik, u)
                if metin:
                    kullanilan = u
                    break
            if not metin:
                il["analiz"] = {"surum": ANALIZ_SURUMU, "metin_durumu": "okunamadı",
                                "durum": "ok", "bulgu": [], "neden": f"Metin okunamadı: {neden or 'bilinmiyor'}"}
                continue
            sonuc = analiz_et(metin, profil, il.get("baslik", ""))
            sonuc.update({"surum": ANALIZ_SURUMU, "metin_durumu": "ok", "kaynak_link": kullanilan, "neden": ""})
            il["analiz"] = sonuc
        except Exception as e:  # analiz hatası taramayı bozmasın
            il["analiz"] = {"surum": ANALIZ_SURUMU, "metin_durumu": "hata",
                            "durum": "ok", "bulgu": [], "neden": f"Analiz hatası: {type(e).__name__}"}
    onbellek_temizle()
