# Fixed public phone page

## Why

The phone page needs https, because phones give a live camera only to https pages. Today the game publishes the page itself through a Cloudflare quick tunnel. Since about 2026-12-15 new tunnel addresses can take 2 to 22 minutes to work ([cloudflared 1835](https://github.com/cloudflare/cloudflared/issues/1835)), so the QR code comes late.

## Design

- **The page** is our own neutral page (`build_web --no-art`, about 0.5 MB, nothing of the game in it). GitHub Pages of this repository serves it at `https://007hacky007.github.io/thats-you-desktop/p1/`.
- **The address never changes.** Finished games store it. `p1` is the protocol generation: a change that old games cannot follow goes to `p2`, and `p1` stays online.
- **The original art** never leaves the player's network. The build packs art, fonts and translations into one file, `PhoneArt.pack`, next to the game. Pictures become WebP: 39 MB of PNG is about 4 MB. The pack is about 7 MB.
- **Getting the art to the phone:** the page opens a short WebRTC connection of its own to the game, before the game screens start, and downloads the pack. The game itself never sees this connection. The phone keeps the pack, so the next start needs no download.
- **The QR code** gains `a=<version>` with the version of the pack, so the page knows whether its copy is current.
- **Live camera and effects** work as they do now, in the page itself.

## What changes for players

- The QR code appears as soon as the game starts, with no tunnel to wait for.
- The first join downloads about 7 MB over Wi-Fi, with a progress bar.
- Chrome can remember the camera permission, because the address stays the same. Safari may still ask again.
- Phones still need internet to open the page the first time.
- In the builder the tunnel is replaced by this page. "I have a Cloudflare account" stays. `page_host: "tunnel"` still works from the config file.

## If something fails

- Art cannot be downloaded: the page continues with its plain look and English texts, and the game is playable.
- GitHub Pages is down and the page is not in the phone's cache: phones cannot join. The Cloudflare account option is the way out.

## Alternative considered

A second small https window only for the camera, as in Knowledge is Power. It needs less work, but here the camera is used in the photo and mimic rounds too. The game's page would sit in the background each time, where phones may pause it and drop its connection.

## Known risk

Chrome asks for permission before a public page may reach the local network. WebRTC is not covered so far, but it may be later. The tunnel page has the same risk today.
