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

## Later / maybe
- Native iOS/macOS client (WebRTC live, Frigate recordings, treat) — superset of the PWA.
- Migrate the host to a Raspberry Pi 5 (everything is containerized + `.env`-driven, so
  it's a repo copy + volumes).
