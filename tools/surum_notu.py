"""Surum sayfasinin metnini docs/CHANGELOG.md'den ve uretilen kurulum dosyasindan hazirlar."""
import hashlib
import re
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
from ferrostatik import __version__ as V  # noqa: E402

ad = f"FerroStatik_Setup_v{V}.exe"
b = (KOK / "release" / ad).read_bytes()
m = re.search(rf"(?ms)^## \[{re.escape(V)}\][^\n]*\n(.*?)(?=^## \[|\Z)", (KOK / "docs" / "CHANGELOG.md").read_text(encoding="utf-8"))
if not m:
    sys.exit(f"CHANGELOG.md icinde {V} yok")
sys.stdout.reconfigure(encoding="utf-8")
print(f"""# FerroStatik v{V}

Windows 10/11 x64 için Python gerektirmeyen tek dosya kurulum paketi (`{ad}`).

---

{m[1].strip()}

---

## Dosya Doğrulama (SHA-256)

| Dosya | Boyut | SHA-256 |
| --- | ---: | --- |
| `{ad}` | {len(b) / 2**20:.2f} MB | `{hashlib.sha256(b).hexdigest().upper()}` |

Tam değişiklik geçmişi: [docs/CHANGELOG.md](https://github.com/ADLMedia/FerroStatik/blob/main/docs/CHANGELOG.md)""")
