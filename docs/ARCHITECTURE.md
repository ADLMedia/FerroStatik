# Architecture

```text
Tekla ──StatikBridge.exe──> model.jsonl ──> model/ ──> loads/ + codes/ ──> solver/ ──> tahkik.py ──> ui/ , export/
```

| Path | Responsibility |
| :--- | :--- |
| `bridge/` | C# bridge, one executable per Tekla version. Reads the model, never writes. |
| `ferrostatik/tekla/` | Finds open Tekla sessions and runs the bridge. |
| `ferrostatik/model/` | Reads the raw model, builds the analytical model, stores decisions and loads, `.fstatik` files. |
| `ferrostatik/model/profil.py` | Section series, section names typed by the user, estimated utilisation of trial sections. |
| `ferrostatik/loads/` | Load areas and their distribution to members. |
| `ferrostatik/codes/` | `tr.py`: wind, seismic and combinations. `celik.py`: section strengths. `ince.py`: cold-formed C and Z sections (EN 1993-1-3). `loads/ruzgar.py` places the wind zones. Clause numbers are in the comments. |
| `ferrostatik/solver/` | 3D frame solver, modal analysis, section properties. `levha.py`: DKT and six-node triangles, von Mises plasticity, one-way springs, plate buckling. |
| `ferrostatik/ag.py`, `ui/ag.py` | Plate mesh of one selected joint, built from the geometry found by the formula checks. |
| `ferrostatik/analiz.py` | Builds load cases and combinations and runs the analysis. |
| `ferrostatik/cekme.py` | Tension-only X-braces: per-combination iteration without refactorising the stiffness matrix. |
| `ferrostatik/tahkik.py` | Buckling lengths and member checks. |
| `ferrostatik/kompozit.py` | Composite floor beams with shear studs. |
| `ferrostatik/sehim.py` | Vertical deflection checks. |
| `ferrostatik/birlesim.py`, `codes/tparca.py` | Moment end plates: geometry from the model, equivalent T-stub resistances. |
| `ferrostatik/baglanti.py` | Gusset and tongue plates of braces: load path from the model, Whitmore section, block shear, buckling with lap eccentricity, weld groups. |
| `ferrostatik/detay.py` | Seismic detailing rules of TBDY 2018 Chapter 9 (section limits, bracing, continuity plates, splices). |
| `ferrostatik/taban.py`, `codes/ankraj.py` | Column bases: plastic equilibrium, plate yield lines, concrete failure modes, footing size. |
| `ferrostatik/sohbet/`, `ui/sohbet.py` | Claude side chat: one tool list, two connections (installed `claude` command or API key). Load changes need the user's confirmation. |
| `ferrostatik/civata.py` | Bolt checks at pinned member ends. |
| `ferrostatik/kapasite.py` | Largest live load a floor can carry. |
| `ferrostatik/afad.py` | SS and S1 from the AFAD hazard map: by coordinates or from a downloaded PDF report. |
| `ferrostatik/rapor.py` | Result tables, report HTML and CSV export. |
| `ferrostatik/export/` | SAP2000 `.s2k`. |
| `ferrostatik/ui/` | PySide6 desktop interface and OpenGL view. |

## Design rules
1. **Tekla is read-only.** A test guards the bridge source.
2. **No network access, with two exceptions.** `sohbet/baglanti.py` talks to Claude only when the user sends a chat message; project summaries requested by the tools are included, the model file is not. Its tool server listens on 127.0.0.1 with a random token. `afad.py` sends the coordinates typed by the user to `tdth.afad.gov.tr` when the button is pressed. A test rejects network imports everywhere else inside `ferrostatik/`.
3. **Nothing is assumed silently.** Missing input stops the analysis; every assumption is listed in the summary.
4. **Equilibrium is mandatory.** If loads and reactions differ, no result is shown.
5. Units are N and mm internally.

## Verification
- Closed-form examples and published section values in `tests/`.
- Effective section properties of a cold-formed C section agree with a published worked example (University of Liège) within 0.3 %.
- Plate elements are tested against closed-form plate deflections, plastic limit loads and buckling loads; joint meshes against hand-calculated limit cases (`tests/test_levha.py`, `tests/test_ag.py`).
- Static results of a 3,061-element model were compared with SAP2000 26: member forces and displacements matched.
- On the same model, modal periods and base shear were reproduced with a full eigenvalue solution, and the strength checks of 151 I-section members with a separately written check using tabulated section properties.
