# Changelog

Bu dosya **FerroStatik** projesindeki önemli değişiklikleri [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) ve [Semantic Versioning](https://semver.org/) standartlarına uygun olarak belgeler.

## [Unreleased]

### Eklenenler (Added)
- **Analiz et düğmesi** üst araç çubuğunda ve her zaman görünür (F5). Eksik bilgi varsa hangisi olduğu yazılır.
- **Claude sohbeti:** Yükler yazıyla girilebilir, analiz çalıştırılabilir ve sonuçlar sorulabilir. Yük değişikliği ekranda onaylanmadan uygulanmaz. Claude aboneliği (kurulu Claude Code) veya API anahtarı kullanılır; program sohbetsiz de çalışır.
- **Sohbetten model değişikliği:** Profil, kolon altı mesnedi ve uç bağlantısı yazıyla değiştirilebilir; aday profiller tahmini dolulukla sorulabilir. Değişiklik ekranda onaylanmadan uygulanmaz.
- **Levha ağı:** Seçilen alın levhası, guse veya taban plakası elastoplastik sonlu elemanla çözülür, gerilme renkle gösterilir ve formül sonucuyla karşılaştırılır.
- **SAP2000 dosyasında deprem:** Tasarım spektrumu, modal çözüm, %5 dışmerkezlik yükleri ve depremli birleşimler `.s2k` dosyasına yazılır.
- **Deprem detayı tablosu:** TBDY 2018 Bölüm 9'un enkesit sınırları, çapraz narinliği ve düzeni, kirişte yanal destek, süreklilik levhası, kolon eki, güçlü kolon ve birleşim kapasitesi kuralları çerçeve elemanlarında kontrol edilir.
- **Rüzgârda kenar şeritleri:** Çatının kenar, köşe ve mahya şeritleri ile cephe köşelerindeki yüksek emme, etki genişliği boyunca bölge bölge hesaplanır (TS EN 1991-1-4 Çizelge 7.1–7.4). Tek eğimli çatı ve mahyaya paralel rüzgâr kendi çizelgesini kullanır; küçük yüklenen alanda katsayı büyütülür.
- **Z aşık kontrolü:** Kaplamanın tuttuğu dudaklı Z profiller TS EN 1993-1-3 10.1 ile hesaplanır ve 3B görünümde çizilir. Profil denemede `Z200x70x20x2` yazılabilir.
- **İnce C profilin ataleti:** Tekla vermediğinde dudak dahil kesitten hesaplanır; sehimler buna göre değişir.
- **Guse levhası kontrolü:** Çapraz, boru, köşebent ve U profil uçlarında levha, çubuk ucu ve kaynaklar hesaplanır (ÇYTHYE 7.1.3, 13.2, 13.4; TBDY 9.7.5). Bir parçaya değen ama modelde kaynağı olmayan guse kenarları bildirilir.
- **Boru uç levhası:** Kutu profilin ucuna dik kaynaklı, iki yanından cıvatalı levhada levha eğilmesi, kaldırma etkisiyle cıvata, boru cidarı ve kaynak kontrol edilir (TS EN 1993-1-8 T parçası).
- **Kolon ayağı kontrolü:** Taban plakası, ankraj ve beton (ÇYTHYE 13.7–13.8, TS EN 1992-4) iki yönlü momentle hesaplanır; deprem D ile büyütülür. Zemin bilgisi girilirse gereken kare temel boyutu bulunur. Levha eğilmesi SCI P398 Örnek E.1 ile sınandı.
- **Alın levhası kontrolü:** Moment aktaran cıvatalı uçlarda cıvata, levha, kolon başlığı ve gövdesi, başlık kaynağı hesaplanır (TS EN 1993-1-8 T parçası, ÇYTHYE Bölüm 13). Çekme bölgesi SCI P398 Örnek C.1 ile sınandı.
- **Profil deneme:** Çubuğa veya sonuç satırına çift tıklanınca aday profiller tahmini doluluk, sehim ve ağırlık farkıyla listelenir. Seçilen profil hesapta değişir ve analiz yenilenir; Tekla modeli değişmez.
- **Soğuk şekillendirilmiş C profil kontrolü:** Etkin kesit (yerel ve distorsiyonel burkulma), eğilme, kesme, eksenel kuvvet ve kaplamanın tuttuğu aşıklar TS EN 1993-1-3'e göre kontrol edilir. Kaplamanın dönme rijitliği isteğe bağlı girilir.
- **Yalnız çekmeye çalışan X çaprazlar:** Seçilirse basınç alan çapraz her yük birleşiminde hesaptan çıkarılır; deprem, periyot ve öteleme buna göre bulunur.
- **Onaylı projedeki stud'lar:** Detay koşullarını tutmayan stud'lar da istenirse gerçek etkileşimiyle sayılır; tutmayan koşullar kirişin bilgisinde yazar.
- **Guse (haunch):** Kiriş ve makas uçlarındaki guseler Tekla modelinden bulunur; rijitliğe ve eğilme dayanımına katılır.
- Betonlu döşeme altında sınırı aşan kirişlerde, stud bilgisi girilmemişse kompozit çalışmanın sayılmadığı yazılır.
- **Büyütme değeri:** Şekil değiştirmenin kaç kat büyütüldüğü görünür ve elle yazılabilir. “Otomatik” ve “Gerçek (1 kat)” düğmeleri eklendi.
- **Hareket ölçüsü:** mm renk ölçeği, en çok hareket eden noktanın etiketi ve farenin altındaki noktanın hareketi.
- **Yön bilgisi:** Zemin gridi (açılıp kapanır), sağ altta X, Y, Z eksen göstergesi ve gökyüzü geçişli arka plan.
- **Stud'lu (kompozit) kiriş hesabı:** Kısmi etkileşim, detay koşulları ve beton dökülürken çelik kirişin kontrolü (Çelik Yapılar Yönetmeliği Bölüm 12).
- **Sehim kontrolü:** Kiriş, makas ve aşıklar için hareketli ve toplam yük sınırları (15.2).
- **Kat ötelemesi:** Depremde TBDY 4.9.1 kontrolü, rüzgârda bilgi amaçlı öteleme.
- **D ile büyütülmüş deprem:** Kolon, kiriş ve makaslar için ayrıca hesaplanır (TBDY 9.7.2).
- **Cıvata kontrolü:** Mafsallı uçlarda kesme, delik ezilmesi ve çekme.
- **En çok ne taşır?** Asma katın kesitlerine göre en büyük hareketli yükü bulur.
- **Koordinattan SS ve S1:** Değerler AFAD sitesinden DD-2 ve DD-3 için alınır.
- **AFAD raporu okuma:** İndirilen PDF rapordan SS ve S1 değerleri doldurulur.
- **Kaplama makası yandan tutuyor** seçeneği: Aşıklar arasında makasın yandan eğilmesi çatı paneline verilir; panele düşen kuvvet kN/m olarak yazılır.
- **Moment dağılımı (Cb):** I profillerde yanal burulmalı burkulma dayanımı, momentin çubuk boyunca değişimine göre artırılır (Denk. 9.1).
- **Çatıyı bastıran rüzgâr:** Emmenin yanında bastırma durumu da ayrı yük durumu olarak hesaplanır (TS EN 1991-1-4 Çizelge 7.2, 7.4).
- **Kuşaklara rüzgâr:** Cephe kuşakları kendi açıklıklarında rüzgârla eğilir; kolonlara giden toplam yük değişmez.
- **Delikli kesitte kopma:** Cıvata delikli I, U ve L uçlarında net kesit kontrolü (7.2.2, Tablo 7.1).
- Guseli parçalar SAP2000 dosyasına kendi ataletleriyle yazılır.
- **PDF rapor** ve sonuç tablolarının Excel'e aktarımı.

### Düzeltmeler (Fixed)
- **Kolon berkitmeleri:** Gövdenin iki yanına ayrı parçalar olarak konmuş berkitmeler alın levhası hesabında tek berkitme sayılır; önceden dikkate alınmıyordu.
- Sonuç satırına tıklayınca pencere büyüyüp ekrandan taşmıyor; 3B görünümün yakınlığı ve açısı da değişmiyor. Parçaya gitmek için “Seçilene yaklaş” düğmesi eklendi.
- **Mod sayısı:** Deprem hesabı 40 modda duruyor, bazı iç kuvvetler %7'ye kadar sapıyordu. Artık en az 120 mod kullanılır.
- **Kat diyaframı:** Döşeme, kolon düğümü yerine kendi düğümünün yüksekliğinden bağlanır.
- Guseli modelde SAP2000'e aktarma hata verip duruyordu.
- Rijitlik matrisleri toplu kurulur; analiz daha kısa sürer.
- **Deprem yönleri:** İki yönün en büyük kuvvetleri aynı anda oluşuyormuş gibi toplanıyordu. Artık TBDY Denk. 4.9'daki iki birleşim ayrı ayrı bakılır; doluluk oranları düşer.
- **D ile büyütülmüş deprem:** Yalnız düşey çapraz bağlanan çerçevelerin kolon ve kirişlerinde bakılır (TBDY 9.7.2). Moment aktaran çerçevede kolona yalnız eksenel kuvvet uygulanır (9.4.1.3).
- **İkinci mertebe:** Fiktif yük kararında kullanılan büyütme, zaten ikinci mertebeli sonuca bölündüğü için küçük çıkıyordu. Deprem kuvvetlerine TBDY 4.9.2 büyütmesi eklendi.
- Analizde E = 210000 yerine yönetmelikteki 200000 N/mm² kullanılır (G = 77200).
- Çelik ağırlığı, çubuklar düğüme kadar uzatıldığı için birkaç yüzde fazla çıkıyordu; Tekla ağırlığına eşitlendi.
- Eğimi 5 dereceden az çatıda rüzgâr emmesi düz çatı katsayısıyla alınır (−0,7).
- Sonucu çok etkileyen kabuller (ankastre kolon altı, 0 girilen çatı yükleri, döşemesiz sayılan alan) artık yazılır.
- Guseli kiriş ve makaslar ile bağlandıkları kolonlarda doluluk oranı olduğundan yüksek çıkıyordu.
- Bütün kütlesi aynı hizada olan yapıda (tek çerçeve) deprem kuvvetleri geçersiz sayı oluyordu. Hesapta geçersiz sayı oluşursa artık sonuç gösterilmez.
- Stud'lu kiriş hesabı açıkken sonuç tablosu sıralanırken program kapanıyordu.
- Pencerenin altında ikinci bir sekme çubuğu görünüyordu.
- Titreşim modlarında gerçek karşılığı olmayan mm değeri artık yazılmaz.

## [0.3.0] - 2026-12-25

Geliştirme sürümü; kurulum dosyası yayınlanmadı. Ön hesap aracıdır; resmi statik hesabın yerine geçmez.

### Eklenenler (Added)
- **Kesit kontrolü:** Çelik Yapılar Yönetmeliği'ne (YDKT) göre çekme, burkulma, yanal burkulmalı eğilme, kesme ve bileşik etki. Genel analiz yöntemi kullanılır.
- **Zorlanma renkleri:** Çubuklar 3B görünümde doluluk oranına göre boyanır. Kontrol edilmeyenler gri kalır ve nedeni yazılır.
- **Burkulma boyları:** Modeldeki bağlantılardan bulunur; seçilen parça için elle düzeltilebilir.
- **Tekla'dan çekme:** Tekla Structures 19.0, 2023, 2025 ve 2026 modelleri salt okunur çekilir; düğüm, mafsal ve mesnetler cıvata, kaynak ve levhalardan kurulur.
- **Yükler ve analiz:** Çatı, kat, kar, rüzgâr (TS EN 1991-1-4) ve deprem (TBDY 2018) yükleri, birleşimler, şekil değiştirme ve titreşim modları. Yük ile mesnet tepkisi tutmazsa sonuç gösterilmez.
- **Proje dosyası (`.fstatik`):** Model, seçimler ve yükler tek dosyada paylaşılır; Tekla olmayan bilgisayarda açılır.
- **SAP2000 aktarımı (`.s2k`):** Geometri, kesit, mafsal, statik yük ve birleşimler.
- **Örnek hangar:** Tekla olmadan denemek için **Aç** listesinde yer alır.

### Bilinen Sınırlar
- Birleşim, taban plakası, ankraj, temel, göreli kat ötelemesi ve TBDY Bölüm 9 koşulları kontrol edilmez.
- Soğuk şekillendirilmiş C/Z profiller hesaba girer, kesit kontrolü yapılmaz.
- Guse (haunch) katkısı ve cıvata deliği kaybı hesaba katılmaz.
- Deprem yükü SAP2000 dosyasına yazılmaz.
