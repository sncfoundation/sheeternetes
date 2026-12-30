#!/bin/sh
# The LibreOffice Calc desktop of the sheeternetes-calc pod: a VNC X server, a window
# manager that keeps every window full-screen, and LibreOffice with the cluster
# workbook open and a UNO listener on 127.0.0.1, which only containers of this pod reach.
#
#   WORKBOOK_FILE   the .ods to open (default /data/cluster.ods)
#   VNC_PASSWORD    the password the browser asks for (at most 8 characters: VNC)
#   GEOMETRY        screen size (default 1600x900)
#   UNO_PORT        port of the UNO listener (default 2002)
#   DISPLAY_NUM     X display number; the VNC port is 5900 + it (default 1: port 5901)
set -eu
WORKBOOK_FILE=${WORKBOOK_FILE:-/data/cluster.ods}
GEOMETRY=${GEOMETRY:-1600x900}
UNO_PORT=${UNO_PORT:-2002}
DISPLAY_NUM=${DISPLAY_NUM:-1}
: "${VNC_PASSWORD:?VNC_PASSWORD is not set}"
export HOME="${HOME:-/tmp/home}" DISPLAY=":$DISPLAY_NUM"
mkdir -p "$HOME/.vnc" /tmp/.X11-unix 2>/dev/null || true

# A profile without first-start dialogs, tips or a recovery prompt: nobody is there to click them.
profile="$HOME/.config/libreoffice/4/user"
if [ ! -f "$profile/registrymodifications.xcu" ]; then
  mkdir -p "$profile"
  cp /opt/calc/registrymodifications.xcu "$profile/"
fi

# The pod is the only writer (one replica, Recreate): a lock file left by a killed
# LibreOffice is stale, and would open the cluster read-only.
dir=$(dirname "$WORKBOOK_FILE"); base=$(basename "$WORKBOOK_FILE")
rm -f "$dir/.~lock.$base#"

printf '%s\n' "$VNC_PASSWORD" | vncpasswd -f > "$HOME/.vnc/passwd"
chmod 600 "$HOME/.vnc/passwd"
Xvnc "$DISPLAY" -geometry "$GEOMETRY" -depth 24 -rfbport $((5900 + DISPLAY_NUM)) -localhost=1 \
  -SecurityTypes VncAuth -PasswordFile "$HOME/.vnc/passwd" -AlwaysShared -AcceptSetDesktopSize=1 &
xvnc=$!
for _ in $(seq 50); do [ -S "/tmp/.X11-unix/X$DISPLAY_NUM" ] && break; sleep 0.2; done
matchbox-window-manager -use_titlebar no &

# LibreOffice is the main process: if it exits, the container restarts.
trap 'kill $xvnc 2>/dev/null' EXIT
soffice --calc --norestore --nologo --nodefault \
  "--accept=socket,host=127.0.0.1,port=$UNO_PORT;urp;StarOffice.ComponentContext" \
  "$WORKBOOK_FILE"
