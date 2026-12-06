# Roadmap

What's left after the local stack (live view + NVR + treat toss + remote access) is working.

## 1. Phone app for non-technical users  *(next phase; design TBD)*
A single phone screen that recreates the original Furbo app, so someone who will never
touch a terminal can just use it. Saved to the home screen as a PWA — looks and launches
like a native app, no app store.

**Target UX (from the original app):**
- **Live video**, full-screen (WebRTC via go2rtc, low latency).
- **Treat button** — a dog-treat image overlaid bottom-center of the feed; tap to dispense
  → backend → `cec_motor toss`. (Mechanism already works; see `tools/toss_treat.py`.)
- **Mic / talk button** — push-to-talk through the camera speaker. *Blocked on §2 (local
  two-way audio).* Button ships disabled until that lands.
- **History button** — recent clips / past images (Frigate events + recordings).

**Build shape (proposed):**
- Small backend = the `furbo-control` service (compose, `:8099`): serves the static PWA
  and exposes `POST /treat` (→ CGI `cec_motor toss`), later `POST /talk`.
- Served over the tailnet. For remote WebRTC to connect, add the host's **Tailscale** IP to
  go2rtc `webrtc.candidates` (set `RTC_CANDIDATE` to the tailnet IP:8555, or list both).
- Her one-time setup: install the **Tailscale app** (GUI, one toggle) + add the page to her
  home screen. No CLI, ever.

*Open design questions:* framework (plain HTML/JS vs. a small React app), auth (tailnet-only
may be enough), how much history to surface inline vs. linking to Frigate.

## 2. Local two-way audio ("talk") + "Good Dog" playback
The hard remaining piece. The vendor streamed phone-mic audio to the speaker over TUTK P2P
(cloud-brokered); the local path is the on-device audio service
(`cec_test_audio_playback` / the `oryx` pipeline), which blocks on naive invocation and
needs reverse engineering (see `docs/device-api.md` §7). Do it gently — hammering the audio
subsystem trips the camera's watchdog (~60 s reboot, patch survives).

Two deliverables once the audio path works:
- **Push-to-talk** for the app (mic → camera speaker).
- **Canned "Good Dog" clip** played on demand / on a treat toss.

**"Good Dog" voice spec — MTV's Max Headroom.** The 1980s "computer-generated TV host"
persona: synthetic/electronic timbre, **stammering stutter with repeated leading syllables**
("g-g-good"), abrupt **pitch/speed glitches**, and digital artifacts. Implementation sketch:
espeak-ng robotic base → add stutter (repeat onset phonemes) + random pitch-shift/time
glitches (ffmpeg/sox) → convert to **G.711 A-law, 8 kHz, mono** (what the camera speaker
wants). A plain (non-glitched) "Good Dog" clip already exists at
`scratch/g711a_8000_16_0.wav` as a format reference.

## 3. Upstream contributions
Push our findings back to the repos we built on (fork → PR):
- **gbgbgb8/furbo-rtsp** — the RTSP-patch table for firmware build `8fa841beac219b225bce5c3dbd6c8428`
  (5 patches; the in-`authenticate` NULL-field case) + a note to disassemble per-build
  rather than applying offsets blind. See `docs/device-api.md` §6.
- **Somerset-Recon/furbo-research** — the `cec_motor toss` treat command and the on-device
  audio-tool enumeration (reached via the already-documented CVE-2021-32452).
- **willbeeching/ha-furbo** — a note that treat toss can be driven **cloud-free** on the LAN
  via `ldc.cgi` → `cec_motor toss`, as an alternative to the TUTK P2P control path.

(Each is third-party research cloned under `reference/`, which is git-ignored here.)

## 4. Optional: HomeKit via Scrypted  **[NOT IMPLEMENTED / VERIFIED YET]**
Tried, then backed out for this deployment (not wanted — it adds an app + attack surface
without new capability). Documented here as an optional path for anyone who *does* want the
camera in the Apple Home app. With **HomeKit Secure Video OFF** (HKSV records to iCloud —
against the local-only principle), this only adds live view + Siri in Apple Home; Frigate
still does all recording/detection.

What worked in the trial:
- `scrypted` container (compose, profile `phase4`), host networking, UI on `:10443`
  (HTTPS, self-signed cert).
- Admin account can be created via the API on first run:
  `POST https://<HOST>:10443/login` with JSON `{"username","password"}` when
  `GET /login` shows `hasLogin:false`.
- Reachable over Tailscale even though host UFW blocks the LAN IP (`tailscale0` isn't filtered).
- Plan: add the camera in Scrypted as `rtsp://localhost:8554/furbo` (reuse go2rtc — keep
  one consumer on the camera), install the HomeKit plugin, set a fixed HAP port.

Not finished / unverified:
- **Cross-VLAN mDNS pairing — the blocker.** The Apple TV home hub is on the IoT VLAN
  (`<APPLETV_IP>`) while the host is on `<HOST_SUBNET>`; HomeKit discovery (mDNS/HAP)
  doesn't cross VLANs. Needs UniFi multicast-DNS (Bonjour) reflection between the two
  networks, an inter-VLAN firewall allow for the HAP port, and a UFW allow for the HAP
  port + `5353/udp`. Not completed.
- End-to-end pairing in the Apple Home app never verified.
- Keep HKSV off to stay cloud-free.

The `scrypted` service in `docker-compose.yml` is profile-gated (`--profile phase4`) and
does not start by default.

## Later / maybe
- Native iOS/macOS client (WebRTC live, Frigate recordings, treat) — superset of the PWA.
- Migrate the host to a Raspberry Pi 5 (everything is containerized + `.env`-driven, so
  it's a repo copy + volumes).
