import json
import os
import re
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

# Takip edilecek ürün linkleri (Gerçek ürün sayfası URL'lerini buraya yapıştırın)
URUNLER = [
    {
        "marka": "Porima",
        "seri": "PLA+",
        "yogunluk": 1.24,
        "varsayilan_fiyat": 480,
        "url": "https://www.porima3d.com/porima-pla-plus-filament-1-75mm"
    },
    {
        "marka": "Porima",
        "seri": "PETG",
        "yogunluk": 1.27,
        "varsayilan_fiyat": 490,
        "url": "https://www.porima3d.com/porima-petg-filament-1-75mm"
    },
    {
        "marka": "eSUN",
        "seri": "ePLA-SS / PLA+",
        "yogunluk": 1.23,
        "varsayilan_fiyat": 650,
        "url": "https://ORNEK-SATICI-LINKI.com/esun-pla-plus"
    },
    {
        "marka": "eSUN",
        "seri": "PETG",
        "yogunluk": 1.27,
        "varsayilan_fiyat": 680,
        "url": "https://ORNEK-SATICI-LINKI.com/esun-petg"
    }
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"
}


def fiyat_temizle(deger):
    """'1.249,90 TL' veya '499.50' gibi metinleri float sayıya çevirir."""
    if deger is None:
        return None
    metin = str(deger).strip()
    metin = re.sub(r"[^\d.,]", "", metin)
    if not metin:
        return None
    if "." in metin and "," in metin:
        if metin.rfind(",") > metin.rfind("."):
            metin = metin.replace(".", "").replace(",", ".")
        else:
            metin = metin.replace(",", "")
    elif "," in metin:
        metin = metin.replace(",", ".")
    try:
        sayi = float(metin)
        return round(sayi, 2) if 100 < sayi < 10000 else None
    except ValueError:
        return None


def ld_json_fiyat_bul(veri):
    """Schema.org JSON-LD içinden özyinelemeli olarak price değerini bulur."""
    if isinstance(veri, dict):
        if "offers" in veri:
            offers = veri["offers"]
            if isinstance(offers, dict) and offers.get("price"):
                return fiyat_temizle(offers.get("price"))
            if isinstance(offers, list) and len(offers) > 0:
                return fiyat_temizle(offers[0].get("price"))
        if "price" in veri and veri.get("@type") in ("Offer", "AggregateOffer"):
            return fiyat_temizle(veri.get("price") or veri.get("lowPrice"))
        for v in veri.values():
            sonuc = ld_json_fiyat_bul(v)
            if sonuc:
                return sonuc
    elif isinstance(veri, list):
        for item in veri:
            sonuc = ld_json_fiyat_bul(item)
            if sonuc:
                return sonuc
    return None


def siteden_fiyat_cek(url):
    """Verilen URL'den fiyatı 3 farklı katmanda arar."""
    if not url or "ORNEK-SATICI-LINKI" in url:
        return None
    try:
        yanit = requests.get(url, headers=HEADERS, timeout=15)
        yanit.raise_for_status()
        soup = BeautifulSoup(yanit.text, "html.parser")

        for script in soup.find_all("script", type="application/ld+json"):
            try:
                veri = json.loads(script.string or "")
                fiyat = ld_json_fiyat_bul(veri)
                if fiyat:
                    return fiyat
            except Exception:
                continue

        for prop in ("product:price:amount", "og:price:amount"):
            meta = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
            if meta and meta.get("content"):
                fiyat = fiyat_temizle(meta["content"])
                if fiyat:
                    return fiyat

        for secici in [".product-price", ".price", ".current-price", "[itemprop='price']"]:
            el = soup.select_one(secici)
            if el:
                deger = el.get("content") or el.get_text(strip=True)
                fiyat = fiyat_temizle(deger)
                if fiyat:
                    return fiyat
    except Exception as e:
        print(f"Hata ({url}): {e}")
    return None


def main():
    eski_fiyatlar = {}
    if os.path.exists("fiyatlar.json"):
        try:
            with open("fiyatlar.json", "r", encoding="utf-8") as f:
                eski_veri = json.load(f)
                for item in eski_veri.get("filamentler", []):
                    anahtar = f"{item['marka']}|{item['seri']}"
                    eski_fiyatlar[anahtar] = item["fiyat_kg"]
        except Exception:
            pass

    sonuc_listesi = []
    for urun in URUNLER:
        anahtar = f"{urun['marka']}|{urun['seri']}"
        yeni_fiyat = siteden_fiyat_cek(urun["url"])

        if yeni_fiyat:
            fiyat = yeni_fiyat
            durum = "guncel"
        elif anahtar in eski_fiyatlar:
            fiyat = eski_fiyatlar[anahtar]
            durum = "eski_korundu"
        else:
            fiyat = urun["varsayilan_fiyat"]
            durum = "varsayilan"

        sonuc_listesi.append({
            "marka": urun["marka"],
            "seri": urun["seri"],
            "yogunluk": urun["yogunluk"],
            "fiyat_kg": fiyat,
            "durum": durum
        })

    cikti = {
        "guncellenme_tarihi": datetime.now(timezone.utc).isoformat(),
        "para_birimi": "TRY",
        "filamentler": sonuc_listesi
    }

    with open("fiyatlar.json", "w", encoding="utf-8") as f:
        json.dump(cikti, f, ensure_ascii=False, indent=2)

    print("fiyatlar.json başarıyla güncellendi.")


if __name__ == "__main__":
    main()
