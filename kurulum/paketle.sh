#!/bin/sh
# Test -> kopru -> PyInstaller -> tek dosya Setup.exe
set -e; cd "$(dirname "$0")/.."
V=$(sed -n 's/__version__ = "\(.*\)"/\1/p' ferrostatik/__init__.py)
[ "$1" = --testsiz ] || python -m unittest discover -s tests
sh bridge/derle.sh
python -m PyInstaller --noconfirm --clean --log-level WARN --distpath build/dist --workpath build/is kurulum/ferrostatik.spec
CSC=/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe
echo "static class Surum { public const string No = \"$V\"; }" > build/Surum.cs
REF="/r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll"
export MSYS2_ARG_CONV_EXCL='*'
# paketsiz kucuk kaldirici, pakete konur
$CSC /nologo /codepage:65001 /optimize+ /target:winexe $REF '/win32icon:kurulum\ferrostatik.ico' '/out:build\dist\FerroStatik\Kaldir.exe' 'kurulum\Kur.cs' 'build\Surum.cs'
python -c "import shutil;shutil.make_archive('build/paket','zip','build/dist/FerroStatik')"
mkdir -p release
$CSC /nologo /codepage:65001 /optimize+ /target:winexe $REF '/win32icon:kurulum\ferrostatik.ico' '/resource:build\paket.zip,paket.zip' "/out:release\\FerroStatik_Setup_v$V.exe" 'kurulum\Kur.cs' 'build\Surum.cs'
(cd release && sha256sum "FerroStatik_Setup_v$V.exe" > SHA256SUMS.txt && cat SHA256SUMS.txt)
ls -la release; du -sh build/dist/FerroStatik
