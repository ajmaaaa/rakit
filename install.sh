#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
app="$HOME/.local/share/rakit"
bin="$HOME/.local/bin"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
icons="$data/icons/hicolor/scalable/apps"
launchers="$data/applications"
for cmd in desktop-file-install uv jpegtran qpdf; do
    command -v "$cmd" >/dev/null || { echo "Pasang $cmd terlebih dahulu." >&2; exit 1; }
done
/usr/bin/python3 -EB - <<'PY'
import sys, gi
if sys.version_info < (3, 11):
    sys.exit('Gunakan Python 3.11 atau lebih baru.')
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Gtk, Adw
if Gtk.get_minor_version() < 16 or Adw.get_minor_version() < 6:
    sys.exit('Gunakan GTK 4.16+ dan libadwaita 1.6+.')
PY
mkdir -p "$app/bin" "$bin" "$icons" "$launchers"
for command in rakit susun-pdf; do
    module=rakit
    if [[ $command == susun-pdf ]]; then module=editor; fi
    if [[ -e $bin/$command || -L $bin/$command ]]; then
        if [[ $(readlink -f "$bin/$command") != "$app/$module.py" ]] && ! cmp -s "$bin/$command" "src/$module.py"; then
            echo "Tidak menimpa perintah lain: $bin/$command" >&2
            exit 1
        fi
    fi
done
if [[ ! -x $app/bin/oxipng ]]; then
    if command -v oxipng >/dev/null; then
        ln -s "$(command -v oxipng)" "$app/bin/oxipng"
    elif command -v cargo >/dev/null; then
        cargo install --locked --root "$app" --version 10.2.1 oxipng
    else
        echo 'Pasang oxipng atau cargo terlebih dahulu.' >&2
        exit 1
    fi
fi
if ! (cd "$app" && /usr/bin/python3 -EB -c 'import PIL, pymupdf; assert tuple(map(int, PIL.__version__.split(".")[:2])) >= (12,0) and tuple(map(int, pymupdf.__version__.split(".")[:2])) >= (1,27)') 2>/dev/null; then
    uv pip install --python /usr/bin/python3 --target "$app" 'Pillow>=12,<13' 'PyMuPDF>=1.27,<2'
fi
uv pip install --python /usr/bin/python3 --target "$app/mcp-deps" 'mcp==1.30.0'
install -m 644 src/*.py "$app/"
chmod 755 "$app/"{editor,rakit}.py
ln -sfn "$app/rakit.py" "$bin/rakit"
ln -sfn "$app/editor.py" "$bin/susun-pdf"
install -m 644 assets/*.svg "$icons/"
desktop-file-install --dir="$launchers" --set-key=Exec --set-value="\"$bin/rakit\" gui %F" assets/id.local.Rakit.desktop
desktop-file-install --dir="$launchers" --set-key=Exec --set-value="\"$bin/susun-pdf\" %F" assets/id.local.SusunPDF.desktop
touch "$data/icons/hicolor"
mkdir -p -m 700 "$HOME/Documents/Rakit" "$HOME/Documents/Rakit/"{Masukan,Hasil,Ekspor}
if [[ ! -x $bin/wps-to-pdf ]]; then
    echo 'Office ke PDF memerlukan WPS dan ~/.local/bin/wps-to-pdf. Menu lain dapat digunakan.' >&2
fi
printf 'Buka Rakit Berkas dari menu aplikasi atau jalankan %s/rakit\n' "$bin"
