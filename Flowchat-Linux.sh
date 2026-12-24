#!/bin/sh
# File paths given on the command line stay relative to where you are.
here=$(dirname "$(readlink -f "$0")")
python=/usr/bin/python3                 # the system one: GTK is installed for it, not for others
[ -x "$python" ] || python=python3

if ! "$python" -c "import cairo, gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>/dev/null; then
    text='Flowchat needs Python 3 and GTK 3. The README lists what to install.
Mint, Ubuntu, Debian: sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0'
    echo "$text" >&2
    [ -t 2 ] || zenity --error --text="$text" 2>/dev/null || xmessage "$text" 2>/dev/null
    exit 1
fi
PYTHONPATH="$here" exec "$python" -m flowchat "$@"
