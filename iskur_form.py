"""İŞKUR 'Kurum Dışı Kamu İşçi Alımı İlan Formu' PDF'inden alan çıkarır.
Taranmış (görüntü) PDF'lerde metin yoktur: boş sonuç döner, uydurma yapılmaz."""
import re

def _k(s):
    return s.replace("İ", "i").replace("I", "ı").lower()

def form_coz(metin):
    if not metin or len(metin) < 200:
        return {}
    m = re.sub(r"[ \t]+", " ", metin)
    t = _k(m)
    s = {}
    r = re.search(r"meslek ad[ıi]\s*:?\s*([^\n]{3,90})", m, re.I)
    if r:
        s["meslek"] = re.sub(r"\s+", " ", r.group(1)).strip(" :.")[:90]
    r = re.search(r"a[çc][ıi]k i[şs] say[ıi]s[ıi]\s*:?\s*(\d{1,4})", t)
    if r:
        s["acikIs"] = int(r.group(1))
    r = re.findall(r"(\d{1,2})[.\-/ ]+(\d{1,2})[.\-/ ]+(20\d{2})", m)
    if len(r) >= 2:
        try:
            s["basvuruSon"] = "%s-%02d-%02d" % (r[-1][2], int(r[-1][1]), int(r[-1][0]))
            b = "%s-%02d-%02d" % (r[-2][2], int(r[-2][1]), int(r[-2][0]))
            # Yalnızca makul bir başvuru aralığıysa (0-60 gün) başlangıç sayılır
            import datetime as _dt
            g = (_dt.date.fromisoformat(s["basvuruSon"]) - _dt.date.fromisoformat(b)).days
            if 0 <= g <= 60:
                s["basvuruBas"] = b
        except Exception:
            pass
    ogr = None
    r = re.search(r"en az\s+(\w+(?:\s+\w+)?)\s+mezun", t)
    if r:
        s["ogrenimKesin"] = True
        w = r.group(1)
        ogr = ("lisans" if w.startswith("lisans") else "onlisans" if "ön" in w or w.startswith("önlisans")
               else "lise" if w.startswith("lise") else "ortaokul" if w.startswith(("ortaokul", "ilköğretim"))
               else "ilkokul" if w.startswith("ilkokul") else None)
    for kalip, d in (() if ogr else (
        (r"lisans mezunu|fakülte(?:si)? mezunu|fakülte mezunu", "lisans"),
        (r"ön ?lisans|myo mezunu|meslek yüksek", "onlisans"),
        (r"lise mezunu|ortaöğretim|lise ve dengi|mesleki ve teknik anadolu", "lise"),
        (r"ortaokul|ilköğretim mezunu", "ortaokul"),
        (r"ilkokul mezunu|okur yazar|ilkokul", "ilkokul"),
    )):
        if re.search(kalip, t):
            ogr = d
            break
    if ogr:
        s["ogrenimForm"] = ogr
    r = re.search(r"(\d{2})\s*(?:ile|-|–)\s*(\d{2})\s*ya[şs]", t)
    if r:
        s["yasAralik"] = [int(r.group(1)), int(r.group(2))]
    if re.search(r"ehliyet|sürücü belgesi", t):
        r = re.search(r"([a-gm]\d?)\s*sınıfı?\s*(?:sürücü|ehliyet)", t)
        s["ehliyet"] = (r.group(1).upper() if r else True)
    r = re.search(r"deneyim s[üu]resi\s*:?\s*([^\n]{1,30})", t)
    if r:
        s["deneyim"] = r.group(1).strip()
    if re.search(r"emekli", t):
        s["emekliOlmayan"] = True
    return s
