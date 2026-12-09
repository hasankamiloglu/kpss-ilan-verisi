"""kamuilantakvimi haber detay sayfasından kesin tarih/şart çıkarır (yalnız sayfada açıkça yazılanlar)."""
import html, re
AY = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
      "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
TAR = r"(\d{1,2})\s+(ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\s+(20\d{2})"

def _k(s):
    return s.replace("İ", "i").replace("I", "ı").lower()

def _iso(m):
    return "%s-%02d-%02d" % (m[2], AY[m[1]], int(m[0]))

def metin(htm):
    t = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", htm)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"\s+", " ", t)
    i = t.find("Haberin Ayrıntıları")
    return t[i:i + 7000] if i >= 0 else t[:7000]

def detay_coz(htm):
    t = _k(metin(htm))
    d = {"v": 2}
    r = re.search(r"son başvuru(?: tarihi)?\s*:?\s*" + TAR, t)
    if r:
        d["son"] = _iso(r.groups())
    r = re.search(r"(?:başvuru|müracaat)(?:lar)?[^.]{0,60}?" + TAR + r"[^.]{0,30}?başla[^.]{0,60}?" + TAR + r"[^.]{0,30}?sona", t)
    if r:
        g = r.groups()
        d["bas"] = _iso(g[:3]); d.setdefault("son", _iso(g[3:6]))
    else:
        r = re.search(r"başvuru başlangıç tarihi\s*:?\s*" + TAR, t)
        if r:
            d["bas"] = _iso(r.groups())
    r = re.search(r"sınav tarihi\s*:?\s*" + TAR, t)
    if r:
        d["sinav"] = _iso(r.groups())
    r = re.search(r"sonuç(?:lar)?[^.]{0,40}?(?:tarihi|ilan)\s*:?\s*" + TAR, t)
    if r:
        d["sonuc"] = _iso(r.groups())
    r = re.search(r"p\s?(\d{1,3})[^.]{0,40}?en az (\d{2,3}(?:[.,]\d+)?) puan", t)
    if r:
        d["kpssTur"] = "P" + r.group(1)
        d["kpssMin"] = float(r.group(2).replace(",", "."))
    r = re.search(r"en az (lisans|ön ?lisans|lise|ortaöğretim) mezunu", t)
    if r:
        w = r.group(1)
    else:
        bul = {("lisans" if x == "lisans" else "onlisans" if "ön" in x else "lise") for x in
               re.findall(r"(?<![a-zçğıöşü])(lisans|ön ?lisans|lise|ortaöğretim) mezun", t)}
        w = {"lisans": "lisans", "onlisans": "ön lisans", "lise": "lise"}[bul.pop()] if len(bul) == 1 else None
    if w:
        d["ogrenim"] = "lisans" if w == "lisans" else "onlisans" if "ön" in w else "lise"
    r = re.search(r"\b([a-gm]\d?) sınıfı sürücü", t)
    if r:
        d["ehliyet"] = r.group(1).upper()
    return d
