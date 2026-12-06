# furbo-local runbook

Step-through build guide for running your own Furbo camera locally. **Owner-authorized
work on hardware you own and an isolated network you control.** Follows the phases in
[`architecture.md`](architecture.md); device internals are in [`device-api.md`](device-api.md).

## Legend
- 🔑 **SUDO — you run it.** Needs root; run it in your own shell.
- ▶ **No root** — safe to automate.
- 👤 **Manual** — a physical/app/console action.

Fill `.env` from `.env.example` first (`cp .env.example .env`). All IPs below are
placeholders — see your `.env` / `docs/LOCAL-NOTES.md`.

---

## Phase 0 — Recon & credential recovery  *(the gate)*
Goal: recover the camera's digest credentials + RTSP path into `.env`. Least-invasive
route that works; stop once you have working creds + a stream.

### 0.1 — Recon tools 🔑
```bash
# Arch/Omarchy: omarchy pkg add tcpdump wireshark-cli nmap binwalk
```
`ffmpeg` and `curl` are assumed present.

### 0.2 — Service surface ▶
```bash
nmap -sT -p 53,80,443,554 -sV <CAMERA_IP>
```

### 0.3 — Recover credentials ▶/🔑
Routes, least-invasive first (full detail in [`device-api.md`](device-api.md) §3–4):
- **a. Known factory login** ▶ — web `admin`/`admin` with the realm `ycam.com` quirk over
  HTTPS:443 (port 80 jams).
- **b. Read the stored password** ▶ — with the web login, run read-only commands via the
  `ldc.cgi` control CGI (CVE-2021-32452) to read `/dev/adc/furbo2_rtsp.password` etc.
- **c. Provisioning capture** 🔑 — `sudo tcpdump` the camera's setup traffic (fallback).

Write `FURBO_USER`, `FURBO_PASS`, `FURBO_RTSP_PATH` into `.env`.

### 0.4 — RTSP firmware patch ▶  *(required for remote clients)*
Stock firmware rejects all non-loopback RTSP clients regardless of password. Patch the
RTSP library — **per build; disassemble your own `.so` first.** See
[`device-api.md`](device-api.md) §6 and [`tools/patch_rtsp.py`](../tools/patch_rtsp.py).
Verify:
```bash
ffprobe -rtsp_transport tcp -i "rtsp://$FURBO_USER:$FURBO_PASS@<CAMERA_IP>:554$FURBO_RTSP_PATH"
```
> ⚠ Patched RTSP accepts any credentials — keep the camera on an isolated VLAN, never port-forward.

---

## Phase 1 — Live stream ▶
`config/go2rtc/go2rtc.yaml` is written; it pulls via `ffmpeg:` (the native RTSP client
negotiates audio-only with this camera).
```bash
docker compose up -d go2rtc
docker logs -f furbo-go2rtc
# view: http://<HOST_IP>:1984  → stream.html?src=furbo (MSE) / webrtc.html?src=furbo
```

## Phase 2 — NVR ▶
```bash
docker compose --profile phase2 up -d frigate
# UI: http://<HOST_IP>:5000 ; media in ./media/frigate (git-ignored)
```
7-day continuous + 30-day events, person/dog object detection + bark audio.

## Phase 3 — Control ▶
Treat toss works today:
```bash
python tools/toss_treat.py        # → cec_motor toss (needs .env creds)
```
Two-way audio is not yet solved locally — see [ROADMAP](../ROADMAP.md).

## Phase 5 — Remote access ▶
The host is already a Tailscale node, so services are reachable over the tailnet with no
extra container and no port-forwarding:
```
http://<HOST_TAILNET_NAME>:1984   # go2rtc
http://<HOST_TAILNET_NAME>:5000   # Frigate
```
(UFW doesn't filter `tailscale0`, so this works even where the LAN IP is blocked.) Only
run the profile-gated `tailscale` container if you want the stack as its own tailnet node.

---

## Sudo steps at a glance
| Step | Command | Why root |
|------|---------|----------|
| 0.1  | package install | install recon tools |
| 0.3c | `sudo tcpdump` | raw packet capture (only if using the capture route) |

Everything else — all `docker compose`, `nmap -sT`, `curl`, `ffmpeg`, the CGI tools, and
editing files under the repo — runs as your normal user.
