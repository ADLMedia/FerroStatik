<p align="center">
  <a href="../README.md">English</a> | <a href="README.tr.md">Türkçe</a> | <strong>Deutsch</strong>
</p>

<p align="center">
  <img src="../assets/ferrostatik.png" alt="FerroStatik Logo" width="110" />
</p>

<h1 align="center">FerroStatik</h1>

<p align="center">
  <strong>Statische Vorbemessung und Stahlnachweise direkt aus Tekla-Structures-Modellen</strong>
</p>

<p align="center">
  <a href="https://github.com/ADLMedia/FerroStatik/releases/latest"><img src="https://img.shields.io/github/v/release/ADLMedia/FerroStatik?style=flat-square&color=0B4F8A" alt="Latest Release" /></a>
  <a href="https://github.com/ADLMedia/FerroStatik/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ADLMedia/FerroStatik/ci.yml?style=flat-square&label=CI" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Tekla%20Structures-19.0%20%7C%202023%20%7C%202025%20%7C%202026-1E3A8A?style=flat-square" alt="Tekla 19.0, 2023, 2025, 2026" />
  <img src="https://img.shields.io/badge/Oberfl%C3%A4che-T%C3%BCrkisch-0E7490?style=flat-square" alt="Oberfläche: Türkisch" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0F6B3A?style=flat-square" alt="Windows x64" />
  <a href="../LICENSE"><img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" /></a>
</p>

---


> [!IMPORTANT]
> FerroStatik dient der **Vorbemessung** und ersetzt keine offizielle statische Berechnung. Alle Ergebnisse sind vom verantwortlichen Tragwerksplaner zu prüfen und freizugeben.

## Installation

1. **`FerroStatik_Setup_vX.Y.Z.exe`** von der Seite [**Neueste Version**](https://github.com/ADLMedia/FerroStatik/releases/latest) herunterladen.
2. Setup starten und auf **Kur** (Installieren) klicken. Weder Python noch Administratorrechte sind erforderlich.
3. Bei geöffnetem Tekla-Modell **Tekla'dan çek** (Aus Tekla laden) wählen oder über **Aç** (Öffnen) die mitgelieferte Beispielhalle laden.

Die Programmoberfläche ist derzeit nur auf Türkisch verfügbar.

---

## Hauptfunktionen

- **Tekla-Import:** Liest Bauteile, Profile, Schrauben, Schweißnähte und Komponenten. Das Modell wird **nicht verändert**.
- **Statisches Modell:** Knoten, Exzentrizitäten, Gelenke und Auflager werden aus den tatsächlichen Verbindungen abgeleitet und können angepasst werden.
- **Lasten:** Eigengewicht, Nutzlast, Schnee, Wind (TS EN 1991-1-4) und Erdbeben (TBDY 2018). Fehlende Angaben werden nicht angenommen.
- **Berechnung:** Räumliches Stabwerk mit Gleichgewichtskontrolle bei jedem Lauf.
- **Stahlnachweise:** Zug, Knicken, Biegung mit Biegedrillknicken, Querkraft und kombinierte Beanspruchung nach der türkischen Stahlbaunorm (ÇYTHYE, LRFD).
- **Projektdatei (`.fstatik`)** und **SAP2000-Export (`.s2k`)**.

Noch nicht enthalten: Verbindungen, Fußplatten, Anker, Fundamente, Stockwerksverschiebungen und Nachweise für kaltgeformte C-/Z-Profile.

---

## Vorschau

![Stahlnachweise](images/kesit-kontrolu.png)
![Verformung](images/sekil-degistirme.png)

## Lizenz
**MIT-Lizenz** — siehe [LICENSE](../LICENSE) und [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

---

## ADLMedia Tekla-Werkzeuge
[**FerroCore**](https://github.com/ADLMedia/FerroCore) | [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) | [**Lyta**](https://github.com/ADLMedia/Lyta) | [**TeklaSteelStair**](https://github.com/ADLMedia/TeklaSteelStair)
