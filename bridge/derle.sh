#!/bin/sh
# Kopruyu her Tekla surumu icin derler (kurulu olanlar)
cd "$(dirname "$0")"; CSC=/c/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe; T='C:\Program Files\Tekla Structures'
N=$(find /c/Windows/Microsoft.NET/assembly/GAC_MSIL/netstandard -name netstandard.dll 2>/dev/null | head -1)
for v in 2026.0 2025.0 2023.0 19.0; do
  B="$T\\$v\\bin"; [ $v = 19.0 ] && B="$T\\$v\\nt\\bin\\plugins"; S="$B"; [ -f "$(cygpath -u "$B")/Net48Runtime/Tekla.Structures.dll" ] && S="$B\\Net48Runtime"
  [ -f "$(cygpath -u "$B")/Tekla.Structures.Model.dll" ] || { echo "$v: kurulu degil, atlandi"; continue; }
  D=''; R="/r:$(cygpath -w "$N")"; [ $v = 19.0 ] && { D='/define:TEKLA_19'; R='/nologo'; }
  mkdir -p bin/$v; MSYS2_ARG_CONV_EXCL='*' $CSC /nologo /optimize+ /nowarn:1701,1702 /platform:x64 $D "/out:bin\\$v\\StatikBridge.exe" "/r:$S\\Tekla.Structures.dll" "/r:$B\\Tekla.Structures.Model.dll" "$R" StatikBridge.cs && echo "$v: tamam"
done
