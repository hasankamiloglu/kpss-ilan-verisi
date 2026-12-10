"""kamuilantakvimi.com ilan sayfasından başvuru tarihi, KPSS şartı ve resmî belge bağlantısı çıkarır.
Sayfada yazmayan alan eklenmez (uydurma yok)."""
import re, html, json, time
from pathlib import Path

AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
ONBELLEK = Path("data/kil_detay.json")
TTL = 2 * 86400


def _kucuk(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def _iso(g, ay, y):
    a = AYLAR.index(_kucuk(ay)) + 1
    return "%s-%02d-%02d" % (y, a, int(g))


def metne(h):
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S)
    t = re.sub(r"<[^>]+>", "\n", t)
    t = html.unescape(t)
    return re.sub(r"\n\s*\n+", "\n", t)


def detay_coz(h, taban="https://www.kamuilantakvimi.com"):
    t = metne(h)
    s = {}
    m = re.search(r"Ba[şs]lang[ıi]ç\s*\n\s*(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(20\d{2})", t)
    if m and _kucuk(m.group(2)) in AYLAR:
        s["bas"] = _iso(m.group(1), m.group(2), m.group(3))
    m = re.search(r"Son Ba[şs]vuru\s*\n\s*(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(20\d{2})", t)
    if m and _kucuk(m.group(2)) in AYLAR:
        s["son"] = _iso(m.group(1), m.group(2), m.group(3))
    m = re.search(r"KPSS ŞARTI\s*\n\s*([^\n]{1,40})", t)
    if m:
        v = m.group(1).strip()
        s["kpssMetin"] = v
        s["kpss"] = sorted(set(re.findall(r"P\s?\d{1,3}", v.upper().replace(" ", ""))))
    m = re.search(r"(P\s?\d{1,3})\s+puan türünde en az\s+(\d{2,3}(?:[.,]\d+)?)\s+puan", t)
    if m:
        s["minPuan"] = float(m.group(2).replace(",", "."))
        s.setdefault("kpss", [m.group(1).replace(" ", "")])
    m = re.search(r'href="([^"#]+\.pdf[^"#]*)"', h, re.I)
    if m:
        u = html.unescape(m.group(1))
        s["belge"] = u if u.startswith("http") else taban + (u if u.startswith("/") else "/" + u)
    return s


def onbellek_oku():
    try:
        return json.loads(ONBELLEK.read_text("utf-8"))
    except Exception:
        return {}


def zenginlestir(nz, ilanlar, azami=80):
    """kamuilantakvimi ilanlarına detay alanlarını ekler; sayfa başı en fazla 'azami' istek."""
    oc = onbellek_oku(); simdi = time.time(); istek = 0; ok = 0
    for i in ilanlar:
        l = i.get("link") or ""
        if "kamuilantakvimi.com/ilanlar/" not in l:
            continue
        c = oc.get(l)
        if not c or simdi - c.get("ts", 0) > TTL:
            if istek >= azami:
                c = c or None
            else:
                istek += 1
                try:
                    r = nz.get(l, timeout=30)
                    c = {"ts": simdi, "d": detay_coz(r.text) if r.status_code == 200 else {}}
                    oc[l] = c
                except Exception as e:
                    print("[kil]", type(e).__name__, str(e)[:80], flush=True)
                    c = None
        if c and c.get("d"):
            d = c["d"]; ok += 1
            for k in ("bas", "belge", "minPuan"):
                if d.get(k) is not None:
                    i[{"bas": "bas", "belge": "belge", "minPuan": "minPuan"}[k]] = d[k]
            if d.get("kpss") and not i.get("kpss"):
                i["kpss"] = d["kpss"]
            if d.get("kpssMetin") and not i.get("kpssMetin"):
                i["kpssMetin"] = d["kpssMetin"]
    ONBELLEK.parent.mkdir(exist_ok=True)
    ONBELLEK.write_text(json.dumps(oc, ensure_ascii=False), "utf-8")
    print(f"[kil] {ok} kamuilantakvimi ilanı detaylandı ({istek} istek)", flush=True)
