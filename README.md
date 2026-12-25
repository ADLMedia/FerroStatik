<p align="center">
  <strong>English</strong> | <a href="docs/README.tr.md">Türkçe</a> | <a href="docs/README.de.md">Deutsch</a>
</p>

<p align="center">
  <img src="assets/ferrostatik.png" alt="FerroStatik Logo" width="110" />
</p>

<h1 align="center">FerroStatik</h1>

<p align="center">
  <strong>Preliminary Structural Analysis & Steel Member Checks Directly from Tekla Structures Models</strong>
</p>

<p align="center">
  <a href="https://github.com/ADLMedia/FerroStatik/releases/latest"><img src="https://img.shields.io/github/v/release/ADLMedia/FerroStatik?style=flat-square&color=0B4F8A" alt="Latest Release" /></a>
  <a href="https://github.com/ADLMedia/FerroStatik/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ADLMedia/FerroStatik/ci.yml?style=flat-square&label=CI" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Tekla%20Structures-19.0%20%7C%202023%20%7C%202025%20%7C%202026-1E3A8A?style=flat-square" alt="Tekla 19.0, 2023, 2025, 2026" />
  <img src="https://img.shields.io/badge/UI-Turkish-0E7490?style=flat-square" alt="UI language: Turkish" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0F6B3A?style=flat-square" alt="Windows x64" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" /></a>
</p>

---


> [!IMPORTANT]
> FerroStatik is a **preliminary design aid**. It does not replace the official structural calculation. Every result must be reviewed and approved by the responsible structural engineer.

## Installation

1. Download **`FerroStatik_Setup_vX.Y.Z.exe`** from the [**Latest Release**](https://github.com/ADLMedia/FerroStatik/releases/latest) page.
2. Run the setup and click **Kur** (Install). No Python or administrator privileges required.
3. Start FerroStatik with your Tekla model open and click **Tekla'dan çek** (Pull from Tekla), or open the bundled sample hangar from **Aç** (Open) to try it without Tekla.

The user interface is currently in Turkish.

---

## Workflow

```mermaid
flowchart LR
    T["Tekla Structures<br/>(read-only)"] --> M["Analytical model<br/>nodes, members, hinges, supports"]
    F["Shared .fstatik file"] --> M
    M --> Y["Loads<br/>dead, live, snow, wind, seismic"]
    Y --> A["Static + modal analysis"]
    A --> K["Member checks<br/>utilisation colours in 3D"]
    A --> S["SAP2000 .s2k"]
```

---

## Key Features

| Module | Capabilities |
| :--- | :--- |
| **Tekla import** | Reads parts, sections, bolts, welds and components through the Tekla Open API. The model is **never modified**. Several open Tekla sessions are listed separately. |
| **Analytical model** | Builds nodes, eccentricity links, hinges and supports from the real bolts, welds and plates. Uncertain connections are listed for review and can be changed by hand. |
| **Loads** | Roof, floor, snow and additional loads; wind to TS EN 1991-1-4 and seismic to TBDY 2018 (modal response spectrum). Values that are not entered are never assumed: the analysis does not start. |
| **Analysis** | 3D frame solver, LRFD load combinations, rigid floor diaphragms. Loads and reactions are compared on every run; if they do not balance, no results are shown. |
| **Member checks** | Tension, flexural and torsional buckling, bending with lateral-torsional buckling, shear and combined forces to the Turkish steel code (ÇYTHYE, LRFD), using the direct analysis method with reduced stiffness and notional loads. Buckling lengths are found from the model and can be overridden. |
| **3D view** | Solid and analytical model, utilisation colours, deformed shapes, mode shapes, load arrows. |
| **Project file (`.fstatik`)** | Model, decisions and loads in one file. Opens on a PC without Tekla. Contains no computer paths. |
| **SAP2000 export** | `.s2k` file with geometry, sections, releases, static loads and combinations for independent verification. |

---

## Previews

### Member checks with utilisation colours
![Member checks](docs/images/kesit-kontrolu.png)

### Governing member, buckling lengths and end conditions
![Selected member](docs/images/parca.png)

### Deformed shape on the analytical model
![Deformed shape](docs/images/sekil-degistirme.png)

*The model shown is the bundled sample hangar, not a real project.*

---

## Scope and Limits

Not checked yet: connections, base plates, anchors, footings, storey drift and the TBDY Chapter 9 detailing rules. Cold-formed C/Z sections are analysed but reported as "not checked". Haunches, bolt-hole deductions and member torsion are not taken into account. The seismic load case is not included in the SAP2000 export. The full list is in the [User Guide](docs/USER_GUIDE.md).

---

## Documentation
- [**User Guide**](docs/USER_GUIDE.md) — workflow, results and limits (Turkish).
- [**Architecture**](docs/ARCHITECTURE.md) — packages, data flow and design rules.
- [**Release Process**](docs/RELEASE_PROCESS.md) — tag-based release pipeline and local build.
- [**Changelog**](docs/CHANGELOG.md) | [**Third-Party Licenses**](docs/THIRD_PARTY_LICENSES.md) | [**Security Policy**](.github/SECURITY.md) | [**Contributing Guide**](.github/CONTRIBUTING.md)

---

## Developer Setup & Build

```powershell
git clone https://github.com/ADLMedia/FerroStatik.git
cd FerroStatik
pip install -r requirements-dev.txt

# Run the tests (no Tekla required)
python -m unittest discover -s tests -v

# Launch from source
python -m ferrostatik
```

Build `release\FerroStatik_Setup_vX.Y.Z.exe` and `SHA256SUMS.txt` from Git Bash with `sh kurulum/paketle.sh`.

## License
Licensed under the **MIT License** — see [LICENSE](LICENSE) and [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md).

---

## ADLMedia Tekla Tools
- [**FerroCore**](https://github.com/ADLMedia/FerroCore) — Steel quantity takeoff, stock deduction and 2D CAD cutting sheets for Tekla Structures.
- [**TeklaDowngrader**](https://github.com/ADLMedia/TeklaDowngrader) — Converts newer Tekla Structures models (2016–2026+) to Tekla Structures 19.0 format.
- [**Lyta**](https://github.com/ADLMedia/Lyta) — Converts Tekla NC files for ProNest or DXF-based nesting software.
- [**TeklaSteelStair**](https://github.com/ADLMedia/TeklaSteelStair) — Parametric steel stair & railing plugin suite for Tekla Structures (19.0–2026+).
