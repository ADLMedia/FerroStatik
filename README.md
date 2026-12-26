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
  <a href="https://github.com/ADLMedia/FerroStatik/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ADLMedia/FerroStatik/ci.yml?style=flat-square&label=CI" alt="CI" /></a>
  <img src="https://img.shields.io/badge/Tekla%20Structures-19.0%20%7C%202023%20%7C%202025%20%7C%202026-1E3A8A?style=flat-square" alt="Tekla 19.0, 2023, 2025, 2026" />
  <img src="https://img.shields.io/badge/UI-Turkish-0E7490?style=flat-square" alt="UI language: Turkish" />
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0F6B3A?style=flat-square" alt="Windows x64" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-475569?style=flat-square" alt="MIT License" /></a>
</p>

---


> [!IMPORTANT]
> FerroStatik is a **preliminary design aid**. It does not replace the official structural calculation. Every result must be reviewed and approved by the responsible structural engineer.

## Getting Started

FerroStatik is in active development and **no installer is published yet**. Run it from source with Python 3.11 or newer (tested on 3.13):

```powershell
git clone https://github.com/ADLMedia/FerroStatik.git
cd FerroStatik
pip install -r requirements.txt
python -m ferrostatik
```

Open your Tekla model and click **Tekla'dan çek** (Pull from Tekla), or choose the bundled sample hangar from **Aç** (Open) to try it without Tekla.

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
| **Loads** | Roof, floor, snow and additional loads; wind to TS EN 1991-1-4 with edge, corner and ridge zones, and seismic to TBDY 2018 (modal response spectrum). Values that are not entered are never assumed: the analysis does not start. |
| **Analysis** | 3D frame solver, LRFD load combinations, rigid floor diaphragms, optional tension-only X-braces. Loads and reactions are compared on every run; if they do not balance, no results are shown. |
| **Member checks** | Tension, flexural and torsional buckling, bending with lateral-torsional buckling, shear and combined forces to the Turkish steel code (ÇYTHYE, LRFD), using the direct analysis method with reduced stiffness and notional loads. Buckling lengths are found from the model and can be overridden. Cold-formed lipped C sections are checked to EN 1993-1-3, including purlins restrained by sheeting. |
| **Section trials** | Double-click a member to list alternative sections with estimated utilisation, deflection and weight change, then re-run the analysis. The Tekla model stays unchanged. |
| **Moment end plates** | Bolts with prying, end plate, column flange and web, panel zone and flange welds (EN 1993-1-8 T-stub, Turkish steel code). |
| **Seismic detailing** | Turkish seismic code (TBDY 2018) Chapter 9: section slenderness, brace slenderness and layout, lateral bracing, continuity plates, splices, strong column. |
| **Gusset plates** | Plate yielding, rupture, block shear, buckling with lap eccentricity, member end rupture and welds; reports touching edges that have no weld in the model. |
| **Column bases** | Base plate, anchors and concrete under biaxial moment with overstrength-amplified earthquake forces; required square footing size. |
| **Claude side chat** | Optional. Enter loads and ask about results in plain language; the program does all calculations and every load change needs confirmation. Uses an installed Claude Code or an API key. |
| **Composite beams** | Optional shear-stud design of simply supported floor beams: partial interaction, detailing rules and the bare-steel construction stage. |
| **Serviceability** | Vertical deflection limits, seismic storey drift (TBDY 4.9.1) and wind sway for information. |
| **Bolts** | Shear, bearing, tension and net-section rupture at pinned member ends for a user-selected bolt class, with overstrength-amplified seismic forces. |
| **Load helpers** | Finds the largest live load a floor can carry and gets SS / S1 from the AFAD hazard map by coordinates or from a downloaded PDF report. |
| **Report** | PDF report with 3D image, loads, results and assumptions; result tables as `.csv` for Excel. |
| **3D view** | Solid and analytical model, utilisation colours, deformed shapes, mode shapes, load arrows. |
| **Project file (`.fstatik`)** | Model, decisions and loads in one file. Opens on a PC without Tekla. Contains no computer paths. |
| **Plate mesh** | Elastic-plastic finite element solution of a selected end plate, gusset or base plate with contact, bolts and mesh check, next to the formula result. |
| **SAP2000 export** | `.s2k` file with geometry, sections, releases, static loads, response spectrum and combinations for independent verification. |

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

Not checked yet: plates and welds at pinned beam and purlin ends, footing and pedestal reinforcement. Cold-formed Z purlins are checked only when the cladding restrains them. Haunches are included in the analysis and checks. Bolt holes in bending flanges, member torsion and roof diaphragm action are not taken into account. The seismic load case is not included in the SAP2000 export. The full list is in the [User Guide](docs/USER_GUIDE.md).

---

## Documentation
- [**User Guide**](docs/USER_GUIDE.md) — workflow, results and limits (Turkish).
- [**Architecture**](docs/ARCHITECTURE.md) — packages, data flow and design rules.
- [**Release Process**](docs/RELEASE_PROCESS.md) — manual release pipeline and local build.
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
