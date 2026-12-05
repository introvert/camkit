# camkit

An open-source anti-fingerprinting **WebKit** build for macOS: Playwright's WebKit (the
engine behind Safari, with Playwright's automation protocol and its `Playwright.app`
embedder) plus a seed-driven Safari persona patched into the engine. camkit is the WebKit
counterpart of [camchrome](../camchrome) (Chromium) and [camoufox](../camoufox) (Firefox).

This repo holds patches, the vendored Playwright embedder, scripts and tests. The WebKit
source (~2 GB, without LayoutTests/JSTests) is fetched into `build/`, which git ignores.

## Where the patches come from

As of 2026-12-05 there is **no public WebKit project with engine-level fingerprint
patches** to vendor. Every open anti-detect browser with source is Chromium (Clearcote,
fingerprint-chromium, CloakBrowser's wrappers) or Firefox (Camoufox); the WebKit/Safari
anti-detect products found (AUG WorkSpace, ExitAnty, Lithium) publish docs or
wrappers only. So camkit combines:

| Source | Used for | License |
|---|---|---|
| [microsoft/playwright `browser_patches/webkit`](https://github.com/microsoft/playwright/tree/main/browser_patches/webkit) | `patches/000-playwright-bootstrap.patch` (359 files: inspector protocol, emulation, input, screencast, downloads, proxy) and `embedder/Playwright` | Apache-2.0 (`LICENSE.playwright`); the WebKit files it touches keep WebKit's BSD/LGPL headers |
| WebKit's own Advanced Fingerprinting Protection | per-site 2D canvas and Web Audio noise, viewport-sized screen, `hardwareConcurrency` clamp | WebKit (BSD-2 / LGPL-2.1) |
| camkit (`patches/100-camkit-persona.patch`) | the persona: seed, deterministic per-site salts, screen tables, UA, timezone, languages, fonts, webdriver | BSD-2-Clause |

The design follows camchrome's persona (`--fingerprint=<seed>` drives every surface; the
same seed is the same machine in every process and on every origin), restricted to what a
real Safari on a Mac can look like.

## Status

| Piece | Version | State |
|---|---|---|
| WebKit | `4d05d732` (trunk, 2026-06-10) | pinned in `UPSTREAM` |
| Playwright WebKit patch + embedder | `c623920f` (2026-07-24 roll) | applies cleanly |
| `050-playwright-client-compat.patch` | 2 files | lets Playwright clients 1.62+ drive the July pin (`PushAPIEnabled` setting) |
| `100-camkit-persona.patch` | 25 files | built on macOS 26.1 arm64 / Xcode 26.3; see **Tests** below |

**Why not the newest Playwright pin?** Playwright's current pin (WebKit `aa697ddd`,
2026-09-16) needs Swift 6.3 (`-emit-clang-header-min-access`, newer warning groups,
explicit C++-interop modules). Xcode 26.3 (Swift 6.2.4) on macOS 26.1 fails in PAL with a
`_DarwinFoundation3 ↔ CxxStdlib` module cycle. The July pin is the newest whose PAL still
has an older-toolchain fallback. Move `UPSTREAM` forward once a newer Xcode is installed.

## The persona

```bash
scripts/run.sh --fingerprint=alice https://browserleaks.com/canvas
```

Under Playwright (client 1.62, any language), use `pw_run.sh` as the executable and pass
the flags as launch args:

```js
const browser = await webkit.launch({
  executablePath: 'dist/camkit-webkit-mac-arm64/pw_run.sh',   // or scripts/pw_run.sh in the repo
  args: ['--fingerprint=alice', '--fingerprint-timezone=Europe/Paris',
         '--fingerprint-geolocation=48.8566,2.3522'],
});
```

With a persona, the persona owns the user agent and the screen: Playwright's default
`userAgent` and its 1280×720 screen override are ignored (set the version with
`--fingerprint-safari-version`, the screen with `--fingerprint-screen`). Viewport,
`timezoneId`, `locale`, `geolocation` and permissions from the context still apply.

| Flag | Effect |
|---|---|
| `--fingerprint=<seed>` (or env `CAMKIT_FINGERPRINT`) | Turns the persona on. Numeric seeds are used as is, others hashed (FNV-1a 64). |
| `--fingerprint-afp=0\|1` | Default `1`: Safari's Advanced Fingerprinting Protection on every page, as in a Safari private window: seeded per-site 2D-canvas noise and Safari's per-render audio noise, `screen` = viewport, `outerWidth` = `innerWidth`, `screenX/Y` = 0. `0`: a normal Safari window: no noise, the persona's screen below. |
| `--fingerprint-screen=WxH`, `--fingerprint-avail=WxH` | Screen and available size. Default: from the seed, among real Mac displays at default scaling (MacBook Air 13"/15", MacBook Pro 14"/16", iMac 24", Studio Display; 1080p/1440p/ultrawide for non-Retina), with the menu bar (37 pt notched, 25 pt otherwise) and dock taken off the available height. |
| `--fingerprint-timezone=<IANA>` (or `--timezone=`) | JS time zone, set before any script runs. |
| `--fingerprint-languages=a,b,…` | Preferred languages. Like Safari, the page sees one normalized language (`ja-JP` → `ja`); `Accept-Language` is that language plus its base (`en-US,en;q=0.9`). |
| `--fingerprint-safari-version=<v>` | `Version/<v>` in the UA. Default `27.1`. |
| `--fingerprint-webdriver=1` | Report `navigator.webdriver = true` under automation (default false with a persona). |
| `--fingerprint-webrtc=default\|block` | `default`: Safari (mDNS host candidates; STUN/TURN as the page asks). `block`: the page's ICE servers are ignored, so no STUN/TURN packet leaves the machine and only mDNS host candidates appear, like Safari on a network that blocks UDP. |
| `--fingerprint-webrtc-ip=<ip>` | Address shown in server-reflexive candidates, the local SDP and `getStats()` (your proxy's exit IP). The STUN server itself still sees the real address: use `block` when that matters. |
| `--fingerprint-geolocation=lat,lon[,acc]` | Position served under Playwright until `context.setGeolocation` (accuracy default 35 m). Permission still comes from the context. |
| `--fingerprint-window-chrome=<px>` | AFP off: `outerHeight − innerHeight` of a window without its own toolbar (headless). Default 80. |

What a persona always does:

- **User agent:** `Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/27.1 Safari/605.1.15`. Stock Playwright WebKit sends no `Version/… Safari/…` at all. The header, `navigator.userAgent` and workers agree.
- **Noise salts:** WebKit draws a random salt per site per page. camkit derives it from the seed and the registrable domain, so a site sees the same canvas noise in every tab, process and run of one seed, and different noise for another seed. Audio noise is fresh on every render, exactly as Safari's AFP does it (making it repeatable would be a tell no real Safari shows).
- **Fonts:** user-installed fonts are hidden, as in Safari.
- **`navigator.webdriver`:** false.
- **Screen coherence:** `screen.*`, `device-width` media queries, `availTop`, and `screenX/Y` clamped inside the persona screen; with AFP off, `outerHeight` includes a Safari toolbar.
- **WebRTC:** no candidate, SDP line or stat carries a base (local) address: `raddr`/`rport` are zeroed on reflexive and relayed candidates.

Left to the engine because Safari already reports the same value on every Mac:
(WebGL pixels are not noised: WebKit has no WebGL readback noise at this revision, and
Apple-GPU WebGL output carries little per-machine entropy.)
`navigator.platform` (`MacIntel`), `vendor`, WebGL `UNMASKED_*` (`Apple Inc.` /
`Apple GPU`), `hardwareConcurrency` (4 or 8), no `deviceMemory`, no battery, no UA client
hints.

## Requirements

macOS on Apple Silicon with Xcode 26.3+ (`xcodebuild -version`), ~60 GB free disk; 24 GB RAM is
enough. `git`, `python3`, and Node 18+ for the Playwright test; the Mac port builds with
xcodebuild, so no ninja/cmake.

## Build

```bash
scripts/00-fetch-source.sh            # WebKit @ UPSTREAM, one commit, no LayoutTests -> build/WebKit
scripts/01-apply-patches.sh --check   # dry-run patches/series, list failures
scripts/01-apply-patches.sh           # reset to the pin, install Tools/Playwright, apply the series
scripts/02-build.sh                   # build-webkit --release + Playwright.app
scripts/run.sh --fingerprint=demo     # launch
scripts/03-package.sh                 # dist/camkit-webkit-mac-<arch>/ + .zip (relocatable)
```

`EXTRA_BUILD_ARGS` is passed to `build-webkit`. The app is
`build/WebKit/WebKitBuild/Release/Playwright.app` and needs the frameworks next to it
(`scripts/run.sh` sets `DYLD_FRAMEWORK_PATH`).

## Tests

```bash
tools/fingerprint_selftest.py                      # raw app, 7 headless launches
npm i --prefix build/pwclient playwright-core@1.62.0
node tools/playwright_selftest.mjs                 # through the Playwright protocol
node tools/playwright_selftest.mjs dist/camkit-webkit-mac-arm64/pw_run.sh   # the package
```

`fingerprint_selftest.py` serves a page that collects what fingerprinting scripts read
(UA, navigator, screen, window, Intl, canvas, audio, WebGL, fonts, workers, WebRTC,
media queries, plugins, media devices, automation globals) and checks it per run: stock,
two launches of one seed, another seed, explicit flags with AFP off, and WebRTC block. A
local STUN server reports `203.0.113.7` as the public address, so WebRTC leaks and
rewrites are tested without the internet. `playwright_selftest.mjs` checks that the
persona survives Playwright's own overrides (UA, screen, geolocation).

Current results (macOS 26.1 arm64, Xcode 26.3): `fingerprint_selftest.py` **55/55**,
`playwright_selftest.mjs` **14/14**, both again against the packaged `dist/` copy with
the build directory moved away. A fresh apply of `patches/series` on the pin gives the
same git tree as the tree that was built.

Fixed by camkit on the way, beyond the persona flags: this touch-events build answers
`(pointer: coarse)`, no `(hover: hover)`, and exposes `ontouchstart`/`TouchEvent`/`Touch`
on every Mac. Playwright WebKit on macOS has the same tell. With a persona, the page sees a Mac's
mouse/trackpad, and Playwright's `hasTouch` still turns touch on.

## Not done yet

See `NOTES.md`: Linux (WPE/GTK) ports, a newer WebKit pin (needs a newer Xcode), and runs
against public fingerprinting sites (CreepJS, browserleaks, fingerprint.com).
