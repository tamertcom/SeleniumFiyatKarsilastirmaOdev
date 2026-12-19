import time
import random
import re
import urllib.parse
import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

# 5 Farklı Kategori için Geniş Arama Terimleri
KATEGORILER = [
    {"kategori": "Temel Gıda", "arama_terimi": "Ayçiçek Yağı"},
    {"kategori": "Süt ve Kahvaltılık", "arama_terimi": "Süt 1 L"},
    {"kategori": "İçecek", "arama_terimi": "Çay 1000 g"},
    {"kategori": "Kişisel Bakım", "arama_terimi": "Şampuan"},
    {"kategori": "Ev Temizlik", "arama_terimi": "Bulaşık Deterjanı"}
]

# Deterministik Marka Sözlüğü (Fuzzy matching olmadan kesin marka tespiti için)
MARKA_SOZLUGU = [
    "YUDUM", "KOMİLİ", "ORKİDE", "KIRLANGIÇ", "BİRYAĞ", "ABALI", "OLİVİNA", "VERA",
    "SÜTAŞ", "PINAR", "İÇİM", "SEK", "TORKU", "DOST", "BİRŞAH", "MİS", "YÖRÜKOĞLU",
    "ÇAYKUR", "LİPTON", "DOĞUŞ", "OFÇAY", "KARADENİZ", "BETA",
    "HEAD & SHOULDERS", "ELİDOR", "PANTENE", "CLEAR", "DOVE", "GLISS", "BLENDAAX", "BİOBLAS", "DALİN",
    "FAİRY", "PRİL", "FİNİSH", "BİNGO", "CİF", "DOMESTOS", "PERWOL", "OMİ", "OMO", "ARİEL", "PERSİL"
]

# Ürünün varyantını kesinleştiren alt-tip etiketleri
ALT_TIPLER = [
    "TAM YAĞLI", "YARIM YAĞLI", "LAKTOZSUZ", "LİGHT", "ORGANİK", "KÖY",
    "RİZE TURİST", "TİRYAKİ", "FİLİZ", "KAMELYA", "ALTINBAŞ", "EARL GREY", "BERGAMOT",
    "PLATİNUM", "LOSYON", "LİMON", "ELMA", "KLASİK", "MENTOL", "KEPEĞE KARŞI", "ONARICI", "İPEKSİ"
]


def turkce_buyut(metin):
    """Türkçe karakter kurallarına uygun büyük harf dönüşümü."""
    return metin.replace("i", "İ").replace("ı", "I").upper()


def tarayici_baslat():
    options = Options()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    )
    options.add_argument("--start-maximized")
    prefs = {"profile.default_content_setting_values.geolocation": 2}
    options.add_experimental_option("prefs", prefs)

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options
    )
    driver.execute_script(
        "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
    )
    return driver


def sayfayi_kaydir(driver):
    """Lazy-load (aşağı kaydırdıkça yüklenen) ürünleri DOM'a dahil eder."""
    for y in range(400, 2400, 500):
        driver.execute_script(f"window.scrollTo(0, {y});")
        time.sleep(0.4)


def fiyat_ayikla(metin):
    """Metin bloğundaki geçerli Türk Lirası fiyatını float olarak döndürür."""
    eslesmeler = re.findall(r'(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2})', metin)
    if not eslesmeler:
        return None
    # Birden fazla fiyat varsa (üstü çizili eski fiyat + güncel fiyat) genellikle sonuncusu veya en küçüğü günceldir
    fiyatlar = []
    for e in eslesmeler:
        try:
            val = float(e.replace('.', '').replace(',', '.'))
            if 5.0 <= val <= 10000.0:  # Mantıklı market ürün fiyat aralığı
                fiyatlar.append(val)
        except ValueError:
            continue
    return min(fiyatlar) if fiyatlar else None


def miktar_normalize_et(baslik_buyuk):
    """'1000 G' -> '1KG', '1000 ML' -> '1L', '5 LT' -> '5L' şeklinde standartlaştırır."""
    # Çoklu paketleri (6x200 ml vb.) yakala
    coklu = re.search(r'(\d+)\s*[X\*]\s*(\d+(?:[.,]\d+)?)\s*(ML|L|LT|LİTRE|G|GR|GRAM|KG)', baslik_buyuk)
    if coklu:
        adet = int(coklu.group(1))
        miktar = float(coklu.group(2).replace(',', '.'))
        birim = coklu.group(3)
        toplam = adet * miktar
        if birim in ["ML", "G", "GR", "GRAM"]:
            birim = "L" if birim == "ML" else "KG"
            toplam = toplam / 1000.0
        elif birim in ["LT", "LİTRE"]:
            birim = "L"
        return f"{toplam:g}{birim}"

    # Tekli gramaj/hacim yakala
    tekli = re.search(r'(\d+(?:[.,]\d+)?)\s*(ML|L|LT|LİTRE|G|GR|GRAM|KG)\b', baslik_buyuk)
    if not tekli:
        return None

    miktar = float(tekli.group(1).replace(',', '.'))
    birim = tekli.group(2)

    if birim in ["LT", "LİTRE"]:
        birim = "L"
    elif birim in ["GR", "GRAM"]:
        birim = "G"

    if birim == "G" and miktar >= 1000:
        miktar = miktar / 1000.0
        birim = "KG"
    elif birim == "ML" and miktar >= 1000:
        miktar = miktar / 1000.0
        birim = "L"

    return f"{miktar:g}{birim}"


def deterministik_kimlik_olustur(ham_baslik):
    """
    Fuzzy matching kullanmadan ürün başlığından kesin bir kimlik anahtarı üretir:
    Örn: 'SÜTAŞ | TAM YAĞLI | 1L'
    """
    baslik_buyuk = turkce_buyut(ham_baslik)

    # 1. Marka Tespiti
    bulunan_marka = None
    for marka in MARKA_SOZLUGU:
        if re.search(rf'\b{re.escape(marka)}\b', baslik_buyuk):
            bulunan_marka = marka
            break
    if not bulunan_marka:
        return None

    # 2. Miktar / Hacim Tespiti
    miktar_str = miktar_normalize_et(baslik_buyuk)
    if not miktar_str:
        return None

    # 3. Alt-Tip / Varyant Tespiti
    bulunan_tipler = []
    for tip in ALT_TIPLER:
        if tip in baslik_buyuk:
            bulunan_tipler.append(tip)

    tip_str = " ".join(sorted(bulunan_tipler)) if bulunan_tipler else "STANDART"
    return f"{bulunan_marka} | {tip_str} | {miktar_str}"


def dom_kartlarini_tara(driver):
    """
    Sitenin CSS class isimlerine bağımlı kalmadan, içinde fiyat (₺/TL) barındıran
    en küçük anlamlı ürün kartı bloklarını JavaScript ile doğrudan DOM'dan çıkarır.
    """
    js_script = """
    const results = [];
    const seen = new Set();
    const allElements = document.querySelectorAll('div, li, article');
    
    for (const el of allElements) {
        const text = el.innerText ? el.innerText.trim() : '';
        if (!text || text.length < 15 || text.length > 350) continue;
        if (!text.includes('₺') && !text.includes('TL')) continue;
        
        // Çok fazla alt öğe barındıran ana kapsayıcıları ele, sadece tek ürün kartını al
        const currencyMatches = (text.match(/(₺|TL)/g) || []).length;
        if (currencyMatches > 3) continue;
        
        if (!seen.has(text)) {
            seen.add(text);
            results.push(text);
        }
    }
    return results;
    """
    return driver.execute_script(js_script)


def market_tara(driver, market_adi, url, kategori_adi):
    """Verilen URL'ye gider, sayfayı kaydırır ve deterministik kimliği çıkan ürünleri döndürür."""
    bulunan_urunler = []
    try:
        driver.get(url)
        time.sleep(random.uniform(3.5, 5.0))
        sayfayi_kaydir(driver)

        kart_metinleri = dom_kartlarini_tara(driver)
        eklenen_kimlikler = set()

        for blok in kart_metinleri:
            satirlar = [s.strip() for s in blok.split("\n") if len(s.strip()) > 3]
            if len(satirlar) < 2:
                continue

            fiyat = fiyat_ayikla(blok)
            if not fiyat:
                continue

            # Başlık olabilecek satırları birleştir (fiyat ve sepete ekle buton metinlerini dışla)
            aday_satirlar = [
                s for s in satirlar
                if "₺" not in s and "TL" not in s and "SEPET" not in turkce_buyut(s)
            ]
            if not aday_satirlar:
                continue

            tam_baslik = " ".join(aday_satirlar[:2])
            urun_kimligi = deterministik_kimlik_olustur(tam_baslik)

            if urun_kimligi and urun_kimligi not in eklenen_kimlikler:
                eklenen_kimlikler.add(urun_kimligi)
                bulunan_urunler.append({
                    "Kategori": kategori_adi,
                    "Ürün Kimliği (Standart)": urun_kimligi,
                    "Market": market_adi,
                    "Orijinal Başlık": tam_baslik,
                    "Fiyat": fiyat
                })

        print(f"  [{market_adi}] {len(bulunan_urunler)} standart ürün ayrıştırıldı.")
    except Exception as e:
        print(f"  [{market_adi}] Hata oluştu: {type(e).__name__}")

    return bulunan_urunler


if __name__ == "__main__":
    driver = tarayici_baslat()
    tum_veriler = []

    try:
        for kat in KATEGORILER:
            kat_adi = kat["kategori"]
            terim = kat["arama_terimi"]
            q = urllib.parse.quote(terim)

            print(f"\n>>> KATEGORİ TARANIYOR: {kat_adi} ('{terim}')")

            market_urlleri = [
                ("Migros", f"https://www.migros.com.tr/arama?q={q}"),
                ("A101", f"https://www.a101.com.tr/kapida/arama?q={q}"),
                ("ŞOK", f"https://www.sokmarket.com.tr/arama?q={q}"),
                ("CarrefourSA", f"https://www.carrefoursa.com/search/?text={q}")
            ]

            for market_adi, url in market_urlleri:
                sonuclar = market_tara(driver, market_adi, url, kat_adi)
                tum_veriler.extend(sonuclar)
                time.sleep(random.uniform(1.5, 2.5))

    finally:
        driver.quit()

    if tum_veriler:
        df = pd.DataFrame(tum_veriler)

        # Kesişim Kümesi: En az 2 farklı markette satıldığı kanıtlanan aynı ürünleri filtrele
        market_sayilari = df.groupby("Ürün Kimliği (Standart)")["Market"].nunique()
        ortak_kimlikler = market_sayilari[market_sayilari >= 2].index

        kesisim_df = df[df["Ürün Kimliği (Standart)"].isin(ortak_kimlikler)].copy()

        dosya_adi = "4_market_kesisim_karsilastirma.xlsx"
        with pd.ExcelWriter(dosya_adi, engine="openpyxl") as writer:
            if not kesisim_df.empty:
                pivot_df = kesisim_df.pivot_table(
                    index=["Kategori", "Ürün Kimliği (Standart)"],
                    columns="Market",
                    values="Fiyat",
                    aggfunc="min"
                )
                market_sutunlari = pivot_df.columns.tolist()
                pivot_df["En Ucuz Fiyat"] = pivot_df[market_sutunlari].min(axis=1)
                pivot_df["En Ucuz Market"] = pivot_df[market_sutunlari].idxmin(axis=1)
                pivot_df["Fark (TL)"] = pivot_df[market_sutunlari].max(axis=1) - pivot_df["En Ucuz Fiyat"]

                pivot_df.to_excel(writer, sheet_name="Ortak Ürünler Matrisi")
                print("\n--- ORTAK SATILAN AYNI ÜRÜNLER KARŞILAŞTIRMASI ---")
                print(pivot_df.to_string())
            else:
                print("\n[Bilgi] Ortak kesişim kümesinde ürün bulunamadı, tüm çekilen veriler 'Ham Veriler' sekmesine yazıldı.")

            df.to_excel(writer, sheet_name="Tüm Çekilen Veriler", index=False)

        print(f"\nİşlem tamamlandı. Dosya kaydedildi: '{dosya_adi}'")
    else:
        print("Hiçbir marketten veri çekilemedi.")
