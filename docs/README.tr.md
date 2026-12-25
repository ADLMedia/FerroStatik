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
  <a href="https://github.com/ADLMedia/FerroStatik/releases/latest"><img src="https://img.shields.io/github/v/release/ADLMedia/FerroStatik?style=flat-square&color=0B4F8A" alt="Latest Release" /></a>
  <a href="https://github.com/ADLMedia/FerroStatik/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ADLMedia/FerroStatik/ci.yml?style=flat-square&label=CI" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Tekla%20Structures-19.0%20%7C%202023%20%7C%202025%20%7C%202026-1E3A8A?style=flat-square" alt="Tekla 19.0, 2023, 2025, 2026" />
  <img src="https://img.shields.io/badge/aray%C3%BCz-T%C3%BCrk%C3%A7e-0E7490?style=flat-square" alt="Arayüz dili: Türkçe" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0F6B3A?style=flat-square" alt="Windows x64" />
  <a href="../LICENSE"><img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" /></a>
</p>

---


> [!IMPORTANT]
> FerroStatik bir **ön hesap** aracıdır; resmi statik hesabın yerine geçmez. Bütün sonuçlar statik sorumlusu tarafından incelenip onaylanmalıdır.

## Kurulum

1. [**En Güncel Sürüm**](https://github.com/ADLMedia/FerroStatik/releases/latest) sayfasından **`FerroStatik_Setup_vX.Y.Z.exe`** dosyasını indirin.
2. Çalıştırıp **Kur**'a basın. Python veya yönetici izni gerekmez.
3. Tekla modeliniz açıkken **Tekla'dan çek**'e basın. Tekla olmadan denemek için **Aç** listesindeki örnek hangarı kullanın.

---

## Özellikler

| Bölüm | Yaptığı iş |
| :--- | :--- |
| **Tekla'dan çekme** | Parça, kesit, cıvata, kaynak ve bileşenleri okur. Modele **hiçbir şey yazmaz**. Birden fazla açık Tekla ayrı ayrı listelenir. |
| **Hesap modeli** | Düğüm, kaçıklık, mafsal ve mesnetleri gerçek cıvata, kaynak ve levhalardan kurar. Emin olunamayan bağlantıları listeler; elle değiştirilebilir. |
| **Yükler** | Çatı, kat, kar ve ek yükler; TS EN 1991-1-4 rüzgâr, TBDY 2018 deprem (mod birleştirme). Girilmeyen değer varsayılmaz, analiz başlamaz. |
| **Analiz** | 3B çerçeve çözümü, YDKT yük birleşimleri, rijit diyafram. Yük ve mesnet tepkisi her seferinde karşılaştırılır; tutmazsa sonuç gösterilmez. |
| **Kesit kontrolü** | Çelik Yapılar Yönetmeliği'ne göre çekme, burkulma, yanal burkulmalı eğilme, kesme ve bileşik etki. Genel analiz yöntemi kullanılır. Burkulma boyları modelden bulunur, elle düzeltilebilir. |
| **3B görünüm** | Katı ve hesap modeli, zorlanma renkleri, şekil değiştirme, titreşim modları, yük okları. |
| **Proje dosyası (`.fstatik`)** | Model, seçimler ve yükler tek dosyada. Tekla olmayan bilgisayarda açılır. Bilgisayar yolları yazılmaz. |
| **SAP2000 aktarımı** | Geometri, kesit, mafsal, statik yük ve birleşimleri içeren `.s2k` dosyası. |

---

## Önizleme

![Kesit kontrolü](images/kesit-kontrolu.png)
![Seçilen parça](images/parca.png)
![Şekil değiştirme](images/sekil-degistirme.png)

*Görüntülerdeki model programla gelen örnek hangardır, gerçek bir proje değildir.*

---

## Kapsam Dışı

Birleşimler, taban plakaları, ankrajlar, temeller, göreli kat ötelemesi ve TBDY Bölüm 9 koşulları henüz kontrol edilmez. Soğuk şekillendirilmiş C/Z profiller hesaba girer, kesit kontrolü yapılmaz. Tam liste [Kullanım Kılavuzu](USER_GUIDE.md)'ndadır.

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
