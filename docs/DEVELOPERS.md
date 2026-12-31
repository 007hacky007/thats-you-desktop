# Developer guide

Scripts that rebuild the PS4 PlayLink game "That's You!" (CUSA08389) from your own backup as a native macOS (Apple silicon) and Windows x64 game, and replace the discontinued phone app with a web page that runs in any modern phone browser, live camera effects included. Phones join by scanning a QR code on the TV and talk to the game directly over WebRTC on your local network.

This repository contains no game or app files and no code taken from them. Everything game specific is produced on your machine from your own copies.

## Status

| Part | State |
|------|-------|
| macOS (Apple silicon) build | Works. Full games tested with automated players. |
| Phone page, iPhone (Safari) | Works, tested on a real phone. |
| Phone page, Android (Chrome) | Works, tested with a full game on the Android emulator. |
| Windows x64 build | Experimental, untested on real hardware. Boots, networks and accepts phones in a VM. |
| PC gamepads (DualShock, Xbox) | Experimental, untested. The keyboard works (see Controls). |

## What you need

- Your own dumps of the game: the base game `CUSA08389` and its patch `CUSA08389-patch` (decrypted folders).
- The Android APK of the companion app (`com.playstation.iwyk`), for the phone page's original art, fonts and texts. Without it the page still works with plain styling.
- A Mac with Apple silicon for building (the Windows game is built on the Mac too).
- Unity 6000.6.10f1 (install it with Unity Hub; add "Windows Build Support (Mono)" for the Windows build).
- Python 3.11 or newer with the `cryptography` and `Pillow` packages (`pip install cryptography Pillow`; they read .pkg backups and pack the phone page's art), Go 1.27 or newer, cmake, the .NET runtime (`dotnet`), Node.js 20 or newer.
- For the Windows build: a mingw-w64 cross compiler (`brew install mingw-w64`) or `zig`.
- Google Chrome for the automated tests.
- Only if you do not want to use the public phone page: somewhere to host your own over HTTPS, for example a Cloudflare account (free tier is enough).

Third-party tools (AssetRipper, Il2CppDumper, vgmstream) are downloaded into `work/tools` at pinned versions and checked against sha256 sums.

## Setup

1. Copy `config/local.example.json` to `config/local.json` and fill it in:
   - `base_dump`, `patch_dump`, `apk`: paths to your copies.
   - `unity_editor`: the editor binary, for example `/Applications/Unity/Hub/Editor/6000.6.10f1/Unity.app/Contents/MacOS/Unity`.
   - `work_dir`: where everything generated goes (default `work/` in the repository; it needs about 60 GB).
   - `phone_page_url`, `web_deploy`: only for a phone page you host yourself (see Phone page). Leave them empty to use the public page.
2. Run `python3 -m pipeline.install_hooks`. It installs git hooks that stop private data (game files, your page address) from being committed.
3. Run `git config iwyk.privateUrl <host of your page>` so the hooks know what to look for.

`config/local.json` and `work/` are ignored by git and never leave your machine.

## Build

```sh
python3 -m pipeline.build_all                    # dumps -> Unity project (about an hour the first time)
python3 -m pipeline.build_web                    # phone page: work/web-dist, art pack: work/PhoneArt.pack
python3 -m pipeline.build_native                 # network library for macOS and Windows
python3 -m pipeline.build_player                 # macOS game: work/builds/mac/ThatsYou.app
python3 -m pipeline.build_player --target win    # Windows game: work/builds/win/ThatsYou.exe (experimental)
python3 -m pipeline.deploy_web                   # only for your own page: upload it
```

`build_all` merges the base game and patch, extracts the game and the app, converts the audio, creates the Unity project, applies the port's game edits (see Game edits) and imports everything into Unity. Run it again after changing your dumps or updating this repository; it only redoes what changed. Reports land in `work/reports/` (`compile.md` lists any compile errors).

`build_player` copies the port's own code (`unity/Port`) and the network library into the project, builds the player and writes `iwyk-net.json` (your page address and network settings) next to it.

Copy the whole build folder when moving the game to another computer: `ThatsYou.app`, or on Windows `ThatsYou.exe` together with `ThatsYou_Data`, `iwyknet.dll`, `iwyk-net.json` and `PhoneArt.pack`.

## Game edits

The port changes some of the game's scripts: Unity APIs that no longer exist, PS4-only calls, the network transport, a few bugs. These changes are applied at build time to the scripts decompiled from your own copy, by the recipes in `pipeline/game_edits/recipes/` (one per change, each with a note on what and why). Recipes contain no game code: they name files, types and members, find lines by position and check them by a hash, and insert the port's own code. If your export differs from the one the recipes were made for (another game version or AssetRipper version), the build stops with an error naming the recipe instead of editing the wrong lines.

## Playing

Start the game, pick a language and get to the main menu. The QR code in the top right corner shows the join address and how many phones are connected; `J` hides or shows it. Each player scans it, taps PLAY, allows the camera and follows the TV. Phones and the computer must be on the same network. The first start on Windows asks to allow network access: allow it for private networks.

The game window keeps the TV's 16:9 shape when resized.

### Controls

The game expects a PS4 controller; on the computer the keyboard stands in for it, and the on-screen button hints show the keys:

| PS4 | Key |
|-----|-----|
| Cross | Enter |
| Circle | Esc |
| Square | H |
| Triangle | P |
| L1 / R1 | K / L |
| Options | Tab |
| D-pad | Arrow keys |

## Phone page

The phone controller is a static web page (source in `web/`). By default phones open the public copy of it (see Phone page modes). To host your own, with the art in it, put it anywhere that serves files over HTTPS and put its address into `phone_page_url` before building the game, because the address goes into the QR code.

Keep the address of a page with the art to yourself. It is never written into this repository, and the hooks refuse commits that contain it.

`python3 -m pipeline.build_web` copies `web/` into `work/web-dist` and adds the original art, fonts and texts from your app export. `--no-art` builds the neutral page, which works the same with plain styling. `--sounds` also copies the app's interface sounds. A page with the original art is also packed into `work/PhoneArt.pack` (pictures as WebP; needs Pillow), which the game sends to phones that opened the public page.

`python3 -m pipeline.deploy_web` uploads the page (`--build` builds first, `--dry-run` only prints the plan). Set `web_deploy` in `config/local.json` to one of:

- `{"target": "cloudflare", "worker_name": "<name>", "compatibility_date": "2026-11-01"}` deploys it as Cloudflare static assets with wrangler (wrangler on PATH, or Node.js for npx). The full output goes to `work/web-deploy/deploy.log`; addresses are left out of what is printed.
- `{"target": "folder", "path": "/absolute/folder"}` copies it into a folder served by your own web server.
- `{"target": "rsync", "dest": "<user@host:/folder/>", "delete": false}` runs `rsync -a` (with `--delete` only when `delete` is true).

The page works offline once loaded, keeps the phone screen on while playing, and reconnects by itself after a short network drop.

## Builder app

`builder/` is the player-facing app (PySide6). It runs the same pipeline as the commands above, with its own config file (`IWYK_CONFIG`, written into the work folder) and with the tools that otherwise need a compiler taken from a bundled `prebuilt/` folder (`IWYK_PREBUILT_DIR`: `native/<platform>/iwyknet.*`, and `vgmstream-cli` on macOS).

- Window: `python3 -m builder` (needs PySide6). Without a window: `python3 -m builder --base X --update Y --apk Z --host public|account|tunnel --out DIR [--work DIR] [--try-untested] [--no-apk]`.
- Steps (`builder/steps.py`): inputs, unity, merge, extract-game, extract-app, project, phone-page, hosting, player, finish. Finished steps are recorded in `<work>/builder-state.json` and skipped on the next start; a lock file keeps a second builder out of the same work folder.
- Inputs (`pipeline/inputs.py`, `pipeline/pkg.py`, `pipeline/pfs.py`): game folders or decrypted backup `.pkg` files (read by our own code; every block is checked against its signature or checksum), title and version check, APK checked by its SHA-256.
- Unity (`pipeline/unity_install.py`): the editor is found in Unity Hub's folders or installed through Hub's headless mode; the licence is checked with a throwaway batch-mode project before the long import.
- Packaging: `work/venv-builder/bin/python -m builder.package --prebuilt DIR` (a venv with PySide6, cryptography, pyinstaller, Pillow) makes the DMG or the EXE in `work/package`, with a `.sha256`. The packaged app checks itself with `--self-test`.
- Releases: pushing a `v*` tag runs `.github/workflows/release.yml`, which builds both apps on GitHub's macOS and Windows runners and attaches them to a draft release. Publish the draft after checking it. Set `STEPS_VERSION` in `builder/steps.py` to the new version only when the output of merge, extract-game, extract-app or project changed since the last release: it makes players repeat those steps (about an hour).

### Phone page modes

Finished games store the public address, so `p1/` has to work with every released game: keep the QR parameters, the messages and the pack format compatible. For a change that older games cannot follow, publish a second folder (`p2/`) for new games and keep `p1/` as it is. Both share one origin, so `p2/` needs its own cache names in `sw.js` and `pack-cache.js`, or each page deletes the other's files.

`page_host` in `iwyk-net.json` (and in `config/local.json`):

- `"public"` (default when no `phone_page_url` is set): phones open `https://007hacky007.github.io/thats-you-desktop/p1/`, the neutral page that `.github/workflows/phone-page.yml` publishes on GitHub Pages after every change of `web/` on `master`. The game sends its art, fonts and texts over the local network: `build_player` puts `PhoneArt.pack` next to the game, the QR code carries its version (`a=`), and the page downloads it over a WebRTC connection of its own before it starts (`web/js/art-boot.js`, `native/iwyknet/server/art.go`). The phone keeps the pack in Cache Storage. Without a pack, or when the download fails, the page uses its plain look.
- `"tunnel"` (from the config file or `--host tunnel`): the game serves `PhonePage/` next to it and publishes it with the bundled `cloudflared` as a Cloudflare quick tunnel. The address is shown only after it resolves through DNS-over-HTTPS and serves the page (about 15 s, but Cloudflare sometimes takes minutes; the tunnel is kept, because a new address would start the wait again). A tunnel left over by a crash is ended at the next start.
- `"url"`: phones open `phone_page_url`, for example a Worker deployed with `python3 -m pipeline.deploy_web` or with the builder's account option (`python3 -m pipeline.cf_account --deploy`, pinned wrangler installed with `npm ci --ignore-scripts` from `pipeline/wrangler/package-lock.json`).

## Tests

```sh
python3 -m unittest discover -s tests            # pipeline
node --test 'web/test/**/*.test.mjs'             # phone page logic
cd native/iwyknet && go test ./...               # network library
python3 -m pipeline.web_fit --art                # every phone screen fits small and large phones, no scrolling
python3 -m pipeline.web_e2e --all                # phone page against a mock console, headless Chrome
python3 -m pipeline.web_e2e --all --pack work/PhoneArt.pack   # the same with the public page and its art download
python3 -m pipeline.playthrough --phones 3 --minutes 30
```

`playthrough` runs the real macOS game with several headless Chrome phones (fake camera) that join, take selfies, answer, draw and type through whole games, muted. `--android` adds an Android Chrome (the emulator or a phone with USB debugging) as one of the players; it needs the Android SDK's `adb`. The report lists every screen each phone saw, stuck phones and errors: `work/runs/<name>/playthrough.json`, screenshots next to it.

`python3 -m pipeline.run_player --seconds 60` runs the game alone with screenshots and a summary; `--sound` turns the sound on.

## Repository layout

| Path | Contents |
|------|----------|
| `pipeline/` | Build, deploy and test scripts (Python). |
| `unity/Port/` | The port's own Unity code: desktop platform layer, WebRTC networking, audio, keyboard, window. |
| `native/iwyknet/` | Network library (Go, WebRTC Direct server) used by the game. |
| `web/` | The phone page (plain JavaScript, no build step). |
| `tools/` | Mock console for testing the phone page. |
| `protocol/` | The game's phone protocol messages (names and fields). |
| `config/` | Example configuration. |
