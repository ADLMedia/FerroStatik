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
  Stud'lar onaylı projede zaten varsa **Stud'lar onaylı projede var, olduğu gibi say** işaretlenir: stud'lar gerçek (kısmi) etkileşimiyle hesaba katılır, tutmayan koşullar listelenir.
- **Çatı ve cephe kenarları:** Kenar, köşe ve mahya şeritlerindeki yüksek rüzgâr emmesi kendiliğinden hesaba katılır; ayrıca bir şey girilmez. Şerit genişliği binanın ölçüsünden bulunur.
- **Z aşık:** Tekla'daki adı `ZZ200-2-20-70` (yükseklik-kalınlık-dudak-genişlik) biçimindeyse ya da ölçüleri kesit alanıyla tutuyorsa tanınır. Sonuç için kaplamanın aşığı tuttuğu işaretlenmelidir.
- **Kaplamanın dönme rijitliği:** Kaplamanın tuttuğu C ve Z aşıklarda, rüzgâr emmesinde serbest kalan alt başlık için kullanılır (Nm/m/rad). En az 0,66 mm trapez sacda 130 × metredeki vida sayısı alınabilir (TS EN 1993-1-3, 10.1.5.2). Sandviç panelde üretici değeri gerekir. Boş bırakılırsa 0 sayılır ve sonuç güvenli tarafta kalır.
- **X çaprazlar yalnız çekmeye çalışır:** Lama, çubuk ve ince korniyer çaprazlar için. Ortada kesişen çaprazlarda basınç alan sayılmaz. TBDY 9.7.4.3 bunu yalnız süneklik düzeyi sınırlı çerçevelerde kabul eder. Karşı çaprazı olmayan çapraz iki yönde de çalışır.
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

## 6. Profil deneme
Sonuç satırına veya 3B'de çubuğa çift tıklayın ya da **Profili değiştir…** düğmesine basın.
- Aday profiller tahmini doluluk, sehim oranı ve toplam ağırlık farkıyla listelenir. Listede olmayan profil adı yazılarak denenir (örnek: `HEA260`, `C200x80x20x2.5`).
- Değişiklik aynı ad ve profildeki bütün çubuklara, yalnız sınırı aşanlara veya tek çubuğa uygulanır. Ardından analiz yenilenir; kesin sonuç budur.
- **Tekla'daki profile dön** değişikliği geri alır. Tekla modeli hiçbir durumda değişmez; değiştirilen profiller Özet'te ve raporda yazar.
- Eksenler ve birleşimler eski profildeki yerinde kalır. Birleşimler yeni profile göre ayrıca düzenlenmelidir.

## 7. Alın levhası
Yükler bölümünde cıvata sınıfı seçilirse **Alın levhası** sekmesi moment aktaran kiriş ve makas uçlarını listeler.
- Levha, cıvata, guse, berkitme, arka levha ve kaynak ölçüleri Tekla modelinden okunur. Ölçüsü yazılmamış kaynağa bakılmaz ve bu belirtilir.
- **Kolon gövdesi kaymada** belirleyiciyse kolon gövdesi ek levha ya da çapraz berkitme isteyebilir. Modeldeki gövde ek levhaları hesaba katılmaz.
- Kolon gövdesine veya kutu kolona bağlanan uçlara bakılmaz; sayıları tablonun altında yazar.
- TBDY 9.4.2.1'in kirişten güçlü birleşim şartı orana katılmaz; tutmayan birleşim sayısı tablonun altında yazar.

## 8. Guse levhaları
**Guse levhaları** sekmesi, levhayla bağlanan mafsallı çapraz, boru, köşebent ve U profil uçlarını listeler. Cıvata sınıfı gerekmez; cıvatanın kendisi **Cıvata** sekmesindedir.
- Levhada akma, kopma, blok kırılma ve basınçta burkulma; çubuk ucunda kopma; çubuk–levha ve guse–mesnet kaynakları kontrol edilir.
- Üst üste binen iki levhanın kaçıklığı, basınçta ek moment olarak hesaba katılır.
- **Boru uç levhası:** Kutu profilin ucuna dik kaynaklı ve karşılıklı iki yanından cıvatalı levha T parçası olarak hesaplanır; kuvvetin yalnız cıvatalara bakan iki yüzden geçtiği kabul edilir. Cıvata sınıfı seçilmemişse cıvata katılmaz. Karşı levha hesaplanmaz.
- Bir gusede birden çok çubuk birleşiyorsa mesnet kaynağına kuvvetleri birlikte verilir.
- **Kaynaksız kenar:** Guse bir parçaya değiyor ama Tekla'da o kenara kaynak girilmemişse uyarı yazılır; o kenar da kaynaklanırsa çıkacak oran verilir.
- Tekla'da tek tarafa girilmiş kaynak tek taraflı sayılır.
- Alın levhasıyla uçtan bağlanan borulara, birden çok levhalı uçlara ve kesme kuvveti baskın uçlara bakılmaz; sayıları tablonun altında yazar.

## 9. Deprem detayı
**Deprem detayı** sekmesi TBDY 2018 Bölüm 9'un kuvvetten bağımsız kurallarını listeler. Yalnız depremi taşıyan çerçeve ve çaprazlara bakılır; konsol ve parapet girmez. Sonuçlar doluluk oranına katılmaz, ayrı değerlendirilir.

| Kural | Madde |
|---|---|
| Enkesit incelik sınırları, çelik sınıfı | 9.2.7 (Tablo 9.3), 9.2.3.1 |
| Kirişte yanal destek aralığı | 9.2.8.1 |
| Çapraz narinliği, K çapraz, yalnız çekmeye çalışan çapraz | 9.6.3, 9.6.4, 9.7.3, 9.7.4 |
| Birleşimin, kirişin olası momentini taşıması | 9.3.4.1, 9.4.2.1 |
| Kolonda süreklilik levhası ve kalınlığı | 9.3.4.3 |
| Kolon ekinin kirişe uzaklığı | 9.2.10.1 |
| Kolonun kirişten güçlü olması (süneklik düzeyi yüksek) | 9.3.2 |
| Cıvata sınıfı | 9.2.3.2 |

Süneklik düzeyi girilen R katsayısından alınır: 4 ve altı sınırlı, üstü yüksek (Tablo 4.1). Eğik makasta R, kirişin yakın olduğu yönden okunur.

## 10. Levha ağı (sonlu eleman)
Bir çubuk seçildiğinde **Levha ağıyla çöz…** düğmesi, analiz yapılmışsa o çubuğun alın levhasını, gusesini veya taban plakasını sonlu elemanla çözer ve formül sonucunun yanına yazar. Analizin parçası değildir; istenen birleşim için tek tek çalıştırılır.

- **Alın levhası:** Levha ve kolon başlığı birlikte eğilir; cıvatalar yalnız çeker, temas yalnız basar.
- **Taban plakası:** Beton yalnız basınç, ankraj yalnız çekme alır; iki yönlü moment birlikte uygulanır.
- **Guse:** Kendi düzleminde çözülür, basınçta burkulma yükü de bulunur. Üst üste binen levhaların kaçıklıkla burkulması yalnız formül tablosundadır.
- **Sınır:** Levhada %5 plastik uzama veya cıvatanın dayanımına ulaşıp %2 uzaması. Oran, bu sınıra gelen yükün tersidir.
- Her birleşim iki ayrı ağ sıklığında çözülür. İki sonuç %15'ten çok ayrılırsa uyarı yazılır.
- Kiriş ve kolon kesiti rijit sayılır; kaynak, kesme ve kolon gövdesi formül tablolarındadır.

## 11. Kolon ayağı ve temel
Yükler bölümünde **Beton sınıfı** seçilirse her kolonun taban plakası ve ankrajı kontrol edilir.
- **Ankraj çeliği** projedeki sınıftır (8.8, 10.9 gibi). Seçilmezse Tekla'daki malzeme kullanılır; Tekla'da çoğu zaman gerçek ankraj sınıfı yazmaz.
- **Beton ayak X ve Y** kenar uzaklığını belirler. Boşsa modeldeki beton parça kullanılır; o da yoksa kenar etkisine bakılmaz ve bu belirtilir.
- **Donatısız beton** 1'i aşarsa ankraj kuvvetini ayak donatısı taşımalıdır. Gereken donatı alanı parça bilgisinde yazar; mevcut donatı kontrol edilmez.
- **Zemin dayanımı, temel kalınlığı ve derinliği** birlikte girilirse gereken kare temel boyutu çıkar. Bağ kirişi ve komşu temel hesaba katılmaz.
- Aynı değerler bütün kolonlara uygulanır.

## 12. Claude sohbeti
Sağdaki **Claude** sekmesine istediğinizi yazın. Örnek: “Çatıya 75 kg/m² kar koy ve analiz et”, “Hangi kolonlar kurtarmıyor, neden?”
- Hesabı program yapar; Claude programın araçlarını çağırır ve sonucu anlatır.
- Yük, profil, mesnet ve uç bağlantısı değişiklikleri önce ekranda gösterilir, **Uygula** denmeden geçmez. Tekla modeli değişmez.
- **Claude aboneliği:** Bilgisayarda Claude Code kurulu olmalı ve bir kez giriş yapılmalıdır. Kullanım abonelik limitinden düşer.
- **API anahtarı:** `pip install anthropic` gerekir. Anahtar Windows Kimlik Bilgisi Yöneticisi'nde saklanır; ücret anahtar sahibine yazılır.
- Sorunuz ve araçların okuduğu proje özetleri (ad, profiller, yükler, sonuçlar) Anthropic'e gönderilir. Model dosyası gönderilmez. Sohbet kullanılmazsa hiçbir şey gönderilmez.
- **Durdur**, sohbeti kapatır; sonraki soru yeni sohbettir. Sohbet kaydedilmez.

## 13. Hesaba katılmayanlar
- Kiriş ve aşıkların mafsallı uçlarındaki levha ve kaynaklar; boru uç levhasının karşısındaki levha; guselerin birleştiği kolon gövdesi ve boru cidarının yerel eğilmesi
- Temel ve ayak donatısı, bağ kirişleri, zemin oturması; I ve kutu dışındaki kolonların ayakları
- TBDY Bölüm 9'da: kolon ve kiriş eklerinin dayanımı, Ek 9B'nin denenmiş birleşim detayları, V çaprazın kirişe verdiği dengelenmemiş kuvvet, yüksek süneklikte mekanizma kuvvetleri (9.6.2) ve dışmerkez çaprazlar (9.8)
- Kaplamanın tutmadığı Z aşıklar ve bindirmeli (üst üste geçen) Z aşığın ek yerindeki dayanım artışı; C ve Z profilde mesnette gövde ezilmesi ve soğuk şekillendirme dayanım artışı
- Sürekli veya rijit uçlu kirişlerde kompozit çalışma, betonun sünmesi ve çatı kaplamasının diyafram etkisi
- Eğilme etkisindeki başlıkta cıvata deliği kaybı ve çubuk burulması
- Moment dağılımının olumlu etkisi I dışındaki profillerde (`Cb = 1` alınır)
- Kaplama vidaları, saçak altındaki rüzgâr basıncı, parapetin emmeyi azaltması; kaplamanın kuşakları yandan tutması
- Yalnız çekmeye çalışan çaprazlar, seçenek işaretlenmezse basınçta da çalışır kabul edilir; ilgili çubukta uyarı yazılır. SAP2000 dosyasında çaprazlar her zaman iki yönde çalışır

## 14. Paylaşma ve SAP2000
- **Dosyaya kaydet** tek bir `.fstatik` dosyası üretir. Dosyada bilgisayar yolları yer almaz, ancak modelin kendisi yer alır.
- **SAP2000'e aktar** `.s2k` dosyası yazar. Deprem de dosyadadır:
  - `EX`, `EY`: R, D ve I ile azaltılmış tasarım spektrumu. En az taban kesmesi ve ikinci mertebe büyütmesi çarpanına katılmıştır.
  - `TX`, `TY`: %5 dışmerkezliğin yatay yükleri.
  - `D1_1`, `D1_2`…: depremli birleşimler; burulmanın her işareti ayrı yazılır. `B1`…: diğer birleşimler.
  - D ile büyütülmüş birleşimler, fiktif yükler ve azaltılmış rijitlik (genel analiz yöntemi) dosyada yoktur.

### SAP2000 ile karşılaştırma
Dosyadaki deprem verisi, dosya geri okunup yeniden çözülerek sınanır; bu sınama SAP2000'in kendisinde yapılmamıştır. Statik kuvvetler, guseler ve ikinci mertebe etkisi SAP2000 26 ile sınanmıştır. Rijit kat diyaframı yoksa deprem sonuçları da aynıdır. Diyafram varken SAP2000, kısıtlı düğümlerin kütlesini yaklaşık aldığı için deprem sonuçları birkaç yüzde veya bağlantı kaçıklığı büyükse daha fazla ayrılabilir. Bu durumda rijit bağ yerine çok rijit gerçek çubuk kullanılan modelde iki program aynı sonucu verir.
