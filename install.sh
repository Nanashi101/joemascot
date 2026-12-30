#!/bin/bash
# Installs Joe on macOS (M chip) or Ubuntu/Debian, or updates him. Paste this in a terminal:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/Nanashi101/joemascot/stable/install.sh)"
# Your chats, notes and settings are kept somewhere else, so an update doesn't touch them.
set -euo pipefail
home="${JOE_HOME:-$HOME/joemascot}"
if [ "$(uname)" = Darwin ]; then
  if [ "$(uname -m)" != arm64 ]; then
    echo "Sorry, Joe needs a Mac with an M chip. The parts he is built on are no longer made for Intel Macs."; exit 1
  fi
  if [ ! -x /opt/homebrew/bin/brew ]; then
    echo "Joe needs Homebrew first. Install it from https://brew.sh and then run this again."; exit 1
  fi
  export PATH="/opt/homebrew/bin:$PATH"
  echo "Installing what Joe is built on. This can take a few minutes..."
  brew install --quiet git gtk+3 pygobject3 py3cairo gstreamer enchant adwaita-icon-theme poppler tesseract
  python=/opt/homebrew/bin/python3
else
  sudo apt-get install -y git curl python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-atspi-2.0 gir1.2-gstreamer-1.0 \
    gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-good gstreamer1.0-pulseaudio libenchant-2-2 hunspell-en-us poppler-utils \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara
  python=/usr/bin/python3
fi
from="${JOE_FROM:-origin/stable}"  # the newest version that passed its tests on all three systems
if [ -d "$home/.git" ]; then git -C "$home" fetch --quiet origin; git -C "$home" merge --ff-only "$from"
elif [ -e "$home" ]; then echo "There is already something else in $home. Move it, and run this again."; exit 1
else git clone --quiet https://github.com/Nanashi101/joemascot.git "$home"; git -C "$home" reset --quiet --hard "$from"; fi
cd "$home"
"$python" -c 'import gi, cairo; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk'
[ -f "$HOME/.config/joemascot/me.json" ] || "$python" welcome.py ${JOE_ANSWERS:-}
"$python" brain.py ${JOE_BRAIN:-} || true
"$python" scan.py || true
"$python" launcher.py
echo; echo "Done. Open Joe from your apps. If something is wrong, run: $python $home/check.py"
