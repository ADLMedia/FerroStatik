# FerroStatik Kullanım Kılavuzu

FerroStatik ön hesap içindir. Resmi hesap ve onay statik sorumlusuna aittir.

## 1. Modeli açma
- **Tekla'dan çek:** Tekla modeli açık olmalıdır. Birden fazla model açıksa listeden seçilir. Modele hiçbir şey yazılmaz.
- **Aç:** Daha önce çekilen projeler, örnek hangar ve `.fstatik` dosyaları.
- Projeler `%USERPROFILE%\FerroStatikProjeler` klasöründe durur. Model yeniden çekildiğinde girilen yük ve seçimler korunur.

## 2. Bağlantıları gözden geçirme
**Bakılacaklar** listesinde serbest uçlar, büyük eksen kaçıklıkları ve hesaba katılmayan parçalar yer alır. Bir çubuk seçildiğinde sağdaki **Seçilen parça** bölümünden uçları rijit veya mafsal, mesneti ankastre veya mafsallı yapılabilir.

## 3. Yükler
Bilinmeyen kutu boş bırakılır; program değer uydurmaz ve eksikleri listeler. Yük yoksa `0` yazılır. `SS`, `S1` ve zemin sınıfı AFAD haritasından ve zemin raporundan; `R` ve `D` katsayıları statik sorumlusundan alınmalıdır.

## 4. Sonuçlar
| Sekme | İçerik |
| :--- | :--- |
| Özet | Kontrol sonucu, varsayımlar ve hesaba katılmayanlar |
| Kesit kontrolü | Her profil için en zorlanan çubuk |
| Çubuk kuvvetleri | En büyük eksenel kuvvet, kesme ve momentler |
| Mesnet tepkileri | Temele aktarılan kuvvetler |
| Deprem modları | Periyotlar ve kütle katılımları |

**Şekil değiştirme:** Listeden bir yük durumu seçilir. **Büyütme** kutusu şeklin kaç kat büyütüldüğünü gösterir; değer elle yazılabilir. **Otomatik** uygun değeri seçer, **Gerçek (1 kat)** hareketi büyütmeden çizer. Fare bir çubuğun üstüne getirilince o noktanın hareketi mm olarak yazılır. Büyütme yalnız çizimi etkiler, mm değerleri her zaman gerçektir.

**Doluluk** 1,00'i aşarsa çubuk, girilen yükler ve yapılan kabullerle yetersizdir.

| Renk | Doluluk |
| :--- | :--- |
| Yeşil | 0,80 altı |
| Sarı | 0,80 – 0,95 |
| Turuncu | 0,95 – 1,00 |
| Kırmızı | 1,00 üstü |
| Gri | Kontrol edilmedi |

## 5. Burkulma boyları
Program tutulma noktalarını modeldeki bağlantılardan bulur. Yanlış bulunan boy, parça seçilip `Ly`, `Lz` veya `Lb` kutusuna yazılarak düzeltilir. Kutu boşaltılırsa otomatik değere dönülür.

## 6. Hesaba katılmayanlar
- Birleşimler, taban plakaları, ankrajlar ve temeller
- TBDY Bölüm 9 koşulları ve göreli kat ötelemesi
- Soğuk şekillendirilmiş C/Z profillerin kesit kontrolü
- Kirişlerin betonla birlikte (kompozit) çalışması ve çatı kaplamasının diyafram etkisi
- Guselerin SAP2000 dosyasına aktarımı (programın kendi hesabında guse vardır)
- Cıvata deliği kaybı ve çubuk burulması
- Moment dağılımının olumlu etkisi (`Cb = 1` alınır)
- Yalnız çekmeye çalışan çaprazlar basınçta da çalışır kabul edilir; ilgili çubukta uyarı yazılır

## 7. Paylaşma ve SAP2000
- **Dosyaya kaydet** tek bir `.fstatik` dosyası üretir. Dosyada bilgisayar yolları yer almaz, ancak modelin kendisi yer alır.
- **SAP2000'e aktar** `.s2k` dosyası yazar. Deprem yükü bu dosyada yoktur.
