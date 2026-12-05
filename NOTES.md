# Handoff notes

State as of 2026-12-05.

## Verified

- Base: WebKit `4d05d732` + Playwright `c623920f` bootstrap (`000`) + Playwright client
  compat (`050`) + `100-camkit-persona.patch`. A fresh worktree at the pin with
  `patches/series` applied in order has the **same git tree** as the tree that was built
  (`ac1140c6…`), so the binary is exactly base + all patches.
- Build: `scripts/02-build.sh` on macOS 26.1 arm64, Xcode 26.3; full build ~35 min,
  incremental persona rebuilds a few minutes (touching `Page.json` or
  `WebCoreBuiltinNames.h` rebuilds most of WebCore, ~10 min).
- `tools/fingerprint_selftest.py`: **55/55** (7 launches: stock, seed alpha twice, seed beta,
  explicit flags with AFP off and `webrtc-ip`, `webrtc=block`).
- `tools/playwright_selftest.mjs` with playwright-core 1.62.0: **14/14**.
- `scripts/03-package.sh` → `dist/camkit-webkit-mac-arm64` (293 MB, zip 80 MB); both suites
  pass against it with `build/WebKit/WebKitBuild/Release` moved away.

## Findings that shaped the patch

- No public WebKit fingerprint patch set exists; Playwright's WebKit patch is the only
  reusable open-source base. WebKit already ships Safari's AFP (canvas/audio noise,
  viewport screen, outer = inner, screenX/Y = 0, hardwareConcurrency 4/8, WebGL "Apple GPU"),
  so the persona turns AFP on and makes its salts seed-derived rather than reimplementing noise.
- `Document::advancedPrivacyProtections()` reads the main frame's DocumentLoader directly,
  `Page` goes through `LocalFrame`: both are patched or canvas/audio get no policy.
- Playwright reverts WebKit's global language override to per-pool configuration, and on
  Cocoa CFNetwork fills Accept-Language from the system: the persona seeds every pool's
  languages and sets Accept-Language in `FrameLoader::applyUserAgentIfNeeded`.
- Child processes are XPC services whose `XPCServiceMain.mm` is compiled into each service
  binary (no WebCore link), so the persona travels in the bootstrap message and is handed to
  WebCore through `CAMKIT_PERSONA`.
- Safari AFP audio noise uses `std::random_device` per render; kept as is.
- The Playwright client always sends `Page.overrideUserAgent` (its own `Version/26.6` UA)
  and a 1280×720 screen override; with a persona both are ignored, or page, header and
  workers would disagree with the persona.
- Playwright's Mac build has `--touch-events` and `platformScreenHasTouchDevice()` is a
  constant `true`: every page saw `pointer: coarse`, no hover, `ontouchstart`, `TouchEvent`.
  The persona reports no touch screen; the touch interfaces are now gated on
  `TouchEventDOMAttributesEnabled` (Playwright's `hasTouch` sets it).
- Clients 1.62/1.63 send `Page.overrideSetting PushAPIEnabled`, unknown at the July pin;
  `050` adds it. Client 1.62.0 matches best (its browsers.json expects webkit r2336, the pin
  is r2337).
- WebRTC: `webrtc-ip` rewrites what the page can read (candidates, local SDP, getStats);
  the STUN server still sees the real address. `webrtc=block` drops the page's ICE
  servers, so nothing is sent. Remote/selected-pair candidates from `RTCIceTransport` are not
  rewritten (they carry the peer's addresses, or the rewritten local ones after signaling).

## Open work, in order

1. Run against public suites (CreepJS, browserleaks, fingerprint.com) headful and headless;
   only the local self-tests have been run.
2. Geolocation from the persona works under Playwright only (its provider); a plain
   `scripts/run.sh` launch uses CoreLocation.
3. Linux (WPE/GTK) port of the persona: the WebCore part is platform-neutral; argument
   parsing and the launch hand-off are Cocoa-only.
4. Newer pin: needs Swift 6.3 (a newer Xcode). Then move `UPSTREAM`, drop `050` if the new
   pin has `PushAPIEnabled`, and rebase `100` with `scripts/sync-dev.sh`.
