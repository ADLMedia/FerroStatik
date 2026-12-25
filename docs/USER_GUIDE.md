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

**Koordinattan bul (AFAD):** Arsanın koordinatı (enlem, boylam) yazılır; program `SS` ve `S1` değerlerini AFAD sitesinden DD-2 ve DD-3 için alır, onayınızla kutulara yazar. İnternet gerekir ve yalnız koordinat gönderilir. Zemin sınıfı ayrıca seçilir.

**AFAD raporundan doldur:** AFAD sitesinden indirilen PDF rapordaki `SS` ve `S1` değerlerini okur, onayınızla kutulara yazar. DD-2 ve DD-3 raporları birlikte seçilebilir. Bu yolda internet kullanılmaz; program emin olamadığı raporu reddeder.

**En çok ne taşır?** Hareketli yükü artırarak döşemenin kesitlerini sınıra getiren değeri bulur. Sehim, cıvata, temel ve D ile büyütülmüş deprem bu sınıra dahil değildir. Bulunan değer yük olarak girilirse raporda belirtilir; böyle bir sonuç projenin doğrulandığı anlamına gelmez.

İsteğe bağlı girişler:
- **Kaplama makası yandan tutuyor:** Panel veya sac aşıklara sık vidalıysa işaretlenir. Aşıkların makası yandan itmesini kaplama karşılar. Kaplamanın taşıması gereken kuvvet **Özet** sekmesinde yazar ve üretici değeriyle ayrıca doğrulanmalıdır.
- **Stud'lu (kompozit) hesap:** Kat döşemesi için kalınlık, hadve, beton sınıfı ve stud ölçüleri girilir. Yalnız iki ucu mafsallı I kirişlere uygulanır. Ölçüler yönetmelik koşullarını sağlamazsa stud'lar hesaba katılmaz ve nedeni kirişin bilgisinde yazar.
- **Cıvata sınıfı:** Cıvatanın başında yazar (örnek: 8.8). Seçilmezse cıvata kontrolü yapılmaz. Cıvatanın dişsiz gövdesi kesme düzlemini geçiyorsa **Dişler kesme düzleminin dışında** işaretlenir; emin değilseniz boş bırakın.
- **SS ve S1 (DD-3):** Yalnız kat ötelemesinde kullanılır. Boş bırakılırsa sonuç güvenli tarafta kalır.

## 4. Sonuçlar
| Sekme | İçerik |
| :--- | :--- |
| Özet | Kontrol sonucu, varsayımlar ve hesaba katılmayanlar |
| Kesit kontrolü | Her profil için en zorlanan çubuk |
| Sehim | Kiriş, makas ve aşıkların düşey sehimi ile yönetmelik sınırı |
| Cıvata | Mafsallı uçlarda cıvata kesmesi, delik ezilmesi, cıvata çekmesi ve delikli kesitte kopma |
| Kat ötelemesi | Depremde kolon ötelemesi ve TBDY 4.9.1 sınırı; rüzgârda bilgi amaçlı öteleme |
| Çubuk kuvvetleri | En büyük eksenel kuvvet, kesme ve momentler |
| Mesnet tepkileri | Temele aktarılan kuvvetler |
| Deprem modları | Periyotlar ve kütle katılımları |

**Şekil değiştirme:** Listeden bir yük durumu seçilir. **Büyütme** kutusu şeklin kaç kat büyütüldüğünü gösterir; değer elle yazılabilir. **Otomatik** uygun değeri seçer, **Gerçek (1 kat)** hareketi büyütmeden çizer. Fare bir çubuğun üstüne getirilince o noktanın hareketi mm olarak yazılır. Büyütme yalnız çizimi etkiler, mm değerleri her zaman gerçektir.

**D ile büyütülmüş deprem:** TBDY 9.7.2, çaprazlı çerçevelerin kolon ve kirişlerinde deprem kuvvetinin `D` ile büyütülmesini ister. Program bu oranı ayrıca hesaplar; sınırı aşan varsa **Özet** sekmesinde yazar. Kolonların eksenel kuvvetinde `D` katı deprem doğrudan doluluğa girer.

**PDF rapor** yükleri, 3B görüntüyü, sonuç tablolarını ve kabulleri tek belgede toplar. **Excel'e aktar** aynı tabloları `.csv` olarak kaydeder.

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
- Kaynaklar, levhalar, moment aktaran alın levhaları ve cıvatada kaldırma (prying) etkisi
- Taban plakaları, ankrajlar ve temeller
- TBDY Bölüm 9'un enkesit, ek ve birleşim detayı kuralları
- Soğuk şekillendirilmiş C/Z profillerin kesit kontrolü
- Sürekli veya rijit uçlu kirişlerde kompozit çalışma, betonun sünmesi ve çatı kaplamasının diyafram etkisi
- Eğilme etkisindeki başlıkta cıvata deliği kaybı ve çubuk burulması
- Moment dağılımının olumlu etkisi I dışındaki profillerde (`Cb = 1` alınır)
- Çatı ve cephe kenar şeritlerindeki yüksek rüzgâr emmesi; kaplamanın kuşakları yandan tutması
- Yalnız çekmeye çalışan çaprazlar basınçta da çalışır kabul edilir; ilgili çubukta uyarı yazılır

## 7. Paylaşma ve SAP2000
- **Dosyaya kaydet** tek bir `.fstatik` dosyası üretir. Dosyada bilgisayar yolları yer almaz, ancak modelin kendisi yer alır.
- **SAP2000'e aktar** `.s2k` dosyası yazar. Deprem yükü bu dosyada yoktur.

### SAP2000 ile karşılaştırma
Statik kuvvetler, guseler ve ikinci mertebe etkisi SAP2000 26 ile sınanmıştır. Rijit kat diyaframı yoksa deprem sonuçları da aynıdır. Diyafram varken SAP2000, kısıtlı düğümlerin kütlesini yaklaşık aldığı için deprem sonuçları birkaç yüzde veya bağlantı kaçıklığı büyükse daha fazla ayrılabilir. Bu durumda rijit bağ yerine çok rijit gerçek çubuk kullanılan modelde iki program aynı sonucu verir.
