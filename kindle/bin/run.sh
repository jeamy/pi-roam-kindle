#!/bin/sh
# Oberflaeche anhalten, Viewer zeigen, danach alles wiederherstellen.
trap "" TERM HUP
PATH=/sbin:/usr/sbin:/bin:/usr/bin; export PATH
D=/mnt/us/extensions/piroam/bin; P=/tmp/piroam.pid
if [ -f $P ] && kill -0 "$(cat $P)" 2>/dev/null; then echo "laeuft schon"; exit 0; fi
echo $$ > $P
lipc-set-prop com.lab126.powerd preventScreenSaver 1
stop lab126_gui
sleep 2
cp $D/viewer /tmp/piroam-viewer && chmod 755 /tmp/piroam-viewer
/tmp/piroam-viewer 127.0.0.1 5911
echo "viewer ende: $?"
lipc-set-prop com.lab126.powerd preventScreenSaver 0
start lab126_gui
rm -f $P
