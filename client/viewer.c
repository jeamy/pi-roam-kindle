/* Viewer fuer Kindle PW1: zeigt Graustufen-Rechtecke per einkfb, schickt Beruehrungen zurueck. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <time.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include "zlib.h"
#define SW 758
#define SH 1024
#define STRIDE 768
#define FBINK "/mnt/us/usbnet/bin/fbink"
struct rect { uint32_t top, left, width, height; };
struct upd { struct rect r; uint32_t wave, mode, marker, hbw, hgray; int temp; unsigned flags;
             struct { uint32_t phys, w, h; struct rect r; } alt; };
#define SEND_UPDATE _IOW('F', 0x2E, struct upd)
struct ev { uint32_t sec, usec; uint16_t type, code; int32_t value; };
struct absi { int32_t value, min, max, fuzz, flat, res; };
#define GABS(a) _IOR('E', 0x40 + (a), struct absi)
#define GRAB _IOW('E', 0x90, int)
static uint8_t *fb; static int fbfd, in = -1, mark = 1; static volatile int stop_;
static int minx, maxx = SW, miny, maxy = SH;
static void onsig(int s) { (void)s; stop_ = 1; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void update(int x, int y, int w, int h, int bw, int full) {
    struct upd u; memset(&u, 0, sizeof u);
    u.r.left = x; u.r.top = y; u.r.width = w; u.r.height = h;
    u.wave = full ? 2 : bw ? 1 : 3; u.mode = full ? 1 : 0; u.marker = ++mark; u.hbw = 1; u.hgray = 3; u.temp = 0x1001;
    for (int i = 0; i < 40 && ioctl(fbfd, SEND_UPDATE, &u) < 0; i++) { if (i == 39) perror("update"); usleep(50000); }
}
static int rd(int s, void *p, size_t n) {
    uint8_t *b = p;
    while (n) { struct pollfd f = { s, POLLIN, 0 }; if (poll(&f, 1, 15000) <= 0) return -1;
        ssize_t r = read(s, b, n); if (r <= 0) return -1; b += r; n -= r; }
    return 0;
}
static int conn(const char *ip, int port) {
    int s = socket(AF_INET, SOCK_STREAM, 0), one = 1; struct sockaddr_in a = { 0 };
    a.sin_family = AF_INET; a.sin_port = htons(port); a.sin_addr.s_addr = inet_addr(ip);
    if (connect(s, (void *)&a, sizeof a) < 0) { close(s); return -1; }
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one); return s;
}
static void message(const char *t) {
    char c[400]; memset(fb, 255, STRIDE * SH); update(0, 0, SW, SH, 0, 1);
    snprintf(c, sizeof c, FBINK " -q -m -y 24 -S 3 '%s' >/dev/null 2>&1", t); if (system(c)) {}
    if (system(FBINK " -q -m -y 60 -S 2 '3 Sekunden druecken = beenden' >/dev/null 2>&1")) {}
}
/* liefert 1, wenn 'offline' lange gedrueckt wurde */
static int touch_in(int s) {
    static int x, y, down, sent; static double t0; static int moved;
    struct ev e[64]; ssize_t n = read(in, e, sizeof e); if (n <= 0) return 0;
    for (int i = 0; i < (int)(n / sizeof *e); i++) {
        if (e[i].type == 3) {
            if (e[i].code == 53 || e[i].code == 0) x = e[i].value, moved = 1;
            else if (e[i].code == 54 || e[i].code == 1) y = e[i].value, moved = 1;
            else if (e[i].code == 57) { if (e[i].value >= 0) { if (!down) t0 = now(); down = 1; } else down = 0; }
        } else if (e[i].type == 1 && e[i].code == 0x14a) { if (e[i].value && !down) t0 = now(); down = e[i].value; }
        else if (e[i].type == 0) {
            int ph = down ? (sent ? 1 : 0) : 2;
            if ((ph == 1 && moved) || (ph == 0) || (ph == 2 && sent)) {
                int px = (long)(x - minx) * SW / (maxx - minx + 1), py = (long)(y - miny) * SH / (maxy - miny + 1);
                if (px < 0) px = 0; if (py < 0) py = 0;
                uint8_t m[6] = { 'T', ph, px >> 8, px, py >> 8, py };
                if (s >= 0 && write(s, m, 6) != 6) {}
                if (s < 0 && ph == 2 && now() - t0 > 2.5) return 1;
            }
            sent = down; moved = 0;
        }
    }
    return 0;
}
int main(int c, char **v) {
    const char *ip = c > 1 ? v[1] : "127.0.0.1"; int port = c > 2 ? atoi(v[2]) : 5911;
    signal(SIGTERM, onsig); signal(SIGINT, onsig); signal(SIGPIPE, SIG_IGN); signal(SIGHUP, SIG_IGN);
    fbfd = open("/dev/fb0", O_RDWR); fb = mmap(0, STRIDE * SH, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    if (fb == MAP_FAILED) { perror("fb"); return 1; }
    in = open("/dev/input/event0", O_RDONLY | O_NONBLOCK); struct absi a;
    if (ioctl(in, GABS(53), &a) >= 0 && a.max > a.min) minx = a.min, maxx = a.max;
    if (ioctl(in, GABS(54), &a) >= 0 && a.max > a.min) miny = a.min, maxy = a.max;
    int g = ioctl(in, GRAB, 1); fprintf(stderr, "touch x %d-%d y %d-%d grab %d\n", minx, maxx, miny, maxy, g);
    uint8_t *raw = malloc(SW * SH), *z = malloc(SW * SH + 65536); int shown = 0;
    while (!stop_) {
        int s = conn(ip, port); char ty;
        if (s >= 0 && rd(s, &ty, 1) < 0) { close(s); s = -1; }     /* Tunnel offen, Server aber weg */
        if (s < 0) {
            if (!shown) { message("Verbinde mit Pi Roam ..."); shown = 1; }
            for (int i = 0; i < 20 && !stop_; i++) { struct pollfd f = { in, POLLIN, 0 }; if (poll(&f, 1, 100) > 0 && touch_in(-1)) stop_ = 1; }
            continue;
        }
        shown = 0; double last = now(); int have = 1;
        while (!stop_) {
            if (!have) {
                struct pollfd f[2] = { { s, POLLIN, 0 }, { in, POLLIN, 0 } }; int r = poll(f, 2, 1000);
                if (now() - last > 25) break;
                if (r <= 0) continue;
                if (f[1].revents) touch_in(s);
                if (!f[0].revents) continue;
                if (rd(s, &ty, 1) < 0) break;
            }
            have = 0; last = now();
            if (ty == 'P') continue;
            if (ty == 'Q') { stop_ = 1; break; }
            if (ty != 'R') break;
            uint8_t h[14]; if (rd(s, h, 14) < 0) break;
            int x = h[0] << 8 | h[1], y = h[2] << 8 | h[3], w = h[4] << 8 | h[5], hh = h[6] << 8 | h[7];
            uint32_t n = (uint32_t)h[10] << 24 | h[11] << 16 | h[12] << 8 | h[13]; uLongf o = (uLongf)w * hh;
            if (x + w > SW || y + hh > SH || n > SW * SH + 65536) break;
            if (rd(s, z, n) < 0 || uncompress(raw, &o, z, n) != Z_OK || o != (uLongf)w * hh) break;
            for (int i = 0; i < hh; i++) memcpy(fb + (y + i) * STRIDE + x, raw + i * w, w);
            update(x, y, w, hh, h[8], h[9]);
        }
        close(s);
    }
    ioctl(in, GRAB, 0); return 0;
}
