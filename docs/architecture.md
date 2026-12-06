# Architecture

## Principle
No camera video or control ever leaves hardware you own. The vendor cloud/P2P path is
firewalled off at the network edge; every function the cloud used to provide is
reconstructed as a local service.

## Data flow (as built)

```
Furbo 2.5T/3  (<CAMERA_IP>, isolated IoT VLAN, no internet)
   │  RTSP/554 video+audio          HTTP(S)/80,443 control CGI (ldc.cgi)
   ▼
Docker host  (<HOST_IP>)
   ├─ go2rtc   : pulls RTSP once (via ffmpeg), restreams RTSP/WebRTC/HLS, snapshots
   └─ Frigate  : local NVR — 7-day continuous + 30-day events; person/dog + bark detection
   ▼
Remote access: the host is a Tailscale node → reach go2rtc (:1984) and Frigate (:5000)
               from any tailnet device, from anywhere, no port-forwarding.

Treat toss:    tools/toss_treat.py → ldc.cgi → `cec_motor toss` on the camera.
```

## Component choices
- **go2rtc** — low-latency restreamer; pulls the single RTSP feed the camera allows and
  fans it out. Pulls via its `ffmpeg:` source (the native RTSP client negotiates
  audio-only with this camera — see the recon log).
- **Frigate** — local detection (person/dog object detection, bark audio classification)
  and a real NVR. Replaces the cloud's activity alerts. Reads from go2rtc, not the camera
  directly, so only one consumer ever touches the camera (it caps at ~5 RTSP clients).
- **Tailscale** — the host is already a tailnet node, so remote access needs no extra
  container and nothing is exposed publicly.

## Key constraints discovered (these shaped the design)
1. **The host firewall (UFW) blocks container→host traffic.** Containers cannot reach each
   other via the host IP; they must share a Docker bridge and talk by **container name**
   (Frigate → `rtsp://furbo-go2rtc:8554/furbo`). This is why go2rtc runs on the bridge.
2. **UFW does *not* filter the `tailscale0` interface.** Services unreachable on the LAN IP
   are reachable over the tailnet — which is how remote access works without opening ports.
3. **The camera's stock RTSP library rejects all non-loopback clients** regardless of
   password. A small firmware patch to `libamprotocol-rtsp.so` fixes this — see
   [`device-api.md`](device-api.md).
4. **Port 80 on the camera jams** under load; use 443 for the control CGI.
5. **The camera has no local storage** and never records; it is a pure live source.

## Not adopted (optional)
- **HomeKit / Scrypted** — tried, then backed out for this deployment. With HomeKit Secure
  Video off (no iCloud, per the local-only goal) it only adds "camera appears in the Apple
  Home app," which Frigate/go2rtc already beat locally. Kept as a **profile-gated, optional
  path** (`--profile phase4`), documented **[NOT IMPLEMENTED/VERIFIED YET]** in
  [ROADMAP §4](../ROADMAP.md) — the cross-VLAN mDNS pairing is the unfinished part.
- **A dedicated Tailscale container** — redundant; the host node already provides remote
  access. The compose service is left in, profile-gated, for anyone who wants the stack as
  its own isolated tailnet node.

## Phases
| # | Phase | State |
|---|---|---|
| 0 | Recon & credential recovery + RTSP firmware patch | ✅ done |
| 1 | Live stream (go2rtc) | ✅ done |
| 2 | NVR (Frigate) | ✅ done |
| 3 | Control — treat toss ✅; two-way audio ⏳ | partial |
| 5 | Remote access (Tailscale) | ✅ via host node |
| 4 | HomeKit via Scrypted | ⏳ optional, **not verified** — [ROADMAP §4](../ROADMAP.md) |
| — | Non-technical phone app | ⏳ see [ROADMAP](../ROADMAP.md) |
