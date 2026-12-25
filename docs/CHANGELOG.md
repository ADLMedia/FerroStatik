# Changelog

Bu dosya **FerroStatik** projesindeki önemli değişiklikleri [Keep a Changelog](https://keepachangelog.com/tr/1.1.0/) ve [Semantic Versioning](https://semver.org/) standartlarına uygun olarak belgeler.

## [Unreleased]

### Eklenenler (Added)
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
- **PDF rapor** ve sonuç tablolarının Excel'e aktarımı.

### Düzeltmeler (Fixed)
- Guseli kiriş ve makaslar ile bağlandıkları kolonlarda doluluk oranı olduğundan yüksek çıkıyordu.
- Bütün kütlesi aynı hizada olan yapıda (tek çerçeve) deprem kuvvetleri geçersiz sayı oluyordu. Hesapta geçersiz sayı oluşursa artık sonuç gösterilmez.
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
