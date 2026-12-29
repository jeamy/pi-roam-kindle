# pi-roam-kindle

**Pi Roam on a Kindle Paperwhite from 2012** (1st Paperwhite, "PW1", 5th Kindle generation, serial `B024…`, firmware 5.6.1.1).

The Kindle is too old for a modern browser: 256 MB RAM, kernel 2.6.31. So the browser runs on your computer, and the Kindle
becomes its wireless E Ink touch screen. The viewer on the Kindle is one static 58 KB C program.

> Experimental. Tested on exactly one device (PW1, Wi-Fi, 5.6.1.1). Jailbreaking and firmware changes can brick a Kindle.
> The interface is in English or German (`"lang": "en"` or `"de"`).

![Start page](docs/start.png)

## How it works

```
your computer                                      Kindle PW1
Pi Roam <- headless Chromium <- server.py  <-SSH->  viewer (framebuffer + touch)
```

- `server/server.py` drives Chromium through a DevTools pipe, converts the page to 16 grays, and sends only changed
  rectangles (zlib). It also draws the on-screen keyboard (QWERTY or QWERTZ) and the bottom bar.
- `client/viewer.c` writes them to `/dev/fb0`, triggers the E Ink update, and sends touches back. It reconnects by itself.
- Your computer opens the SSH tunnel to the Kindle. The Kindle holds no key to your computer.

## You need

- A jailbroken PW1 with KUAL, MRPI and USBNetwork, with SSH over Wi-Fi by key
- Linux x86_64 with Pi Roam, Chromium (`chromium-browser`), Python 3 with NumPy and Pillow, DejaVu fonts, OpenSSH

### Jailbreak from 5.6.1.1

No soldering needed. This is the route from the
[MobileRead thread](https://www.mobileread.com/forums/showthread.php?t=264432) (posts 1 and 39 to 41); read it first. In short, in airplane mode:

1. Downgrade to 5.3.3: copy `update_kindle_5.3.3.bin` to the root, wait 2 minutes, hold the power button **with USB still connected**.
2. Install the [K5 jailbreak 1.16.N](https://www.mobileread.com/forums/showthread.php?t=225030) through *Update Your Kindle*.
3. Install the [universal hotfix](https://github.com/KindleModding/Hotfix/releases), then open *Run Hotfix* in the library.
4. Update back to 5.6.1.1 and open *Run Hotfix* again.
5. Install KUAL, MRPI and USBNetwork. Put your public key in `usbnet/etc/authorized_keys`; set `USE_WIFI` and
   `USE_WIFI_SSHD_ONLY` to `"true"` in `usbnet/etc/config`.

## Install

```sh
git clone https://github.com/jeamy/pi-roam-kindle && cd pi-roam-kindle
mkdir -p ~/.config/pi-roam-kindle ~/.config/systemd/user
cp ssh_config.example ~/.config/pi-roam-kindle/ssh_config      # set the Kindle's address and your key
sh client/build.sh                                             # downloads Zig and zlib, checks their hashes
sh install-kindle.sh

for u in systemd/*.service; do sed "s|@REPO@|$PWD|" "$u" > ~/.config/systemd/user/$(basename "$u"); done
systemctl --user daemon-reload
systemctl --user enable --now pi-roam-kindle pi-roam-kindle-tunnel
```

On the Kindle: turn on SSH in KUAL (*USBNetwork > Toggle USBNetwork*), then *Pi Roam > Start Pi Roam*.

**Autostart:** once everything works, turn on *USBNetwork > Enable SSH at boot* and *Pi Roam > Autostart on*. The Kindle then opens
Pi Roam after every restart. *Autostart off* undoes it; so does deleting `extensions/piroam/AUTOSTART` over USB.

## Sign in

- **With a link:** run `pi-roam login --link` on the computer, then `server/open-link` and paste the link.
- **On the Kindle, optional:** if your Pi Roam is also behind Apache's form login (`mod_auth_form`), copy the `gate` part of
  `config.example.json` to `~/.config/pi-roam-kindle/config.json`. The start page then checks user and password there. Only
  users in `owners` get a new owner link. Passwords are not stored.

Other settings: `url`, `port`, `zoom` (text size), `full_every` (large updates until a full E Ink refresh), `lang`, `keyboard` (`en` or `de`,
by default as `lang`).

## Bottom bar

Keys (keyboard), Start, Back, Reload, A− / A+ (text size), Refresh (clear ghosting), Exit (back to the Kindle).
Without a connection, press the screen for 3 seconds to leave. If anything hangs, hold the power button to restart.

## Security

Whoever holds the Kindle uses your signed-in Pi Roam, including its agents. The server listens only on `127.0.0.1`, but it
has no password of its own: other users of the same computer could connect to it.

## Limits

- The screen stays on while the viewer runs, which drains the battery.
- Screen size, touch and E Ink calls are fixed to the PW1. Other models need changes in `viewer.c`.

## License

MIT. The build downloads [zlib](https://zlib.net) (zlib license) and [Zig](https://ziglang.org). The E Ink update structure
follows the kernel interface documented in [FBInk](https://github.com/NiLuJe/FBInk); the viewer uses the `fbink` tool from
USBNetwork for messages. Not affiliated with Amazon or Earendil.
