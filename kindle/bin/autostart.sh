#!/bin/sh
# autostart.sh on|off: installs or removes the upstart job. The job does nothing without the flag file.
PATH=/sbin:/usr/sbin:/bin:/usr/bin; export PATH
D=/mnt/us/extensions/piroam
mntroot rw || exit 1
if [ "$1" = on ]; then
  cp $D/piroam.conf /etc/upstart/piroam.conf && chmod 644 /etc/upstart/piroam.conf && touch $D/AUTOSTART /tmp/piroam.booted
else
  rm -f $D/AUTOSTART /etc/upstart/piroam.conf
fi
mntroot ro
