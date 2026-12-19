import time
import random
import re
import urllib.parse
import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# 5 Farklı Kategoriden Birebir Karşılaştırılacak Ürünler ve Katı Filtre Kuralları
URUN_LISTESI = [
    {
        "kategori": "Temel Gıda",
        "arama_terimi": "Yudum Ayçiçek Yağı 5 L",
        "zorunlu_kelimeler": ["yudum", "ayçiçek", "5"],
        "yasakli_kelimeler": ["1 l", "1l", "2 l", "2l", "4 l", "4l", "teneke", "zeytinyağı", "mısır"]
    },
    {
        "kategori": "Süt ve Kahvaltılık",
        "arama_terimi": "Sütaş Tam Yağlı Süt 1 L",
        "zorunlu_kelimeler": ["sütaş", "tam", "yağlı", "süt", "1"],
        "yasakli_kelimeler": ["yarım", "light", "laktozsuz", "çilekli", "kakaolu", "6x", "4x", "200", "500"]
    },
    {
        "kategori": "İçecek",
        "arama_terimi": "Çaykur Rize Turist Çayı 1000 g",
        "zorunlu_kelimeler": ["çaykur", "rize", "turist", "1000"],
        "yasakli_kelimeler": ["500", "200", "filiz", "tiryaki", "kamelya", "demlik"]
    },
    {
        "kategori": "Kişisel Bakım",
        "arama_terimi": "Head & Shoulders Klasik Bakım Şampuan 400 ml",
        "zorunlu_kelimeler": ["head", "shoulders", "klasik", "400"],
        "yasakli_kelimeler": ["mentol", "limon", "2'li", "2li", "600", "800", "350"]
    },
    {
        "kategori": "Ev Temizlik",
        "arama_terimi": "Fairy Platinum Bulaşık Deterjanı 650 ml",
        "zorunlu_kelimeler": ["fairy", "platinum", "650"],
        "yasakli_kelimeler": ["1500", "1350", "kapsül", "tablet", "losyon", "750"]
    }
]


def turkce_kucult(metin):
    """Türkçe karakterlerde (İ/I) yaşanan lower() hatalarını önler."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def tarayici_baslat():
    options = Options()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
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


def fiyat_temizle(fiyat_metni):
    """Alt alta yazılmış veya noktalı/virgüllü fiyatları temiz float yapar."""
    try:
        tek_satir = fiyat_metni.replace("\n", "").replace(" ", "")
        temiz = re.sub(r'[^\d,]', '', tek_satir)
        temiz = temiz.replace(',', '.')
        return float(temiz)
    except Exception:
        return None


def birebir_eslesme_kontrolu(urun_basligi, zorunlu_kelimeler, yasakli_kelimeler):
    """Bitişik yazılan birimleri (1L, 650ml) de yakalayarak katı eşleşme kontrolü yapar."""
    baslik = turkce_kucult(urun_basligi)

    for kelime in zorunlu_kelimeler:
        k = turkce_kucult(kelime)
        if k.isdigit():
            desen = rf'(?<!\d){re.escape(k)}(?!\d)'
        else:
            desen = rf'\b{re.escape(k)}\b'

        if not re.search(desen, baslik):
            return False

    for yasakli in yasakli_kelimeler:
        y = turkce_kucult(yasakli)
        if y in baslik:
            return False

    return True


def migros_cek(driver, urun_bilgisi):
    veriler = []
    q = urllib.parse.quote(urun_bilgisi["arama_terimi"])
    try:
        driver.get(f"https://www.migros.com.tr/arama?q={q}")
        wait = WebDriverWait(driver, 10)
        kartlar = wait.until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "sm-list-page-item"))
        )
        time.sleep(1.5)

        for kart in kartlar[:8]:
            try:
                isim = kart.find_element(By.CSS_SELECTOR, ".product-name").text
                if birebir_eslesme_kontrolu(
                    isim, urun_bilgisi["zorunlu_kelimeler"], urun_bilgisi["yasakli_kelimeler"]
                ):
                    fiyat_str = kart.find_element(
                        By.CSS_SELECTOR, ".price-new, .single-price-amount"
                    ).text
                    fiyat = fiyat_temizle(fiyat_str)
                    if fiyat:
                        veriler.append({
                            "Kategori": urun_bilgisi["kategori"],
                            "Aranan Ürün": urun_bilgisi["arama_terimi"],
                            "Market": "Migros",
                            "Bulunan Başlık": isim,
                            "Fiyat": fiyat
                        })
                        break
            except Exception:
                continue
    except Exception:
        print(f"[Migros] '{urun_bilgisi['arama_terimi']}' bulunamadı veya zaman aşımı.")
    return veriler


def a101_cek(driver, urun_bilgisi):
    veriler = []
    q = urllib.parse.quote(urun_bilgisi["arama_terimi"])
    try:
        driver.get(f"https://www.a101.com.tr/list/?search_text={q}")
        wait = WebDriverWait(driver, 10)
        kartlar = wait.until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "article.product-card"))
        )

        for kart in kartlar[:8]:
            try:
                isim = kart.find_element(By.CSS_SELECTOR, "h3.name").text
                if birebir_eslesme_kontrolu(
                    isim, urun_bilgisi["zorunlu_kelimeler"], urun_bilgisi["yasakli_kelimeler"]
                ):
                    fiyat_str = kart.find_element(By.CSS_SELECTOR, "span.current").text
                    fiyat = fiyat_temizle(fiyat_str)
                    if fiyat:
                        veriler.append({
                            "Kategori": urun_bilgisi["kategori"],
                            "Aranan Ürün": urun_bilgisi["arama_terimi"],
                            "Market": "A101",
                            "Bulunan Başlık": isim,
                            "Fiyat": fiyat
                        })
                        break
            except Exception:
                continue
    except Exception:
        print(f"[A101] '{urun_bilgisi['arama_terimi']}' bulunamadı veya zaman aşımı.")
    return veriler


def sok_cek(driver, urun_bilgisi):
    veriler = []
    q = urllib.parse.quote(urun_bilgisi["arama_terimi"])
    try:
        driver.get(f"https://www.sokmarket.com.tr/arama?q={q}")
        wait = WebDriverWait(driver, 10)
        kartlar = wait.until(
            EC.presence_of_all_elements_located(
                (By.XPATH, "//div[contains(@class, 'CProductCard')]")
            )
        )

        for kart in kartlar[:8]:
            try:
                isim = kart.find_element(By.XPATH, ".//h2").text
                if birebir_eslesme_kontrolu(
                    isim, urun_bilgisi["zorunlu_kelimeler"], urun_bilgisi["yasakli_kelimeler"]
                ):
                    fiyat_str = kart.find_element(
                        By.XPATH, ".//span[contains(text(), '₺')]"
                    ).text
                    fiyat = fiyat_temizle(fiyat_str)
                    if fiyat:
                        veriler.append({
                            "Kategori": urun_bilgisi["kategori"],
                            "Aranan Ürün": urun_bilgisi["arama_terimi"],
                            "Market": "ŞOK",
                            "Bulunan Başlık": isim,
                            "Fiyat": fiyat
                        })
                        break
            except Exception:
                continue
    except Exception:
        print(f"[ŞOK] '{urun_bilgisi['arama_terimi']}' bulunamadı veya zaman aşımı.")
    return veriler


def carrefoursa_cek(driver, urun_bilgisi):
    veriler = []
    q = urllib.parse.quote(urun_bilgisi["arama_terimi"])
    try:
        driver.get(f"https://www.carrefoursa.com/search/?text={q}")
        wait = WebDriverWait(driver, 10)
        kartlar = wait.until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "li.product-listing-item"))
        )

        for kart in kartlar[:8]:
            try:
                isim = kart.find_element(By.CSS_SELECTOR, "span.item-name").text
                if birebir_eslesme_kontrolu(
                    isim, urun_bilgisi["zorunlu_kelimeler"], urun_bilgisi["yasakli_kelimeler"]
                ):
                    fiyat_str = kart.find_element(By.CSS_SELECTOR, "span.item-price").text
                    fiyat = fiyat_temizle(fiyat_str)
                    if fiyat:
                        veriler.append({
                            "Kategori": urun_bilgisi["kategori"],
                            "Aranan Ürün": urun_bilgisi["arama_terimi"],
                            "Market": "CarrefourSA",
                            "Bulunan Başlık": isim,
                            "Fiyat": fiyat
                        })
                        break
            except Exception:
                continue
    except Exception:
        print(f"[CarrefourSA] '{urun_bilgisi['arama_terimi']}' bulunamadı veya zaman aşımı.")
    return veriler


if __name__ == "__main__":
    driver = tarayici_baslat()
    tum_sonuclar = []

    try:
        for urun in URUN_LISTESI:
            print(f"\n>>> Taranıyor: [{urun['kategori']}] {urun['arama_terimi']}")

            tum_sonuclar.extend(migros_cek(driver, urun))
            time.sleep(random.uniform(1.5, 2.5))

            tum_sonuclar.extend(a101_cek(driver, urun))
            time.sleep(random.uniform(1.5, 2.5))

            tum_sonuclar.extend(sok_cek(driver, urun))
            time.sleep(random.uniform(1.5, 2.5))

            tum_sonuclar.extend(carrefoursa_cek(driver, urun))
            time.sleep(random.uniform(2, 3))

    finally:
        driver.quit()

    if tum_sonuclar:
        df = pd.DataFrame(tum_sonuclar)

        pivot_df = df.pivot_table(
            index=["Kategori", "Aranan Ürün"],
            columns="Market",
            values="Fiyat",
            aggfunc="min"
        )
        market_sutunlari = pivot_df.columns.tolist()

        pivot_df["En Ucuz Fiyat"] = pivot_df[market_sutunlari].min(axis=1)
        pivot_df["En Ucuz Market"] = pivot_df[market_sutunlari].idxmin(axis=1)

        dosya_adi = "4_market_5_kategori_karsilastirma.xlsx"
        with pd.ExcelWriter(dosya_adi, engine="openpyxl") as writer:
            pivot_df.to_excel(writer, sheet_name="Fiyat Matrisi")
            df.to_excel(writer, sheet_name="Ham Veriler", index=False)

        print("\n--- KARŞILAŞTIRMA MATRİSİ ---")
        print(pivot_df.to_string())
        print(f"\nSonuçlar '{dosya_adi}' dosyasına kaydedildi.")
    else:
        print("Hiçbir eşleşen ürün bulunamadı.")
