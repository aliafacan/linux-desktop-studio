#!/bin/bash
set -eu
runtime=$(mktemp -d)
mkdir -p "$runtime/run"
chmod 700 "$runtime/run"
export HOME="$runtime" XDG_CONFIG_HOME="$runtime/config" XDG_CACHE_HOME="$runtime/cache" XDG_DATA_HOME="$runtime/data" XDG_RUNTIME_DIR="$runtime/run" GDK_BACKEND=x11 GSETTINGS_BACKEND=memory NO_AT_BRIDGE=1
# Keep the virtual screen wider than the largest requested window.  Without
# this explicit screen, Xvfb defaults to 1280px and GTK can create a window
# larger than the root, producing a black clipped strip in captures.
exec dbus-run-session -- xvfb-run -a -s '-screen 0 2200x1300x24' "$@"
