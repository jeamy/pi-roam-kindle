#!/bin/sh
# Copies the extension to the Kindle over SSH. Host "kindle" comes from ~/.config/pi-roam-kindle/ssh_config.
set -eu
cd "$(dirname "$0")"; C=${XDG_CONFIG_HOME:-$HOME/.config}/pi-roam-kindle/ssh_config
[ -f kindle/bin/viewer ] || sh client/build.sh
ssh -F "$C" kindle 'mkdir -p /mnt/us/extensions/piroam/bin'
tar cf - -C kindle . | ssh -F "$C" kindle 'tar xf - -C /mnt/us/extensions/piroam'
echo "Installed. On the Kindle: KUAL > Pi Roam > Pi Roam starten"
