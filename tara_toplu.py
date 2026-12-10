"""Zamanlanmış tarama: kaynakları gezer, ilanları kullanıcıdan bağımsız alanlarla data/ilanlar_mobil.json'a yazar.
Uygunluk kararı burada verilmez; mobil uygulama kendi profiline göre telefonda hesaplar."""
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import app
from analiz import Nazik, Yasak, metin_indir
from iskur_form import form_coz
import kil_detay

KLASOR = Path(__file__).parent
CIKTI = KLASOR / "data" / "ilanlar_mobil.json"
TR = timezone(timedelta(hours=3))


def seviyeler(ogrenim):
    o = app.tr_kucuk(ogrenim)
    s = []
    if re.search(r"lise|ortaöğretim|ortaogretim|ilköğretim|ilkogretim|ortaokul|ilkokul", o):
        s.append("ortaogretim")
    if re.search(r"ön\s?lisans|onlisans", o):
        s.append("onlisans")
    kalan = re.sub(r"ön\s?lisans|onlisans|yüksek\s?lisans|lisansüstü|lisans\s?üstü", " ", o)
    if "lisans" in kalan:
        s.append("lisans")
    return s


def sinifla(il):
    baslik = app.tr_kucuk(il["baslik"])
    unvan = baslik + " " + app.tr_kucuk(il.get("bolum", ""))
    kadro = baslik + " " + app.tr_kucuk(il.get("kadro_turu", ""))
    masa = any(x in unvan for x in app.MASABASI)
    fiziksel = any(x in baslik for x in app.FIZIKSEL) and not any(x in baslik for x in ("büro", "bilgisayar", "veri", "destek personeli"))
    if fiziksel:
        masa_v = False
    elif masa:
        masa_v = True
    elif "hizmetli" in baslik:
        masa_v = "kismen"
    else:
        masa_v = None
    if re.search(r"\bişçi", kadro):
        tur = "isci"
    elif "sözleşmeli" in kadro or "sozlesmeli" in kadro:
        tur = "sozlesmeli"
    elif re.search(r"memur|destek personeli|zabıt|katip|kâtip", kadro):
        tur = "memur"
    else:
        tur = None
    kp = app.tr_kucuk(il.get("kpss", ""))
    kpss_turleri = sorted({("P" + m) for m in re.findall(r"p\s?(\d{1,3})", kp)})
    sartsiz = "şartsız" in kp or (tur == "isci" and not kp)
    try:
        kadro_say = int(re.search(r"\d+", il.get("kontenjan", "") or "").group(0))
    except Exception:
        kadro_say = None
    return {
        "id": il["id"], "baslik": il["baslik"], "kurum": il["kurum"], "il": il["il"] or "Belirtilmemiş",
        "kadro": kadro_say, "ogrenimMetin": il.get("ogrenim", ""), "ogrenim": seviyeler(il.get("ogrenim", "")),
        "kpssMetin": il.get("kpss", ""), "kpss": kpss_turleri, "kpssSartsiz": bool(sartsiz),
        "kadroTuru": il.get("kadro_turu", ""), "tur": tur, "masa": masa_v, "destek": "destek personeli" in baslik,
        "son": il.get("son_tarih", ""), "yayin": il.get("yayin_tarihi", ""), "link": il.get("link", ""), "kaynak": il.get("kaynak", ""),
        "digerKaynaklar": il.get("diger_kaynaklar", []),
        "iptal": ("iptal" in baslik or "düzeltme ilanı" in baslik),
        "ozelKota": any(x in baslik for x in app.OZEL_KOTA),
        "askeri": any(x in baslik for x in app.ASKERI),
        "ehliyetGerekli": any(x in baslik for x in app.EHLIYET_UNVAN),
        "meslekUnvani": any(x in baslik for x in app.MESLEK_UNVAN),
        "lisansUnvani": any(x in baslik for x in app.LISANS_UNVAN),
    }


def main():
    bugun = datetime.now(TR).date().isoformat()
    nz = Nazik()
    toplam, durum = [], []
    for ad, fn in app.KAYNAKLAR:
        t0 = time.time()
        try:
            sonuc = fn(nz)
            durum.append({"kaynak": ad, "sayi": len(sonuc), "hata": ""})
            toplam.extend(sonuc)
            print(f"[tara] {ad}: {len(sonuc)} kayıt ({time.time()-t0:.0f} sn)", flush=True)
        except Yasak as e:
            durum.append({"kaynak": ad, "sayi": 0, "hata": "robots.txt izin vermiyor"})
            print(f"[tara] {ad}: robots.txt izin vermiyor: {e}", flush=True)
        except Exception as e:
            durum.append({"kaynak": ad, "sayi": 0, "hata": f"{type(e).__name__}: {e}"[:200]})
            print(f"[tara] {ad}: HATA {type(e).__name__}: {e}", flush=True)

    birlesik = app.birlestir(toplam)
    yeni = []
    for il in birlesik:
        if il["tur"] != "ilan":
            continue                      # haber/duyuru kayıtları listeye girmez
        if il.get("metin_yok"):
            continue                      # İŞKUR bağlantı kartları: uygulamada tek bağlantı olarak verilir
        if not il["son_tarih"] or il["son_tarih"] < bugun:
            continue                      # tarihi geçmiş ya da tarihsiz ilan gösterilmez
        yeni.append(sinifla(il))

    # bir kaynak hata verdiyse onun eski kayıtları kaybolmasın
    eski = {}
    if CIKTI.exists():
        try:
            eski = {i["id"]: i for i in json.loads(CIKTI.read_text("utf-8")).get("ilanlar", [])}
        except Exception:
            eski = {}
    hatali = {d["kaynak"] for d in durum if d["hata"]}
    ids = {i["id"] for i in yeni}
    tasinan = 0
    for i in eski.values():
        if i["id"] not in ids and i["son"] >= bugun and any(i["kaynak"].startswith(k.split(" ")[0]) for k in hatali):
            yeni.append(i)
            tasinan += 1

    if not yeni:
        sys.exit("Hiç ilan çıkmadı; mevcut veri dosyası korunuyor, işlem hata ile bitirildi.")
    try:
        kil_detay.zenginlestir(nz, yeni)
    except Exception as e:
        print('[kil] hata', type(e).__name__, str(e)[:80], flush=True)
    # İŞKUR PDF formlarından alan çıkar (taranmış PDF'lerde metin yok: alan eklenmez)
    okunan = 0
    for i in yeni:
        if i.get("kaynak") == "İŞKUR" and i.get("link", "").lower().endswith(".pdf"):
            try:
                m, _ = metin_indir(nz, i["link"])
                f = form_coz(m)
                if f:
                    i["form"] = f; i["formKaynak"] = "ocr" if "OCR" in (_ or "") else "pdf"
                    okunan += 1
            except Exception as e:
                print("[form]", type(e).__name__, str(e)[:80], flush=True)
    print(f"[form] {okunan} İŞKUR formu okundu", flush=True)
    yeni.sort(key=lambda i: (i["son"], i["baslik"]))
    CIKTI.parent.mkdir(exist_ok=True)
    CIKTI.write_text(json.dumps({
        "guncelleme": datetime.now(TR).isoformat(timespec="minutes"),
        "bugun": bugun,
        "kaynaklar": durum,
        "ilanlar": yeni,
    }, ensure_ascii=False, indent=1), "utf-8")
    print(f"[bitti] {len(yeni)} ilan yazıldı ({tasinan} eski kayıt korundu). Hatalı kaynaklar: {sorted(hatali) or 'yok'}", flush=True)


if __name__ == "__main__":
    main()
