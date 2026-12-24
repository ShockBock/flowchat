import signal
import sys

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

from .app import App

GLib.set_prgname('flowchat')
signal.signal(signal.SIGINT, signal.SIG_DFL)
App(sys.argv[1] if len(sys.argv) > 1 else None)
Gtk.main()
