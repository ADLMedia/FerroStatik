<p align="center">
  <a href="../README.md">English</a> | <strong>Türkçe</strong> | <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <img src="../assets/ferrostatik.png" alt="FerroStatik Logo" width="110" />
</p>

<h1 align="center">FerroStatik</h1>

<p align="center">
  <strong>Tekla Structures Modelinden Doğrudan Statik Ön Hesap ve Çelik Kesit Kontrolü</strong>
</p>

<p align="center">
  <a href="https://github.com/ADLMedia/FerroStatik/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ADLMedia/FerroStatik/ci.yml?style=flat-square&label=CI" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Tekla%20Structures-19.0%20%7C%202023%20%7C%202025%20%7C%202026-1E3A8A?style=flat-square" alt="Tekla 19.0, 2023, 2025, 2026" />
  <img src="https://img.shields.io/badge/aray%C3%BCz-T%C3%BCrk%C3%A7e-0E7490?style=flat-square" alt="Arayüz dili: Türkçe" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0F6B3A?style=flat-square" alt="Windows x64" />
  <a href="../LICENSE"><img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" /></a>
</p>

---


> [!IMPORTANT]
> FerroStatik bir **ön hesap** aracıdır; resmi statik hesabın yerine geçmez. Bütün sonuçlar statik sorumlusu tarafından incelenip onaylanmalıdır.

## Çalıştırma

Program geliştirme aşamasındadır, **henüz kurulum dosyası yayınlanmıyor**. Python 3.11 veya üstüyle kaynaktan çalışır (3.13 ile denendi):

```powershell
git clone https://github.com/ADLMedia/FerroStatik.git
cd FerroStatik
pip install -r requirements.txt
python -m ferrostatik
```

Sonraki açılışlarda `FerroStatik.bat` yeterlidir. Tekla modeliniz açıkken **Tekla'dan çek**'e basın. Tekla olmadan denemek için **Aç** listesindeki örnek hangarı kullanın.

---

## Özellikler

| Bölüm | Yaptığı iş |
| :--- | :--- |
| **Tekla'dan çekme** | Parça, kesit, cıvata, kaynak ve bileşenleri okur. Modele **hiçbir şey yazmaz**. Birden fazla açık Tekla ayrı ayrı listelenir. |
| **Hesap modeli** | Düğüm, kaçıklık, mafsal ve mesnetleri gerçek cıvata, kaynak ve levhalardan kurar. Emin olunamayan bağlantıları listeler; elle değiştirilebilir. |
| **Yükler** | Çatı, kat, kar ve ek yükler; TS EN 1991-1-4 rüzgâr (kenar, köşe ve mahya şeritleriyle), TBDY 2018 deprem (mod birleştirme). Girilmeyen değer varsayılmaz, analiz başlamaz. |
| **Analiz** | 3B çerçeve çözümü, YDKT yük birleşimleri, rijit diyafram, istenirse yalnız çekmeye çalışan X çaprazlar. Yük ve mesnet tepkisi her seferinde karşılaştırılır; tutmazsa sonuç gösterilmez. |
| **Kesit kontrolü** | Çelik Yapılar Yönetmeliği'ne göre çekme, burkulma, yanal burkulmalı eğilme, kesme ve bileşik etki. Genel analiz yöntemi kullanılır. Burkulma boyları modelden bulunur, elle düzeltilebilir. Soğuk şekillendirilmiş C aşıklar TS EN 1993-1-3'e göre kontrol edilir. |
| **3B görünüm** | Katı ve hesap modeli, zorlanma renkleri, şekil değiştirme, titreşim modları, yük okları. |
| **Proje dosyası (`.fstatik`)** | Model, seçimler ve yükler tek dosyada. Tekla olmayan bilgisayarda açılır. Bilgisayar yolları yazılmaz. |
| **Profil deneme** | Çubuğa çift tıklanınca aday profiller tahmini doluluk, sehim ve ağırlık farkıyla listelenir; seçilen profille analiz yenilenir. Tekla modeli değişmez. |
| **Alın levhası** | Cıvata (kaldırma etkisiyle), levha, kolon başlığı ve gövdesi, kayma bölgesi ve başlık kaynağı (TS EN 1993-1-8 T parçası, ÇYTHYE). |
| **Deprem detayı** | TBDY Bölüm 9: enkesit sınırları, narinlik, yanal destek, süreklilik levhası, kolon eki, güçlü kolon. |
| **Guse levhaları** | Akma, kopma, blok kırılma, kaçıklıkla burkulma, çubuk ucu ve kaynaklar (ÇYTHYE); modelde kaynağı unutulmuş kenarları bildirir. |
| **Kolon ayağı** | Taban plakası, ankraj ve beton; iki yönlü moment ve D ile büyütülmüş deprem. Gereken kare temel boyutu. |
| **Claude sohbeti** | İsteğe bağlı. Yükler yazıyla girilir, sonuçlar sorulur; hesabı program yapar, her yük değişikliği onay ister. Kurulu Claude Code veya API anahtarı kullanılır. |
| **Stud'lu kiriş** | İki ucu mafsallı döşeme kirişlerinde isteğe bağlı kompozit hesap: kısmi etkileşim, detay koşulları ve beton dökülürken çelik kiriş kontrolü. |
| **Sehim ve öteleme** | Düşey sehim sınırları, depremde kat ötelemesi (TBDY 4.9.1), rüzgârda bilgi amaçlı öteleme. |
| **Cıvata** | Mafsallı uçlarda, seçilen cıvata sınıfıyla kesme, delik ezilmesi, çekme ve delikli kesitte kopma. |
| **Yük yardımcıları** | Asma katın taşıyabileceği en büyük hareketli yükü bulur; SS ve S1 değerlerini koordinatla AFAD sitesinden veya indirilen PDF rapordan alır. |
| **Rapor** | 3B görüntü, yükler, sonuçlar ve kabullerle PDF rapor; Excel için `.csv` tablolar. |
| **Levha ağı** | Seçilen alın levhası, guse veya taban plakası için temaslı, elastoplastik sonlu eleman çözümü; formül sonucunun yanında verilir. |
| **SAP2000 aktarımı** | Geometri, kesit, mafsal, statik yük, deprem spektrumu ve birleşimleri içeren `.s2k` dosyası. |

---

## Önizleme

![Kesit kontrolü](images/kesit-kontrolu.png)
![Seçilen parça](images/parca.png)
![Şekil değiştirme](images/sekil-degistirme.png)

*Görüntülerdeki model programla gelen örnek hangardır, gerçek bir proje değildir.*

---

## Kapsam Dışı

Mafsallı kiriş ve aşık uçlarındaki levha ve kaynaklar ile temel ve ayak donatısı henüz kontrol edilmez. Z aşıklar yalnız kaplama tutuyorsa kontrol edilir. Tam liste [Kullanım Kılavuzu](USER_GUIDE.md)'ndadır.

## Belgeler
[Kullanım Kılavuzu](USER_GUIDE.md) | [Mimari](ARCHITECTURE.md) | [Değişiklikler](CHANGELOG.md) | [Sürüm Süreci](RELEASE_PROCESS.md)

## Lisans
**MIT Lisansı** — [LICENSE](../LICENSE) ve [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## ADLMedia Tekla Araçları
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Çelik metraj, stok düşümü ve 2D kesim listesi.
- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Yeni Tekla modellerini 19.0 biçimine dönüştürür.
- [**Lyta**](https://github.com/ADLMedia/Lyta) — Tekla NC dosyalarını ProNest ve DXF tabanlı yazılımlar için dönüştürür.
- [**TeklaSteelStair**](https://github.com/ADLMedia/TeklaSteelStair) — Parametrik çelik merdiven ve korkuluk eklentileri.
