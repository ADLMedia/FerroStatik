# Third-Party Licenses & Notices

FerroStatik is licensed under the **MIT License** (see [LICENSE](../LICENSE)). The Windows distribution bundles or interfaces with:

| Component | License | Usage | Source |
| :--- | :--- | :--- | :--- |
| **PySide6 / Qt for Python** | LGPL-3.0 | User interface and 3D view, dynamically linked | https://wiki.qt.io/Qt_for_Python |
| **NumPy** | BSD-3-Clause | Numerical arrays | https://numpy.org/ |
| **SciPy** | BSD-3-Clause | Sparse solver and eigenvalues | https://scipy.org/ |
| **OpenBLAS** (in NumPy and SciPy) | BSD-3-Clause | Linear algebra | https://www.openblas.net/ |
| **PyInstaller** | GPL-2.0 with Bootloader Exception | Packaging | https://pyinstaller.org/ |
| **Python** | PSF License 2.0 | Runtime | https://www.python.org/ |
| **Tekla Structures Open API** | Proprietary (Trimble) | **Not bundled.** Loaded from the user's own Tekla installation | https://developer.tekla.com/ |

## LGPL-3.0 notice
PySide6 and Qt are shipped as separate shared libraries in `_internal/PySide6/` and can be replaced by the user. The complete FerroStatik source code is available in this repository.

Tekla Structures is a trademark of Trimble; SAP2000 is a trademark of Computers and Structures, Inc. FerroStatik is not affiliated with either company.
