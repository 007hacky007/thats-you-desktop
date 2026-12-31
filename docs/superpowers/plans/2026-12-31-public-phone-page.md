# Fixed Public Phone Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Phones open one fixed https page on GitHub Pages, and the game sends it the original art over Wi-Fi, so no tunnel is needed.

**Architecture:** The build writes `PhoneArt.pack` next to the game. The Go library serves that file to a phone that opens a connection with an `art` frame instead of `hello`; the C# game never sees it. The page downloads the pack before it builds its texts and art, keeps it in Cache Storage and uses it through blob URLs.

**Tech Stack:** Python 3.12 + Pillow (pipeline), Go + pion (iwyknet), C# (Unity port), plain ES modules (web), GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-31-public-phone-page-design.md`

## Global Constraints

- Public page address: `https://007hacky007.github.io/thats-you-desktop/p1/`. Once a release uses it, it must keep working.
- Nothing from the game or the app is committed, or published on GitHub Pages. The published page is built with `--no-art`.
- Page support: iOS Safari 16.4+ and Android Chrome 120+. No `innerHTML` and the other calls forbidden by `web/test/lint`.
- Finished games of 1.3.x and `page_host` values `url` and `tunnel` keep working.
- ASCII hyphens only, no AI attribution, commit identity 007hacky007, short imperative commit messages.
- Pushing, turning on GitHub Pages and releasing need the owner's OK.

## Review Focus

1. Six phones join at once on slow Wi-Fi: each download makes progress, and nobody is cut off while bytes still move (Task 2).
2. The phone sleeps or Wi-Fi drops during the download: the page retries once, then starts with the plain look instead of hanging (Task 4).
3. The player rebuilds the game with another app or language set: the phone notices the new version and does not mix old and new art (Task 4).
4. A game built without the app has no pack: the page starts at once with the plain look, with no wait and no error (Tasks 2, 4 and 5).
5. The phone's storage is full or blocked (private window): the art still shows for this visit (Task 4).

## Pack format (used by Tasks 1, 2 and 4)

`IWYKART1` (8 ASCII bytes), header length (uint32, little endian), JSON header, then all file bodies back to back.
Header: `{"files": [{"path": "art/manifest.json", "type": "application/json", "size": 123}, ...]}`, sorted by path.
Version: the first 16 hex digits of the SHA-256 of the whole file.

---

### Task 1: Build the art pack

**Files:**
- Create: `pipeline/art_pack.py`
- Modify: `pipeline/build_web.py` (`main` writes the pack after an art build and deletes an old one after a neutral build)
- Modify: `.github/workflows/release.yml` (add `tests.test_art_pack` to the Windows list), `docs/DEVELOPERS.md` (Pillow is needed for the page art)
- Test: `tests/test_art_pack.py`

**Interfaces:**
- Consumes: the folder made by `build_web.build(...)` in art mode (`art/`, `i18n/`).
- Produces: `art_pack.FILE_NAME = "PhoneArt.pack"`; `art_pack.build(page: Path, out: Path) -> str` (returns the version); `art_pack.read(path: Path) -> dict[str, tuple[str, bytes]]` (path -> type, body). The pipeline writes `<work>/PhoneArt.pack`.

- [ ] **Step 1: Write the failing tests** with a small page folder made in the test (one 8x8 RGBA PNG each at `art/ui/a.png` and `art/fx/map.png`, `art/fonts/f.ttf`, `art/manifest.json` naming them, `i18n/index.json`, `js/main.js`):

```python
def test_pack_holds_only_art_and_texts(self):
    files = art_pack.read(self.pack)
    self.assertEqual(sorted(files), ["art/fonts/f.ttf", "art/fx/map.png", "art/manifest.json", "art/ui/a.webp", "i18n/index.json"])

def test_manifest_names_the_converted_pictures(self):
    m = json.loads(art_pack.read(self.pack)["art/manifest.json"][1])
    self.assertEqual(m["ui"]["a"], "art/ui/a.webp")
    self.assertEqual(m["effects"]["map"], "art/fx/map.png")

def test_effect_maps_are_untouched(self):  # their colours are coordinates
    self.assertEqual(art_pack.read(self.pack)["art/fx/map.png"][1], self.map_png)

def test_same_input_gives_the_same_version(self):
    self.assertEqual(art_pack.build(self.page, self.root / "again.pack"), self.version)
    self.assertEqual(self.version, hashlib.sha256(self.pack.read_bytes()).hexdigest()[:16])

def test_neutral_page_is_refused(self):  # no art/manifest.json
    with self.assertRaises(ValueError):
        art_pack.build(self.neutral, self.root / "n.pack")
```

The module is skipped when Pillow is not installed, like the builder window tests without PySide6; both CI systems have it.

- [ ] **Step 2: Run** `work/venv-builder/bin/python -m unittest tests.test_art_pack`. Expected: import error.
- [ ] **Step 3: Implement.** WebP quality 85, method 4, same pixel size, alpha kept. Every `.png` under `art/` except `art/fx/` is converted; every string value in the manifest that names a converted file changes to `.webp`. Types: `.webp` image/webp, `.png` image/png, `.ttf` font/ttf, `.otf` font/otf, `.ogg` audio/ogg, `.json` application/json.
- [ ] **Step 4: Run the tests.** Expected: OK. Then `work/venv-builder/bin/python -m pipeline.build_web` with the real app export: the pack is under 8 MB.
- [ ] **Step 5: Commit** `Pack the phone art into one file`.

### Task 2: The game sends the pack

**Files:**
- Create: `native/iwyknet/server/art.go`
- Modify: `native/iwyknet/server/peer.go` (`onHello`), `server.go` (`removePeer`, `JoinURL`), `consts.go`, `joinurl.go`
- Modify: `native/iwyknet/capi/api.go`, `capi/exports.go`, `include/iwyknet.h`
- Modify: `tools/mockconsole/main.go` (flag `--art PACK`)
- Test: `native/iwyknet/server/art_test.go`, `joinurl_test.go`, `capi/capi_test.go`

**Interfaces:**
- Consumes: a pack file (Task 1); only its magic is checked here.
- Produces, on the wire (data channel 0, ordered):
  - phone sends first: `{"t":"art","token":"<QR token>"}`
  - game answers `{"t":"art","size":<bytes>,"version":"<16 hex>"}`, then the file as binary frames of at most 16384 bytes, or `{"t":"none"}` when it has no pack
  - the phone closes the connection
- Produces: `server.Art{Data []byte; Version string}`, `server.LoadArt(path string) (*Art, error)`, `(*Server).SetArt(a *Art)`; C: `int32_t iwyk_art(const char* pack_path)` (after `iwyk_start`; `IWYK_E_ARG` for a missing or foreign file). `JoinURL` adds `&a=<version>` at the end when art is set.

- [ ] **Step 1: Write the failing tests** (loopback, like `loopback_test.go`):
  - `TestArtDownload`: 300000 random bytes after the magic arrive unchanged, no frame is over 16384 bytes, and the server's event queue has no event except logs.
  - `TestArtNeedsTheToken`: a wrong token closes the connection without an answer.
  - `TestArtWithoutPack`: the answer is `{"t":"none"}`.
  - `TestArtDoesNotUsePlayerPlaces`: with `MaxSessions` art downloads finished and closed, `s.pending == 0`, `len(s.pendIP) == 0`, and a normal `hello` still opens a session.
  - `TestSlowArtDownloadIsNotCut`: a reader that takes longer than `StunTimeout` (set to 300 ms) but keeps reading gets the whole file.
  - `TestStalledArtDownloadIsClosed`: a reader that stops is closed after `Config.ArtStall` (0 = 20 s; 200 ms in the test).
  - `TestJoinURLWithArt`: the URL ends with `&a=0123456789abcdef`; without art it is the same as today.
- [ ] **Step 2: Run** `cd native/iwyknet && go test ./server ./capi`. Expected: does not compile.
- [ ] **Step 3: Implement.** New peer state `stArt`. An art peer leaves the pending count when its first frame is accepted, so `removePeer` must not take it out a second time: keep an `unpended bool` on the peer. At most 16 art peers at once (`MaxArt`); one more is closed. Keep `BufferedAmount` under 1 MiB while sending. `HelloTimeout` and `StunTimeout` do not apply once the state is `stArt`.
- [ ] **Step 4: Run** `go vet ./... && go test -race ./...` in `native/iwyknet`, and `go test ./...` in `tools/mockconsole`. Expected: ok.
- [ ] **Step 5: Commit** `Send the phone art over WebRTC`.

### Task 3: Page pieces: pack, cache, download

**Files:**
- Create: `web/js/assets/pack.js`, `web/js/assets/pack-cache.js`, `web/js/net/art.js`
- Modify: `web/js/net/params.js` (optional `a`)
- Test: `web/test/assets/pack.test.mjs`, `web/test/assets/pack-cache.test.mjs`, `web/test/net/art.test.mjs`, `web/test/net/params-sdp.test.mjs`

**Interfaces:**
- Consumes: the wire protocol of Task 2; `createRtcTransport(params, { log })` from `transport.js`.
- Produces:
  - `parsePack(bytes: Uint8Array) -> { files: Map<string, { type, bytes }> } | null`
  - `createPackFiles(pack, { makeUrl } = {}) -> { fetch(path) -> Promise<Response>, url(path) -> string | null }` (404 Response for an unknown path; one blob URL per file)
  - `createPackCache({ caches } = {}) -> { get(version | null) -> Promise<Uint8Array | null>, put(version, bytes) -> Promise<boolean> }`
  - `downloadArt(params, { transportFactory, clock, onProgress, stallMs = 20000 }) -> Promise<{ version, bytes } | null>` (null for `none`; rejects on error)
  - `parseJoinParams(...)` returns `a` (16 lower-case hex digits) or `a: null`

- [ ] **Step 1: Write the failing tests:**
  - pack: a round trip of two files; `null` for wrong magic, a header longer than the data, sizes that do not add up to the end, and a path with `..`.
  - cache: `put` keeps only the new version; `get(null)` returns the one stored; `get("other")` returns null; with `caches` undefined or throwing, `get` gives null and `put` gives false.
  - art: progress goes from 0 to 1; fewer or more bytes than `size` rejects; silence for `stallMs` rejects; the transport is closed in every case; the first frame sent is exactly `{"t":"art","token":"tok"}`.
  - params: a valid `a` is returned; a bad `a` gives `a: null` and the rest still parses.
- [ ] **Step 2: Run** `node --test web/test`. Expected: the new files fail.
- [ ] **Step 3: Implement.** The Cache Storage name is `thatsyou-art`: `sw.js` deletes every cache whose name starts with `iwyk-`.
- [ ] **Step 4: Run** `node --test web/test`. Expected: all pass.
- [ ] **Step 5: Commit** `Add the art download to the phone page`.

### Task 4: Start the page with the game's art

**Files:**
- Create: `web/js/art-boot.js`
- Modify: `web/js/main.js` (`boot`), `web/js/assets/assets.js` (`loadAssets`, `createAssets`), `web/index.html` (CSP), `web/js/i18n/en.js` and `port-texts.js` (`port.loadingArt`: "Getting the game's pictures...", Czech "Načítám obrázky hry...")
- Test: `web/test/assets/assets.test.mjs`, `web/test/assets/art-boot.test.mjs`, `tools/mockconsole` scenario via `pipeline/web_e2e.py` (`--pack`)

**Interfaces:**
- Consumes: everything from Task 3.
- Produces: `loadAssets({ fetch, base, resolve })`, where `resolve(path) -> string | null` replaces `base + path`; `getArt({ params, cache, download, onProgress }) -> Promise<files | null>` in `art-boot.js`, where `files` is the result of `createPackFiles`.

- [ ] **Step 1: Write the failing tests** for `getArt`:
  - `a` matches the cache: no download.
  - `a` is new: download, then `put`; the old pack is never used, also when the download fails.
  - no join params (the page opened from the home screen): the cached pack, no download.
  - params without `a`: null at once, no download.
  - the first download fails and the second works: art; both fail: null.
  - `put` returns false: the downloaded art is still returned.
  - assets: with `resolve`, `sprite().url`, `card()`, `effectMap()` and fonts return its URLs, and a path missing from the pack gives null.
- [ ] **Step 2: Run** `node --test web/test`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** In `boot`, parse the join params first. A page that has its own `art/manifest.json` (Cloudflare account, tunnel) never downloads. Otherwise show the progress panel only while a download runs, then pass `files.fetch` to `loadI18n` and `files.fetch` + `files.url` to `loadAssets`. CSP: add `blob:` to `font-src` and `connect-src` (cropped sprites and effect maps are fetched from blob URLs).
- [ ] **Step 4: Run** `node --test web/test`, then `python3 -m pipeline.web_e2e --all --pack work/PhoneArt.pack` and `python3 -m pipeline.web_fit --art`. Expected: all pass, no page errors; compare a few screenshots with the art build.
- [ ] **Step 5: Commit** `Use the game's art on the public phone page`.

### Task 5: The game and the builder use the public page

**Files:**
- Modify: `unity/Port/Net/Core/NetConfig.cs`, `unity/Port/Net/Native/IwykNative.cs`, `unity/Port/Net/Game/PortPageHost.cs`
- Modify: `pipeline/net_config.py`, `pipeline/config.py`, `pipeline/build_player.py` (`write_net_config`), `builder/steps.py`, `builder/__main__.py`, `builder/gui.py`, `builder/texts.py`
- Test: `tests/cs_net/ModelTests.cs`, `tests/test_net_config.py`, `tests/test_config.py`, `tests/test_build_player.py`, `tests/test_builder_steps.py`, `tests/test_builder_gui.py`

**Interfaces:**
- Consumes: `iwyk_art` (Task 2), `art_pack.FILE_NAME` (Task 1).
- Produces: `page_host` value `"public"` everywhere; `NetConfig.PublicPageUrl` and `net_config.PUBLIC_PAGE_URL`, both `https://007hacky007.github.io/thats-you-desktop/p1/`; `Choices.host` is `"public"`, `"account"` or `"tunnel"`.

- [ ] **Step 1: Write the failing tests:**
  - `net_config.render(None, page_host="public")` has `page_host` "public" and `phone_page_url` null.
  - `config.load` without `page_host` and without `phone_page_url` gives "public"; with a URL it still gives "url".
  - `write_net_config` in public mode copies `PhoneArt.pack` next to the game, downloads no cloudflared and makes no `PhonePage/`; without a pack it writes only the config.
  - the C# and Python addresses are equal (read the constant from `NetConfig.cs` in a Python test).
  - C#: `page_host` "public" loads; an unknown value is still ignored with a warning.
  - builder: the default host is "public"; the CLI accepts all three; the window offers "public" and "account".
- [ ] **Step 2: Run** the listed test modules. Expected: the new tests fail.
- [ ] **Step 3: Implement.** `PortPageHost.Ensure` in public mode calls `iwyk_art` when `PhoneArt.pack` exists, logs a warning when it fails, and then always calls `engine.SetPageUrl(NetConfig.PublicPageUrl)`, which rebuilds the QR address. Builder texts: "Use the ready-made page (recommended)" / "Nothing to set up. Phones need internet to open it the first time." and in Czech "Použít hotovou stránku (doporučeno)" / "Nic se nenastavuje. Telefony potřebují internet, když ji otevřou poprvé."
- [ ] **Step 4: Run** the listed tests and `python3 -m pipeline.csc_check`. Expected: OK, 0 compile errors.
- [ ] **Step 5: Commit** `Use the public phone page by default`.

### Task 6: Keep finished build steps across releases

Today every release makes players repeat the hour-long steps, because the step digests contain `builder.VERSION`.

**Files:**
- Modify: `builder/steps.py` (`_digest`)
- Test: `tests/test_builder_steps.py`

**Interfaces:**
- Produces: `steps.STEPS_VERSION = "1.3.2"`, used by `_digest` instead of `VERSION`. It is raised only when the output of merge, extract-game, extract-app or project changes.

- [ ] **Step 1: Write the failing test:** `test_new_release_keeps_finished_steps`: with `builder.steps.VERSION` patched to "9.9.9", the digests of merge, extract-game, extract-app and project do not change; with `STEPS_VERSION` patched, all four change.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_builder_steps`. Expected: FAIL.
- [ ] **Step 3: Implement**, and add one line to "Releases" in `docs/DEVELOPERS.md` on when to raise `STEPS_VERSION`. Before using "1.3.2", check with `git diff v1.3.2 -- pipeline` that nothing those four steps run has changed; if it has, use the new release's version.
- [ ] **Step 4: Run** the test again. Expected: OK.
- [ ] **Step 5: Commit** `Keep finished build steps across releases`.

### Task 7: Publish the page and test with real phones

**Files:**
- Create: `.github/workflows/phone-page.yml`
- Modify: `README.md` (Questions: phones, internet, photos stay on the Wi-Fi), `docs/DEVELOPERS.md` (Phone page modes)
- Test: `tests/test_release_workflow.py`

**Interfaces:**
- Consumes: `python3 -m pipeline.build_web --no-art --out _site/p1`.

- [ ] **Step 1: Write the failing test:** the workflow runs on pushes to `master` that touch `web/**`, `pipeline/build_web.py`, `pipeline/web_common.py` or itself, and by hand; every action is pinned to a 40-digit commit; `node --test web/test` comes before the upload; the build step has `--no-art` and `_site/p1`.
- [ ] **Step 2: Write the workflow** after the one in Knowledge is Power (`publish/tools/.github/workflows/camera-page.yml`): permissions `contents: read`, `pages: write`, `id-token: write`; environment `github-pages`.
- [ ] **Step 3: Ask the owner** for the push and for turning on GitHub Pages (source: GitHub Actions). Then check that `p1/` answers 200 and `p1/art/manifest.json` answers 404.
- [ ] **Step 4: Full games:** build the Mac game, run `python3 -m pipeline.playthrough --phones 6 --minutes 15 --tunnel` (it uses the address the game shows). Expected: 0 stuck, 0 page errors, all six phones in art mode.
- [ ] **Step 5: Real phones (owner):** a current iPhone and a current Android phone: scan, art shows, live effects in the selfie, photo and mimic rounds, second start without a download, no question about the local network in Chrome. On Android also: no second camera question after the game is restarted.
- [ ] **Step 6: Commit** `Publish the phone page on GitHub Pages`. Release as 1.4.0 only after Step 5 passes.
