#!/usr/bin/env python3
"""Pi Roam auf dem Kindle PW1: steuert ein unsichtbares Chromium und schickt nur geaenderte
Graustufen-Rechtecke an den Viewer. Lauscht nur auf 127.0.0.1 (der Kindle kommt per SSH-Tunnel)."""
import base64, http.cookiejar, io, json, os, queue, re, socket, struct, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.expanduser("~/.config/pi-roam-kindle/config.json")
DATA = os.path.expanduser("~/.local/share/pi-roam-kindle")
CTL = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or DATA, "pi-roam-kindle.sock")
CFG = {"url": "http://127.0.0.1:8799/", "port": 5911, "zoom": 1.5, "full_every": 10, "lang": "en", "keyboard": None, "gate": None}
GATE = {"url": "", "login": "/_roam/login", "failed": "/_roam/login.html", "check": "/_roam/resume.html",
        "user_field": "httpd_username", "password_field": "httpd_password", "owners": []}
try: CFG.update(json.load(open(CONF)))
except FileNotFoundError: pass
if CFG["gate"]: GATE.update(CFG["gate"]); GATE["url"] = GATE["url"].rstrip("/")
W, H, BAR, KB = 758, 1024, 56, 340
DE = CFG["lang"] == "de"
def T(en, de): return de if DE else en
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)
def font(n):
    return ImageFont.truetype("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf", n)

INJECT = """(()=>{ if(window.top!==window) return;
const ed=e=>{while(e&&e.shadowRoot&&e.shadowRoot.activeElement)e=e.shadowRoot.activeElement;
 if(!e)return false; if(e.isContentEditable||e.tagName==='TEXTAREA')return !e.readOnly&&!e.disabled;
 return e.tagName==='INPUT'&&!/^(button|checkbox|radio|range|submit|reset|file|color|image)$/.test(e.type)&&!e.readOnly;};
let last=null,t=0;const chk=()=>{clearTimeout(t);t=setTimeout(()=>{const v=ed(document.activeElement);if(v!==last){last=v;try{kindleKbd(v?'1':'0')}catch(e){}}},120)};
addEventListener('focusin',chk,true);addEventListener('focusout',chk,true);
const s=new CSSStyleSheet();s.replaceSync('*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important;scroll-behavior:auto!important}');
const add=()=>{try{if(!document.adoptedStyleSheets.includes(s))document.adoptedStyleSheets=[...document.adoptedStyleSheets,s]}catch(e){}};
window.__kindleReveal=()=>{let e=document.activeElement;while(e&&e.shadowRoot&&e.shadowRoot.activeElement)e=e.shadowRoot.activeElement;
 if(!e||e===document.body)return;const f=e.closest&&e.closest('form');
 if(f&&f.querySelector('input[type=password]')&&f.getBoundingClientRect().height<=innerHeight){
  const y=scrollY+f.getBoundingClientRect().top-6;const need=y+innerHeight-document.documentElement.scrollHeight;
  if(need>0)document.body.style.paddingBottom=(parseFloat(getComputedStyle(document.body).paddingBottom)+need)+'px';scrollTo(0,y);}
 else e.scrollIntoView({block:'nearest'});};
add();addEventListener('DOMContentLoaded',add);addEventListener('load',add);})()"""

class CDP:
    def __init__(self):
        r1, w1 = os.pipe(); r2, w2 = os.pipe()          # wir -> chrome (fd 3), chrome (fd 4) -> wir
        prof = f"{DATA}/chrome-profile"; os.makedirs(prof, mode=0o700, exist_ok=True)
        cmd = ["chromium-browser", "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={prof}",
               "--no-first-run", "--hide-scrollbars", "--mute-audio", "--password-store=basic",
               "--window-size=758,1024", "about:blank"]
        def fds():
            import fcntl
            a = fcntl.fcntl(r1, fcntl.F_DUPFD, 20); b = fcntl.fcntl(w2, fcntl.F_DUPFD, 20)
            os.dup2(a, 3); os.dup2(b, 4)
        self.p = subprocess.Popen(cmd, preexec_fn=fds, close_fds=False, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(r1); os.close(w2)
        self.w, self.r = w1, r2; self.n = 0; self.wait = {}; self.lock = threading.Lock(); self.on = None
        self.sid = None; self.events = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._dispatch, daemon=True).start()
    def _read(self):
        buf = bytearray()
        while True:
            d = os.read(self.r, 1 << 20)
            if not d: log("Chromium beendet"); os._exit(1)
            buf += d
            while (i := buf.find(0)) >= 0:
                m = json.loads(bytes(buf[:i])); del buf[:i + 1]
                if "id" in m:
                    q = self.wait.pop(m["id"], None)
                    if q: q.put(m)
                else: self.events.put(m)
    def _dispatch(self):
        while True:
            m = self.events.get()
            try:
                if self.on: self.on(m)
            except Exception as e: log("Ereignisfehler", repr(e))
    def send(self, method, params=None, wait=True, root=False):
        with self.lock:
            self.n += 1; i = self.n
            m = {"id": i, "method": method, "params": params or {}}
            if self.sid and not root: m["sessionId"] = self.sid
            if wait: q = self.wait[i] = queue.Queue()
            d = json.dumps(m).encode() + b"\0"
            while d: d = d[os.write(self.w, d):]
        if wait:
            r = q.get(timeout=20)
            if "error" in r: raise RuntimeError(f"{method}: {r['error']}")
            return r["result"]

QWERTZ = (CFG["keyboard"] or CFG["lang"]) == "de"
ROWS = {
 "abc": ["1234567890", "qwertzuiopü", "asdfghjklöä", ["shift", *"yxcvbnmß", "back"], ["sym", ",", "space", ".", "-", "enter", "hide"]] if QWERTZ else
        ["1234567890", "qwertyuiop", "asdfghjkl'", ["shift", *"zxcvbnm", "back"], ["sym", ",", "space", ".", "-", "enter", "hide"]],
 "sym": ["1234567890", "!\"§$%&/()=?", "@#*+~'_:;<>", ["left", *"[]{}\\|€^", "back"], ["sym", ",", "space", ".", "`", "enter", "hide"]],
}
LABEL = {"shift": "⇧", "back": "⌫", "enter": "⏎", "hide": "▼", "space": "", "left": "←"}
WIDE = {"shift": 1.4, "back": 1.6, "space": 4, "enter": 1.8, "sym": 1.5, "hide": 1.2, "left": 1.3}
BARBTN = [("kbd", T("Keys", "Tastatur")), ("start", "Start"), ("back", T("Back", "Zurück")), ("reload", T("Reload", "Neu")), ("minus", "A−"), ("plus", "A+"),
          ("refresh", T("Refresh", "Bild")), ("quit", T("Exit", "Ende"))]

def gate_ok(user, pw):
    """Prueft Benutzer und Passwort an der Apache-Anmeldung (mod_auth_form). Es zaehlt nur eine geschuetzte
    Seite, die ohne Anmeldung 401 und danach 200 liefert; alles andere gilt als abgelehnt."""
    if not user or not pw: return False
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    o.addheaders = [("User-Agent", "pi-roam-kindle"), ("Origin", GATE["url"]), ("Referer", GATE["url"] + "/")]
    def status(path, data=None):
        try:
            with o.open(GATE["url"] + path, data, timeout=15) as x: return x.status
        except urllib.error.HTTPError as e:
            if e.code >= 500: raise
            return e.code
    if status(GATE["check"]) != 401: raise RuntimeError("Pruefseite ist nicht geschuetzt")
    status(GATE["login"], urllib.parse.urlencode({GATE["user_field"]: user, GATE["password_field"]: pw}).encode())
    return status(GATE["check"]) == 200
def new_link():
    x = subprocess.run([os.path.expanduser("~/.local/bin/pi-roam"), "login", "--link"], capture_output=True, text=True,
                       timeout=40, stdin=subprocess.DEVNULL)
    m = re.search(r"https?://[^\s\x1b\"'<>]+", x.stdout + x.stderr)
    if not m: raise RuntimeError("kein Link erhalten (Code %d)" % x.returncode)
    return m[0]

class App:
    def __init__(self):
        self.zoom = float(CFG["zoom"]); self.kb = False; self.layout = "abc"; self.shift = False
        self.page = np.full((H, W), 255, np.uint8); self.sent = None
        self.client = None; self.clock = threading.RLock(); self.dirty = threading.Event(); self.full = True
        self.big = 0; self.down = None; self.lastmove = 0; self.frame = None; self.pressed = None
        self.fails = 0; self.locked = 0; self.onstart = False
        self.keys = []; self.actions = queue.Queue(); self.lastdata = None
        self.c = CDP(); self.c.on = self.event
        t = [x for x in self.c.send("Target.getTargets")["targetInfos"] if x["type"] == "page"][0]["targetId"]
        self.target = t
        self.c.sid = self.c.send("Target.attachToTarget", {"targetId": t, "flatten": True})["sessionId"]
        s = self.c.send
        s("Target.setDiscoverTargets", {"discover": True}, root=True)
        s("Page.enable"); s("Runtime.enable"); s("Runtime.addBinding", {"name": "kindleKbd"}); s("Runtime.addBinding", {"name": "kindleStart"})
        s("Page.addScriptToEvaluateOnNewDocument", {"source": INJECT})
        s("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"},
            {"name": "prefers-reduced-motion", "value": "reduce"}, {"name": "prefers-contrast", "value": "more"}]})
        s("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 1})
        s("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.metrics(); s("Page.navigate", {"url": CFG["url"]})
        self.actions.put(("cast",))
        threading.Thread(target=self.actor, daemon=True).start()
        threading.Thread(target=self.painter, daemon=True).start()
    def ph(self): return H - BAR - (KB if self.kb else 0)
    def metrics(self):
        self.c.send("Emulation.setDeviceMetricsOverride", {"width": round(W / self.zoom), "height": round(self.ph() / self.zoom),
                    "deviceScaleFactor": self.zoom, "mobile": True})
        for t in (0.3, 1.0): threading.Timer(t, self.dirty.set).start()      # nach dem Umbruch sicher neu zeichnen
    def event(self, m):
        me, p = m["method"], m.get("params", {})
        if me == "Page.screencastFrame":
            self.c.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}, wait=False)
            if p["data"] != self.lastdata: self.lastdata = p["data"]; self.dirty.set()
        elif me == "Runtime.bindingCalled" and p["name"] == "kindleKbd": self.actions.put(("kb", p["payload"] == "1"))
        elif me == "Runtime.bindingCalled" and p["name"] == "kindleStart":
            if self.onstart: self.actions.put(("form", json.loads(p["payload"])))
        elif me == "Page.loadEventFired": self.actions.put(("loaded",)); threading.Timer(2.5, lambda: self.actions.put(("signedout",))).start()
        elif me == "Page.frameNavigated" and "parentId" not in p["frame"]: self.actions.put(("kb", False)); self.actions.put(("cast",)); self.dirty.set()
        elif me == "Page.javascriptDialogOpening": self.c.send("Page.handleJavaScriptDialog", {"accept": p["type"] == "beforeunload"}, wait=False)
        elif me == "Target.targetCreated" and p["targetInfo"]["type"] == "page" and p["targetInfo"]["targetId"] != self.target:
            self.actions.put(("closetab", p["targetInfo"]["targetId"]))
    # ---- Bild
    def ui(self, img):
        d = ImageDraw.Draw(img); self.keys = []; y = H - BAR
        d.rectangle([0, y, W, H], fill=255); d.line([0, y, W, y], fill=0, width=2)
        bw = W / len(BARBTN); f = font(18)
        for i, (k, t) in enumerate(BARBTN):
            r = (int(i * bw), y + 2, int((i + 1) * bw), H); self.keys.append((r, "bar", k))
            if i: d.line([r[0], y + 10, r[0], H - 10], fill=136)
            d.text(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), t, font=f, fill=0, anchor="mm")
        if not self.kb: return
        y0 = H - BAR - KB; d.rectangle([0, y0, W, H - BAR - 1], fill=221); d.line([0, y0, W, y0], fill=0, width=2)
        rh = (KB - 8) / 5; f = font(27)
        for ri, row in enumerate(ROWS[self.layout]):
            ks = list(row); tot = sum(WIDE.get(k, 1) for k in ks); x = 3.0; u = (W - 6) / tot
            for k in ks:
                w = WIDE.get(k, 1) * u; r = (int(x + 2), int(y0 + 5 + ri * rh), int(x + w - 2), int(y0 + 1 + (ri + 1) * rh)); x += w
                t = ("ABC" if self.layout == "sym" else "?#&") if k == "sym" else LABEL.get(k, k.upper() if self.shift and k != "ß" else k)
                on = k == "shift" and self.shift
                d.rounded_rectangle(r, 5, fill=0 if on else 255, outline=0)
                d.text(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), t, font=f, fill=255 if on else 0, anchor="mm")
                self.keys.append((r, "key", k))
    LUT = np.array([int(round(min(max((v - 30) / 212, 0), 1) ** 1.25 * 15)) * 17 for v in range(256)], np.uint8)
    def compose(self):
        ph = self.ph(); img = Image.new("L", (W, H), 255); img.paste(Image.fromarray(self.page[:ph]), (0, 0))
        self.ui(img); a = np.array(img)
        if self.pressed: x0, y0, x1, y1 = self.pressed; a[y0:y1, x0:x1] = 255 - a[y0:y1, x0:x1]
        return a
    def grab(self):
        r = self.c.send("Page.captureScreenshot", {"format": "png", "optimizeForSpeed": True})
        g = np.array(Image.open(io.BytesIO(base64.b64decode(r["data"]))).convert("L"))
        p = np.full((H, W), 255, np.uint8); h, w = min(H, g.shape[0]), min(W, g.shape[1])
        p[:h, :w] = self.LUT[g[:h, :w]]; self.page = p
    def painter(self):
        while True:
            self.dirty.wait(); t0 = time.time()
            while True:                                 # auf kurze Ruhe warten, hoechstens 0,5 s
                self.dirty.clear()
                if not self.dirty.wait(0.09) or time.time() - t0 > 0.5: break
            self.dirty.clear()
            try: self.grab(); self.push()
            except Exception as e: log("Bildfehler", repr(e)); time.sleep(0.5)
    def push(self):
        with self.clock:
            a = self.compose()
            if not self.client: self.frame = a; return
            if self.sent is None or self.full:
                rects = [(0, 0, W, H)]; full = True
            else:
                full = False; diff = a != self.sent; rows = np.flatnonzero(diff.any(1)); rects = []
                if not len(rows): return
                for band in np.split(rows, np.flatnonzero(np.diff(rows) > 24) + 1):
                    y0, y1 = int(band[0]), int(band[-1]) + 1; c = np.flatnonzero(diff[y0:y1].any(0))
                    x0, x1 = int(c[0]) & ~7, min(W, (int(c[-1]) + 8) & ~7); rects.append((x0, y0, x1 - x0, y1 - y0))
                area = sum(r[2] * r[3] for r in rects) / (W * H)
                if area > 0.35: self.big += 1
                if self.big >= CFG["full_every"]: rects = [(0, 0, W, H)]; full = True
            if full: self.big = 0; self.full = False
            try:
                for x, y, w, h in rects:
                    b = a[y:y + h, x:x + w]; z = zlib.compress(b.tobytes(), 3)
                    bw = bool(((b == 0) | (b == 255)).all())
                    self.client.sendall(b"R" + struct.pack(">HHHHBBI", x, y, w, h, 1 if bw and not full else 0, int(full), len(z)) + z)
                self.sent = a
            except OSError: self.drop()
    def drop(self):
        with self.clock:
            if self.client:
                try: self.client.close()
                except OSError: pass
            self.client = None; self.sent = None; self.pressed = None
    # ---- Eingabe
    def key(self, key, code, vk, text=None):
        p = {"key": key, "code": code, "windowsVirtualKeyCode": vk}
        self.c.send("Input.dispatchKeyEvent", {**p, "type": "keyDown", **({"text": text} if text else {})}); self.c.send("Input.dispatchKeyEvent", {**p, "type": "keyUp"})
    def setkb(self, v):
        if v == self.kb: return
        self.kb = v; self.shift = False; self.layout = "abc"; self.metrics(); self.dirty.set()
        if v:
            for t in (0.15, 0.6): threading.Timer(t, lambda: self.actions.put(("reveal",))).start()
    def actor(self):
        while True:
            a = self.actions.get()
            try: self.act(*a)
            except Exception as e: log("Aktion", a[0], repr(e))
    def act(self, kind, v=None):
        if kind == "kb": self.setkb(v)
        elif kind == "cast":
            for _ in range(20):
                try:
                    try: self.c.send("Page.stopScreencast")
                    except RuntimeError: pass
                    self.c.send("Page.startScreencast", {"format": "png", "everyNthFrame": 1}); break
                except RuntimeError: time.sleep(0.25)
            self.dirty.set()
        elif kind == "closetab": self.c.send("Target.closeTarget", {"targetId": v}, root=True)
        elif kind == "form": self.form(v)
        elif kind == "reveal": self.js("window.__kindleReveal&&__kindleReveal()"); self.dirty.set()
        elif kind == "loaded":
            if GATE["url"] and not self.onstart and self.js("location.origin+location.pathname") == GATE["url"] + GATE["failed"]:
                self.js("""(()=>{const f=document.querySelector('form');if(!f||document.getElementById('kindleErr'))return;const d=document.createElement('p');
                    d.id='kindleErr';d.setAttribute('role','alert');d.textContent=%s;
                    d.style.cssText='margin:0 0 10px;padding:8px;border:3px solid #000;font-weight:bold;text-align:center';f.prepend(d);window.__kindleReveal&&__kindleReveal()})()""" % json.dumps(T("Wrong user or password.", "Benutzer oder Passwort falsch.")))
                self.dirty.set()
        elif kind == "signedout":
            if not self.onstart and self.js("(%s).some(u=>u&&location.href.startsWith(u))&&/^\\s*Signed out\\b/.test(document.body.innerText)" % json.dumps([CFG["url"], GATE["url"]])):
                self.start(T("Pi Roam itself is still signed out. Sign in here.", "Pi Roam selbst ist noch abgemeldet. Bitte hier unter „Neu anmelden“ anmelden.") if GATE["url"]
                           else T("Pi Roam is signed out. Open a sign-in link.", "Pi Roam ist abgemeldet. Bitte einen Anmeldelink öffnen."))
        elif kind == "open": self.nav(v)
        elif kind == "touch":
            ph, x, y = v; pts = [] if ph == "touchEnd" else [{"x": x / self.zoom, "y": y / self.zoom}]
            self.c.send("Input.dispatchTouchEvent", {"type": ph, "touchPoints": pts}, wait=False)
        elif kind == "bar":
            if v == "kbd": self.setkb(not self.kb)
            elif v == "start": self.start()
            elif v == "back":
                h = self.c.send("Page.getNavigationHistory"); i = h["currentIndex"]
                if i > 0 and h["entries"][i - 1]["url"].startswith("http"): self.c.send("Page.navigateToHistoryEntry", {"entryId": h["entries"][i - 1]["id"]})
            elif v == "reload":
                u = self.c.send("Page.getNavigationHistory"); u = u["entries"][u["currentIndex"]]["url"]
                self.c.send("Page.reload") if u.startswith("http") and not self.onstart else self.nav(CFG["url"])
            elif v in ("minus", "plus"):
                self.zoom = min(2.5, max(1.0, self.zoom + (0.15 if v == "plus" else -0.15))); self.metrics()
            elif v == "refresh": self.full = True
            elif v == "quit":
                with self.clock:
                    if self.client:
                        try: self.client.sendall(b"Q")
                        except OSError: pass
            self.dirty.set()
        elif kind == "key":
            if v == "shift": self.shift = not self.shift; self.push()
            elif v == "sym": self.layout = "abc" if self.layout == "sym" else "sym"; self.push()
            elif v == "hide": self.setkb(False)
            elif v == "back": self.key("Backspace", "Backspace", 8)
            elif v == "left": self.key("ArrowLeft", "ArrowLeft", 37)
            elif v == "enter": self.key("Enter", "Enter", 13, "\r")
            else:
                ch = " " if v == "space" else (v.upper() if self.shift and v != "ß" else v)
                self.c.send("Input.insertText", {"text": ch})
                if self.shift and v.isalpha() and v != "space": self.shift = False; self.push()
    def js(self, x): return self.c.send("Runtime.evaluate", {"expression": x, "returnByValue": True})["result"].get("value")
    def nav(self, u):
        self.onstart = False; r = self.c.send("Page.navigate", {"url": u})
        if r.get("errorText"): self.start(T("Page can't be reached: ", "Seite nicht erreichbar: ") + r["errorText"])
    def start(self, msg=""):
        """Oertliche Startseite. Nur sie darf Formularwuensche schicken (onstart)."""
        self.onstart = False; self.c.send("Page.navigate", {"url": "about:blank"}); time.sleep(0.4)
        f = self.c.send("Page.getFrameTree")["frameTree"]["frame"]
        if f["url"] != "about:blank": raise RuntimeError("Startseite nicht bereit")
        self.c.send("Page.setDocumentContent", {"frameId": f["id"], "html": open(f"{HERE}/start.html").read()})
        self.onstart = True; self.js("init(%s,%s,%s)" % (json.dumps(GATE["url"]), json.dumps(msg), json.dumps(DE))); self.setkb(False); self.dirty.set()
    def say(self, t): self.js("msg(%s)" % json.dumps(t)); self.dirty.set()
    def form(self, d):
        a = d.get("a")
        if a == "home": self.nav(CFG["url"])
        elif a == "gate" and GATE["url"]: self.nav(GATE["url"] + "/")
        elif a == "open":
            u = d.get("url", "").strip()
            if u and "://" not in u: u = "https://" + u
            if not re.match(r"https?://[^/\s]+", u): return self.say(T("This is not a valid address.", "Das ist keine gültige Adresse."))
            self.nav(u)
        elif a == "login" and GATE["url"]:
            if time.time() < self.locked: return self.say(T("Too many attempts. Wait a minute.", "Zu viele Versuche. Bitte eine Minute warten."))
            try: ok = gate_ok(d.get("u", "").strip(), d.get("p", ""))
            except Exception as e: log("Zugangspruefung", type(e).__name__); return self.say(T("The sign-in server can't be reached.", "Anmeldung gerade nicht erreichbar."))
            if not ok:
                self.fails += 1
                if self.fails >= 5: self.fails = 0; self.locked = time.time() + 60
                return self.say(T("Wrong user or password.", "Benutzer oder Passwort falsch."))
            self.fails = 0
            if d["u"].strip() not in GATE["owners"]: return self.say(T("Password correct, but this user may not create an owner link.", "Zugang stimmt, aber dieser Benutzer darf keinen Besitzerlink erstellen."))
            self.say(T("Password correct, creating a link ...", "Zugang stimmt, erstelle Link ..."))
            try: u = new_link()
            except Exception as e: log("Link", type(e).__name__); return self.say(T("The link could not be created.", "Link konnte nicht erstellt werden."))
            log("neuer Anmeldelink erstellt und geoeffnet"); self.nav(u)
    def touch(self, ph, x, y):
        now = time.time()
        if ph == 0:
            hit = next(((r, k, v) for r, k, v in self.keys if r[0] <= x < r[2] and r[1] <= y < r[3]), None) if y >= self.ph() else None
            if y >= self.ph():
                self.down = "ui"
                if hit: self.pressed = hit[0]; self.push(); self.actions.put((hit[1], hit[2])); self.pressed = None; self.push()
            else: self.down = "page"; self.actions.put(("touch", ("touchStart", x, y)))
        elif self.down == "page":
            if ph == 1:
                if now - self.lastmove > 0.04: self.lastmove = now; self.actions.put(("touch", ("touchMove", x, y)))
            else: self.actions.put(("touch", ("touchEnd", x, y))); self.down = None
        elif ph == 2: self.down = None
    def serve(self):
        s = socket.create_server(("127.0.0.1", CFG["port"])); log("bereit auf 127.0.0.1:%d" % CFG["port"])
        while True:
            c, _ = s.accept(); c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.drop()
            with self.clock: self.client = c; self.full = True
            log("Kindle verbunden"); self.dirty.set()
            threading.Thread(target=self.reader, args=(c,), daemon=True).start()
            threading.Thread(target=self.pinger, args=(c,), daemon=True).start()
    def pinger(self, c):
        while self.client is c:
            time.sleep(10)
            with self.clock:
                if self.client is c:
                    try: c.sendall(b"P")
                    except OSError: self.drop()
    def reader(self, c):
        f = c.makefile("rb")
        try:
            while (m := f.read(6)) and len(m) == 6:
                t, ph, x, y = struct.unpack(">cBHH", m)
                if t == b"T": self.touch(ph, min(x, W - 1), min(y, H - 1))
        except OSError: pass
        log("Kindle getrennt")
        if self.client is c: self.drop()
    def control(self):
        if os.path.exists(CTL): os.unlink(CTL)
        s = socket.socket(socket.AF_UNIX); os.umask(0o077); s.bind(CTL); s.listen()
        while True:
            c, _ = s.accept(); u = c.makefile().readline().strip()
            if u.startswith("http"): self.actions.put(("open", u)); c.sendall(b"geoeffnet\n")
            c.close()

if __name__ == "__main__":
    a = App(); threading.Thread(target=a.control, daemon=True).start(); a.serve()
