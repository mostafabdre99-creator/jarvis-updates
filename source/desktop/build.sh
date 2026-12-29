#!/usr/bin/env bash
# يبني مثبّت Windows من Linux (يلزم nsis وnode وresedit).
# الاستخدام: desktop/build.sh <electron-win32-x64.zip> <python-windows-dir> <مجلد عمل جديد> <out.exe>
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$(realpath -m "$3")/Jarvis"; OUT="$(realpath -m "$4")"
python3 "$ROOT/desktop/assemble.py" "$1" "$2" "$APP"
node "$ROOT/desktop/brand.mjs" "$APP/Jarvis.exe" "$ROOT/desktop/icon.ico"
cd "$ROOT/desktop"
makensis -V2 -INPUTCHARSET UTF8 "-DSRC=$APP" "-DOUT=$OUT" installer.nsi
ls -la "$OUT"
