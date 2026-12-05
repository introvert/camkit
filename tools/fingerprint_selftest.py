#!/usr/bin/env python3
"""camkit fingerprint self-test.

Launches the built Playwright.app headless on a local page that collects the
surfaces a fingerprinting script reads, then checks the persona's promises:

  * the same seed gives the same fingerprint in two separate launches
  * a different seed changes the per-site noise (canvas, audio)
  * the persona claims Safari (UA, vendor, webdriver, WebGL strings)
  * --fingerprint-timezone / --fingerprint-languages / --fingerprint-screen reach the page
  * a persona's canvas/audio differ from a stock (no persona) launch
  * WebRTC never shows a raw local address; server-reflexive candidates show
    --fingerprint-webrtc-ip, and --fingerprint-webrtc=block sends no STUN at all
    (a local STUN server plays the public network and reports 203.0.113.7)
  * the other surfaces a fingerprinting script reads match a real Safari on a Mac

Usage: tools/fingerprint_selftest.py [--app PATH] [--json OUT] [--keep-going]
"""

import argparse
import http.server
import json
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_RELEASE = os.path.join(ROOT, "build", "WebKit", "WebKitBuild", "Release")

PAGE = r"""<!doctype html><meta charset="utf-8"><title>camkit selftest</title>
<body><script>
async function sha(text) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(d)).map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 16);
}
function canvasData() {
  const c = document.createElement('canvas'); c.width = 240; c.height = 60;
  const x = c.getContext('2d');
  x.textBaseline = 'top'; x.font = '16px Arial'; x.fillStyle = '#f60'; x.fillRect(100, 1, 62, 20);
  x.fillStyle = '#069'; x.fillText('camkit \u{1F98A} fingerprint', 2, 15);
  x.fillStyle = 'rgba(102, 204, 0, 0.7)'; x.fillText('camkit \u{1F98A} fingerprint', 4, 17);
  x.beginPath(); x.arc(50, 30, 20, 0, Math.PI * 2); x.stroke();
  return c.toDataURL();
}
async function audioData() {
  try {
    const ctx = new OfflineAudioContext(1, 44100, 44100);
    const osc = ctx.createOscillator(); osc.type = 'triangle'; osc.frequency.value = 10000;
    const comp = ctx.createDynamicsCompressor();
    osc.connect(comp); comp.connect(ctx.destination); osc.start(0);
    const buf = await ctx.startRendering();
    const data = buf.getChannelData(0);
    let sum = 0; for (let i = 4500; i < 5000; i++) sum += Math.abs(data[i]);
    return sum.toString();
  } catch (e) { return 'error:' + e; }
}
function webgl() {
  try {
    const gl = document.createElement('canvas').getContext('webgl');
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    return { vendor: gl.getParameter(ext.UNMASKED_VENDOR_WEBGL), renderer: gl.getParameter(ext.UNMASKED_RENDERER_WEBGL),
             maxTexture: gl.getParameter(gl.MAX_TEXTURE_SIZE) };
  } catch (e) { return { error: String(e) }; }
}
function fontWidths() {
  const c = document.createElement('canvas').getContext('2d'); const out = {};
  for (const f of ['monospace', 'Arial', 'Helvetica Neue', 'Menlo', 'Fira Code', 'JetBrains Mono', 'Roboto', 'Source Code Pro', 'Inter']) {
    c.font = `20px "${f}", monospace`; out[f] = c.measureText('mmmmmmmmmmlli0O').width;
  }
  return out;
}
async function rtc() {
  if (typeof RTCPeerConnection !== 'function') return { error: 'no RTCPeerConnection' };
  try {
    const pc = new RTCPeerConnection({ iceServers: STUN ? [{ urls: STUN }] : [] });
    const candidates = [];
    pc.onicecandidate = e => { if (e.candidate && e.candidate.candidate) candidates.push(e.candidate.candidate); };
    pc.createDataChannel('camkit');
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise(r => {
      pc.onicegatheringstatechange = () => { if (pc.iceGatheringState === 'complete') r(); };
      setTimeout(r, 6000);
    });
    const stats = [];
    (await pc.getStats()).forEach(s => { if (s.type === 'local-candidate') stats.push({ type: s.candidateType, address: s.address ?? null }); });
    const sdp = pc.localDescription.sdp.split('\n').filter(l => l.startsWith('a=candidate')).map(l => l.trim());
    pc.close();
    return { candidates, sdp, stats };
  } catch (e) { return { error: String(e) }; }
}
function media(q) { return matchMedia(q).matches; }
async function surfaces() {
  const voices = typeof speechSynthesis !== 'undefined' ? speechSynthesis.getVoices().length : -1;
  let devices = null;
  try { devices = (await navigator.mediaDevices.enumerateDevices()).map(d => [d.kind, d.label]); } catch (e) { devices = 'error:' + e; }
  let notifications = null;
  try { notifications = (await navigator.permissions.query({ name: 'notifications' })).state; } catch (e) { notifications = 'error'; }
  return {
    plugins: Array.from(navigator.plugins).map(p => p.name), mimeTypes: navigator.mimeTypes.length,
    pdfViewerEnabled: navigator.pdfViewerEnabled, cookieEnabled: navigator.cookieEnabled, doNotTrack: navigator.doNotTrack,
    deviceMemory: 'deviceMemory' in navigator, connection: 'connection' in navigator, userAgentData: 'userAgentData' in navigator,
    getBattery: 'getBattery' in navigator, appVersion: navigator.appVersion, product: navigator.product, productSub: navigator.productSub,
    oscpu: 'oscpu' in navigator, buildID: 'buildID' in navigator, windowChrome: 'chrome' in window,
    voices, devices, notifications, notificationPermission: typeof Notification !== 'undefined' ? Notification.permission : null,
    applePay: typeof ApplePaySession, gpu: 'gpu' in navigator,
    touch: { ontouchstart: 'ontouchstart' in window, TouchEvent: typeof TouchEvent, Touch: typeof Touch },
    media: { dark: media('(prefers-color-scheme: dark)'), p3: media('(color-gamut: p3)'), hdr: media('(dynamic-range: high)'),
             finePointer: media('(pointer: fine)'), hover: media('(hover: hover)'), reducedMotion: media('(prefers-reduced-motion: reduce)'),
             invertedColors: media('(inverted-colors: inverted)'), forcedColors: media('(forced-colors: active)') },
    intl: { numbering: Intl.NumberFormat().resolvedOptions().numberingSystem, calendar: Intl.DateTimeFormat().resolvedOptions().calendar,
            hourCycle: Intl.DateTimeFormat(undefined, { hour: 'numeric' }).resolvedOptions().hourCycle ?? null },
    math: [Math.tan(-1e300), Math.acosh(1e300), Math.expm1(1), Math.sinh(1)].map(String),
    errorStack: (() => { try { null.x; } catch (e) { return e.message; } })(),
    nativeToString: Object.getOwnPropertyDescriptor(Navigator.prototype, 'userAgent').get.toString(),
    globals: Object.getOwnPropertyNames(window).filter(n => /playwright|__pw|webdriver|selenium|domAutomation|callPhantom|_phantom/i.test(n)),
  };
}
async function workerConcurrency() {
  const src = 'postMessage([navigator.hardwareConcurrency, navigator.userAgent])';
  const w = new Worker(URL.createObjectURL(new Blob([src])));
  return await new Promise(r => { w.onmessage = e => r(e.data); setTimeout(() => r(null), 3000); });
}
const STUN = %STUN%;
(async () => {
  const canvas = canvasData();
  const r = {
    userAgent: navigator.userAgent, platform: navigator.platform, vendor: navigator.vendor,
    languages: navigator.languages, language: navigator.language, webdriver: navigator.webdriver,
    hardwareConcurrency: navigator.hardwareConcurrency, maxTouchPoints: navigator.maxTouchPoints,
    screen: { width: screen.width, height: screen.height, availWidth: screen.availWidth, availHeight: screen.availHeight,
              availTop: screen.availTop, availLeft: screen.availLeft, colorDepth: screen.colorDepth },
    window: { innerWidth, innerHeight, outerWidth, outerHeight, screenX, screenY, devicePixelRatio },
    mediaDeviceWidth: matchMedia(`(device-width: ${screen.width}px)`).matches,
    timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone, tzOffset: new Date(2026, 0, 1).getTimezoneOffset(),
    locale: Intl.DateTimeFormat().resolvedOptions().locale,
    canvas: await sha(canvas), canvasAgain: await sha(canvasData()),
    audio: await audioData(), audioAgain: await audioData(), webgl: webgl(), fonts: fontWidths(), worker: await workerConcurrency(),
    rtc: await rtc(), surfaces: await surfaces(),
  };
  await fetch('/result', { method: 'POST', body: JSON.stringify(r) });
  document.body.textContent = 'done';
})();
</script>"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


FAKE_PUBLIC_IP = "203.0.113.7"   # TEST-NET-3: what the STUN server says the public address is
PERSONA_IP = "198.51.100.23"     # TEST-NET-2: the persona's --fingerprint-webrtc-ip


def lan_address():
    """The address of the default route's interface (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class StunServer:
    """Answers STUN binding requests with FAKE_PUBLIC_IP as the mapped address."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", 0))
        self.port = self.sock.getsockname()[1]
        self.requests = 0
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        import struct
        cookie = 0x2112A442
        while True:
            try:
                data, addr = self.sock.recvfrom(2048)
            except OSError:
                return
            if len(data) < 20 or struct.unpack("!H", data[:2])[0] != 0x0001:
                continue
            self.requests += 1
            txid = data[8:20]
            ip = struct.unpack("!I", socket.inet_aton(FAKE_PUBLIC_IP))[0] ^ cookie
            attr = struct.pack("!HHBBHI", 0x0020, 8, 0, 1, addr[1] ^ (cookie >> 16), ip)
            self.sock.sendto(struct.pack("!HHI", 0x0101, len(attr), cookie) + txid + attr, addr)

    def close(self):
        self.sock.close()


def collect(release, flags, timeout=90):
    results = queue.Queue()
    stun = StunServer()
    page = PAGE.replace("%STUN%", json.dumps(f"stun:{lan_address()}:{stun.port}"))

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode())

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            results.put((json.loads(body), self.headers.get("Accept-Language"), self.headers.get("User-Agent")))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    profile = tempfile.mkdtemp(prefix="camkit-selftest-")
    env = dict(os.environ, DYLD_FRAMEWORK_PATH=release, DYLD_LIBRARY_PATH=release)
    app = os.path.join(release, "Playwright.app", "Contents", "MacOS", "Playwright")
    cmd = [app, "--headless", f"--user-data-dir={profile}", *flags, f"http://127.0.0.1:{port}/"]
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        data, accept_language, ua_header = results.get(timeout=timeout)
        data["httpAcceptLanguage"] = accept_language
        data["httpUserAgent"] = ua_header
        data["stunRequests"] = stun.requests
        return data
    except queue.Empty:
        proc.kill()
        err = proc.stderr.read().decode(errors="replace")[-2000:]
        raise RuntimeError(f"no result within {timeout}s from {' '.join(flags) or 'stock'}\n{err}")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
        server.shutdown()
        stun.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--release", default=DEFAULT_RELEASE, help="WebKitBuild/Release directory")
    ap.add_argument("--json", help="write every collected fingerprint here")
    args = ap.parse_args()

    runs = {
        "stock": [],
        "alpha": ["--fingerprint=alpha"],
        "alpha-again": ["--fingerprint=alpha"],
        "beta": ["--fingerprint=beta"],
        "explicit": ["--fingerprint=alpha", "--fingerprint-timezone=Asia/Tokyo", "--fingerprint-languages=ja-JP,ja,en-US",
                     "--fingerprint-afp=0", "--fingerprint-screen=1512x982", "--fingerprint-safari-version=27.2",
                     f"--fingerprint-webrtc-ip={PERSONA_IP}"],
        "block": ["--fingerprint=alpha", "--fingerprint-webrtc=block"],
    }
    fp = {}
    for name, flags in runs.items():
        print(f"collecting {name:12s} {' '.join(flags)}", flush=True)
        fp[name] = collect(args.release, flags)
    if args.json:
        with open(args.json, "w") as f:
            json.dump(fp, f, indent=2)

    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    a, a2, b, s, e = fp["alpha"], fp["alpha-again"], fp["beta"], fp["stock"], fp["explicit"]
    stable = ["userAgent", "screen", "canvas", "fonts", "languages", "timeZone"]
    check("same seed, same fingerprint across launches", all(a[k] == a2[k] for k in stable),
          {k: (a[k], a2[k]) for k in stable if a[k] != a2[k]})
    check("canvas readback stable within a page", a["canvas"] == a["canvasAgain"], (a["canvas"], a["canvasAgain"]))
    check("different seed, different canvas noise", a["canvas"] != b["canvas"], (a["canvas"], b["canvas"]))
    # Safari AFP draws fresh audio noise per render (std::random_device), so audio is
    # checked for being noised, not for being stable.
    check("audio is noised (differs from stock)", a["audio"] != s["audio"], (a["audio"], s["audio"]))
    check("audio noise changes per render, as Safari AFP", a["audio"] != a["audioAgain"], (a["audio"], a["audioAgain"]))
    check("stock audio is stable per render", s["audio"] == s["audioAgain"], (s["audio"], s["audioAgain"]))
    check("persona canvas differs from stock", a["canvas"] != s["canvas"], (a["canvas"], s["canvas"]))
    check("UA claims Safari", "Version/27.1 Safari/605.1.15" in a["userAgent"] and "Macintosh" in a["userAgent"], a["userAgent"])
    check("UA header matches navigator.userAgent", a["httpUserAgent"] == a["userAgent"], (a["httpUserAgent"], a["userAgent"]))
    check("worker UA matches page UA", a["worker"] and a["worker"][1] == a["userAgent"], a["worker"])
    check("navigator.vendor is Apple", a["vendor"] == "Apple Computer, Inc.", a["vendor"])
    check("navigator.platform is MacIntel", a["platform"] == "MacIntel", a["platform"])
    check("navigator.webdriver is false", a["webdriver"] is False, a["webdriver"])
    check("WebGL reports Apple GPU", a["webgl"].get("renderer") == "Apple GPU" and a["webgl"].get("vendor") == "Apple Inc.", a["webgl"])
    check("hardwareConcurrency is Safari's 4 or 8", a["hardwareConcurrency"] in (4, 8), a["hardwareConcurrency"])
    check("AFP: screen is the viewport", a["screen"]["width"] == a["window"]["innerWidth"], (a["screen"], a["window"]))
    check("no user-installed fonts", all(a["fonts"][f] == a["fonts"]["monospace"] for f in ("Fira Code", "JetBrains Mono", "Roboto", "Source Code Pro", "Inter")), a["fonts"])
    check("explicit screen reaches the page", e["screen"]["width"] == 1512 and e["screen"]["height"] == 982 and e["mediaDeviceWidth"], e["screen"])
    check("avail screen sits under the menu bar", e["screen"]["availTop"] > 0 and e["screen"]["availHeight"] < 982, e["screen"])
    check("window fits inside the screen", 0 <= e["window"]["screenX"] <= e["screen"]["width"], e["window"])
    check("timezone flag", e["timeZone"] == "Asia/Tokyo" and e["tzOffset"] == -540, (e["timeZone"], e["tzOffset"]))
    check("languages flag (Safari reports one language)", e["language"].startswith("ja") and len(e["languages"]) == 1, e["languages"])
    check("Accept-Language starts with navigator.language", (e["httpAcceptLanguage"] or "").split(",")[0] == e["language"], (e["httpAcceptLanguage"], e["language"]))
    check("stock Accept-Language untouched by camkit", s["httpAcceptLanguage"] is not None, s["httpAcceptLanguage"])
    check("Safari version flag", "Version/27.2 Safari" in e["userAgent"], e["userAgent"])

    # Window chrome: Safari's AFP reports outer == inner; a normal Safari window has a toolbar.
    check("AFP: outerHeight == innerHeight, as Safari AFP", a["window"]["outerHeight"] == a["window"]["innerHeight"], a["window"])
    check("AFP off: outerHeight includes the toolbar (80 px)", e["window"]["outerHeight"] == e["window"]["innerHeight"] + 80, e["window"])
    check("AFP off: window sits inside the available screen",
          e["screen"]["availTop"] <= e["window"]["screenY"] <= e["screen"]["availTop"] + e["screen"]["availHeight"] - e["window"]["outerHeight"], (e["screen"], e["window"]))

    # WebRTC.
    def cand(c):
        t = c.replace("a=", "", 1).split()
        typ = t[t.index("typ") + 1] if "typ" in t else "?"
        extra = dict(zip(t[t.index("typ") + 2::2], t[t.index("typ") + 3::2])) if "typ" in t else {}
        return typ, t[4] if len(t) > 4 else "", extra.get("raddr")

    def rtc(run):
        r = fp[run]["rtc"]
        return [cand(c) for c in r.get("candidates", [])], [cand(c) for c in r.get("sdp", [])], r.get("stats", []), r

    for run in ("stock", "alpha", "explicit", "block"):
        cands, _, _, raw = rtc(run)
        check(f"WebRTC [{run}]: host candidates are mDNS only", cands and all(addr.endswith(".local") for typ, addr, _ in cands if typ == "host"), raw)
    sc, _, _, sraw = rtc("stock")
    check("WebRTC: the test STUN server is reachable (stock shows the fake public IP)", any(t == "srflx" and a_ == FAKE_PUBLIC_IP for t, a_, _ in sc), sraw)
    ac, asdp, _, araw = rtc("alpha")
    check("WebRTC default persona: srflx shows the network's public IP, base address hidden",
          any(t == "srflx" and a_ == FAKE_PUBLIC_IP for t, a_, _ in ac) and all(r in (None, "0.0.0.0") or r.endswith(".local") for t, _, r in ac if t != "host"), araw)
    ec, esdp, estats, eraw = rtc("explicit")
    srflx = [a_ for t, a_, _ in ec if t == "srflx"]
    check("WebRTC webrtc-ip: srflx candidates show the persona IP", srflx and all(x == PERSONA_IP for x in srflx), eraw)
    check("WebRTC webrtc-ip: local description agrees", all(a_ == PERSONA_IP for t, a_, _ in esdp if t == "srflx") and any(t == "srflx" for t, _, _ in esdp), eraw)
    check("WebRTC webrtc-ip: getStats agrees", all(s_["address"] in (None, PERSONA_IP) for s_ in estats if s_["type"] == "srflx")
          and any(s_["type"] == "srflx" and s_["address"] == PERSONA_IP for s_ in estats), estats)
    check("WebRTC webrtc-ip: the real public IP appears nowhere", FAKE_PUBLIC_IP not in json.dumps(eraw), eraw)
    bc, _, _, braw = rtc("block")
    check("WebRTC block: no STUN request leaves the browser", fp["block"]["stunRequests"] == 0, fp["block"]["stunRequests"])
    check("WebRTC block: only host candidates", bc and all(t == "host" for t, _, _ in bc), braw)

    # Everything else a fingerprinting script reads: a Safari 26/27 on a Mac.
    su = a["surfaces"]
    check("plugins: Safari's PDF viewer entries", su["pdfViewerEnabled"] is True and len(su["plugins"]) == 5, su["plugins"])
    check("no Chromium/Firefox-only navigator APIs",
          not any(su[k] for k in ("deviceMemory", "connection", "userAgentData", "getBattery", "oscpu", "buildID", "windowChrome")),
          {k: su[k] for k in ("deviceMemory", "connection", "userAgentData", "getBattery", "oscpu", "buildID", "windowChrome")})
    check("navigator.product/productSub are WebKit's", su["product"] == "Gecko" and su["productSub"] == "20030107", (su["product"], su["productSub"]))
    check("appVersion matches the user agent", a["userAgent"].endswith(su["appVersion"]), su["appVersion"])
    check("maxTouchPoints is 0 (Mac)", a["maxTouchPoints"] == 0, a["maxTouchPoints"])
    check("colorDepth 24", a["screen"]["colorDepth"] == 24, a["screen"])
    check("pointer: fine, hover: hover", su["media"]["finePointer"] and su["media"]["hover"], su["media"])
    check("no touch APIs (Mac Safari has none)", not su["touch"]["ontouchstart"] and su["touch"]["TouchEvent"] == "undefined", su["touch"])
    check("no forced/inverted colors", not su["media"]["forcedColors"] and not su["media"]["invertedColors"], su["media"])
    check("media devices hide labels before permission", isinstance(su["devices"], list) and all(label == "" for _, label in su["devices"]), su["devices"])
    check("Intl is Gregorian / latn", su["intl"]["calendar"] == "gregory" and su["intl"]["numbering"] == "latn", su["intl"])
    check("native getters still print [native code]", "[native code]" in su["nativeToString"], su["nativeToString"])
    check("no automation globals in the page", not su["globals"], su["globals"])
    check("JSC error message format", su["errorStack"] == "null is not an object (evaluating 'null.x')", su["errorStack"])
    check("persona and stock agree on engine-level surfaces (math, Intl)", su["math"] == s["surfaces"]["math"] and su["intl"] == s["surfaces"]["intl"],
          (su["math"], s["surfaces"]["math"]))

    failed = 0
    for name, ok, detail in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      {detail}"))
        failed += not ok
    print(f"\n{len(checks) - failed}/{len(checks)} checks pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
