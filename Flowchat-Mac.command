#!/bin/sh
# File paths given on the command line stay relative to where you are.
here=$(cd "$(dirname "$0")" && pwd)

# Homebrew's Python: Apple Silicon, then Intel, then whatever is on the PATH.
for python in /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if "$python" -c "import cairo, gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>/dev/null; then
        PYTHONPATH="$here" exec "$python" -m flowchat "$@"
    fi
done
echo 'Flowchat needs Python 3 and GTK 3.'
echo '1. Install Homebrew from https://brew.sh'
echo '2. Run: brew install python pygobject3 gtk+3'
exit 1
