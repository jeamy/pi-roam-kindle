#!/bin/sh
# Startet den Viewer losgeloest von der Kindle-Oberflaeche.
D=/mnt/us/extensions/piroam/bin
setsid /bin/sh $D/run.sh >/tmp/piroam.log 2>&1 </dev/null &
