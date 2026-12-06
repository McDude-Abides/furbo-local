# Recon log

## 2026-12-06 — initial LAN fingerprint

Host: Docker host <HOST_IP>. Camera: <CAMERA_IP> (routed via <ROUTER_IP>; separate VLAN).

### Reachability
- ICMP: replies, 0% loss (latency jittery 5–115 ms — VLAN/router hop).
- No USB enumeration at all over a 20-min watch — the USB port is power-only (or data
  disabled). Network is the only interface. Confirmed: work over the network.

### Open TCP ports
| Port | Service | Notes |
|------|---------|-------|
| 53   | DNS     | open (likely dnsmasq; old cloud-setup resolver) |
| 80   | HTTP    | lighttpd/1.4.40; **digest** realm `ambarella`, qop=auth |
| 443  | HTTPS   | same lighttpd digest |
| 554  | RTSP    | **digest** realm `chicony.com`; OPTIONS ok, DESCRIBE → 401 |

RTSP OPTIONS (no auth) returns: OPTIONS, DESCRIBE, SETUP, TEARDOWN, PLAY,
GET_PARAMETER, SET_PARAMETER.

### Auth surface
Every HTTP path tested (`/`, `/index.html`, `/cgi-bin/`, `/cgi-bin/hi3510/param.cgi`,
`/onvif/device_service`, `/app`, `/api`, `/system.ini`, `/proc/version`) → 401.
The whole web + RTSP control surface is gated by digest auth.

**=> Phase 0 blocker: recover digest credentials (and RTSP stream path).**

### Matches prior research
Realms `chicony.com` (RTSP) + `ambarella` (web) match the Somerset Recon / community
Furbo 2.5T findings. Ambarella S2L SoC, ARM Cortex-A9 Linux. Prior work notes some
firmware revisions served RTSP without auth before an update, and published CVEs cover
this model's RTSP and web interfaces (CVE-2020-24918, CVE-2021-32452) — background for
the credential-recovery routes in `architecture.md`, not a plan to attack a third party.

## 2026-12-06 — Phase 0.4a: web login confirmed

- Service surface re-confirmed by `nmap -sT -sV`: 53 (NSD), 80/443 (lighttpd 1.4.40),
  554 (RTSP, OPTIONS 200). Matches the earlier fingerprint.
- **Port 80 is unreliable** — plain `curl` and the login probe both time out on :80
  (device web stack jams, as the freeFurbo guide warns). **Use :443** (ignore the
  expired Ambarella sample cert). HTTPS login succeeded immediately.
- **Web digest login works** with the documented factory account: user `admin`,
  response computed with `HA1 = MD5("admin:ycam.com:admin")` = `<WEB_HA1>`, sent
  with `realm="ycam.com"` against the `ambarella` challenge (the realm-mismatch quirk).
  `GET /cgi-bin/get_vin.cgi` → **HTTP 200, body `1920x1080`**. Script:
  `scratch/web_login_check.py` (read-only, reversible; no exploit).
- RTSP (554) still 401s on DESCRIBE and, per the guide, remote RTSP auth is unreachable
  in the stock library regardless of password — not a brute-force target.

### Phase 0 C/D — RTSP password recovered (2026-12-06)

Used the confirmed web login to run read-only commands via `ldc.cgi` (CVE-2021-32452),
script `scratch/read_rtsp_pass.py`. No writes to the device.

- `id` → `uid=0(root)`.
- `/etc/Account.txt` → `admin:0:<FURBO_PASS>`.
- `/dev/adc/furbo2_rtsp.password` → `<FURBO_PASS>` (no newline).
- `/etc/webpass.txt` → `admin:chicony.com:<RTSP_HA1_REDACTED>`.
- Cross-check: `MD5("admin:chicony.com:<FURBO_PASS>")` == stored hash. **Verified.**

RTSP user `admin`, realm `chicony.com`, password `<FURBO_PASS>` — written to `.env`
(git-ignored). Per-device value; do not commit.

Privacy premise confirmed independently: in the UniFi panel the camera's outbound
(cloud/P2P phone-home) is blocked at the IoT VLAN firewall — no WAN egress.

**Phase 0 status: COMPLETE** — web + RTSP credentials recovered and verified.

### Phase F blocked — RTSP library is a different build (2026-12-06)

- `ffprobe` DESCRIBE with the real password → **401** on the stock library (expected).
- **`libamprotocol-rtsp.so.2.0.0` md5 = `8fa841beac219b225bce5c3dbd6c8428`**, NOT the
  freeFurbo guide's `ecd72214e238f4635c8894f078177f35`. **The guide's Phase-F patch
  table does not apply to this firmware.** Pre-flight (`scratch/verify_before_patch.py`,
  no writes) read the current bytes:
  - `0x81f8` = `2d e9 f0 4f` ✓ (authenticate prologue, same place)
  - `0x4544` / `0x4842` = `d4 f8 48 01` ✗ (guide expects `f8 d0 90 15`) — offsets shifted
  - `0x43d2/44ba/474e/4830` = `fd f7 ..` (BL instrs, targets unverified on this build)
- Conclusion: need to pull THIS `.so` and disassemble it (capstone `CS_MODE_THUMB`) to
  locate, for this build: the loopback `strncmp` gates, the dead-field NULL checks, and
  `authenticate`, then compute fresh offsets/bytes. The guide's Phase E extract method
  (copy lib into `/webSvr/web/`, download via the login, delete the copy) still applies.
- Also TODO: the `dd` byte-write via `ldc.cgi` needs correct escaping for this device's
  `printf`/double-`sh` (test write landed the literal string, not the bytes).

### Phase F applied — RTSP library patched for this build (2026-12-06)

Reverse-engineered the patch for build md5 `8fa841..` (not the guide's). Extracted the
`.so` (web-root copy → download → delete, `scratch/extract_lib.so`), disassembled it
(capstone Thumb, `scratch/analyze.py`). Findings: the four loopback `strncmp("127.0.0.1")`
gates sit at the SAME offsets as the guide (`0x43d2/0x44ba/0x474e/0x4830`), and
`authenticate` at `0x81f8` matches too; but the guide's `0x4544/0x4842` NULL-field patches
do NOT apply — on this build the NULL checks are inside `authenticate`, so forcing it to
return 1 covers them. **5 patches, not 7.**

Applied with `scratch/apply_patch.py` (per-write read-back verify, aborts on mismatch).
Write primitive: `printf '\xNN..'|dd of=LIB bs=1 seek=OFF conv=notrunc` via ldc.cgi
(validated on /tmp first, `scratch/test_write.py`). No file backup (owner's choice).
Original bytes recorded for manual revert:

| offset | original | patched | effect |
|--------|----------|---------|--------|
| 0x81f8 | `2d e9 f0 4f` | `01 20 70 47` | authenticate → return 1 |
| 0x43d2 | `fd f7 2c ef` | `00 20 00 bf` | loopback gate 1 (blx strncmp) |
| 0x44ba | `fd f7 b8 ee` | `00 20 00 bf` | loopback gate 2 |
| 0x474e | `fd f7 6e ed` | `00 20 00 bf` | loopback gate 3 |
| 0x4830 | `fd f7 fc ec` | `00 20 00 bf` | loopback gate 4 |

### Phase 4 (HomeKit via Scrypted) — removed, not wanted (2026-12-06)

Stood up Scrypted, then removed it the same day at the user's call ("don't want another
app"). Rationale: with HKSV off (no iCloud, per the local-only goal), Scrypted only adds
"camera shows up in the Apple Home app / Siri" — no recording or detection that Frigate
isn't already doing locally, at the cost of another service + attack surface and a
cross-VLAN mDNS headache (Apple TV on <APPLETV_IP> vs host on <HOST_SUBNET>). Fully torn down:
container, `config/scrypted` volume, `~/scrypted.env`, and the compose service.
**Decision: HomeKit is out of scope for this build — do not re-propose it.**

### Phase 5 — remote access already solved by the host's Tailscale (2026-12-06)

The <HOST> is already a tailnet node (`<TAILNET_HOST_IP>`, MagicDNS `<HOST>`), and
so are the user's other devices (<IPAD>, <IPHONE>, <WORKSTATION> — all `<TAILNET_USER>@`). All
services answer over the tailnet, from anywhere, bypassing the VLAN routing AND UFW:

| Service | URL |
|---|---|
| go2rtc live view | `http://<HOST>:1984` |
| Frigate | `http://<HOST>:5000` |
| Scrypted | `https://<HOST>:10443` |

Key: **UFW does not block the `tailscale0` interface**, so Scrypted (host-networked,
blocked on the LAN IP `<HOST_IP>:10443` the whole time) is reachable over the tailnet.
Use the tailnet IP/name, not the LAN IP, from any device. The compose `tailscale` service
(Phase 5) is therefore redundant — the host node already provides remote access; skip it
unless we later want the furbo stack as its own isolated tailnet node.

### Fixed IP: camera now <CAMERA_IP> (2026-12-06)

DHCP reservation in UniFi (MAC `<CAMERA_MAC>`) → `<CAMERA_IP>`. Rebooted the camera
(via CGI) to renew its lease; `.90` released, `.40` live. go2rtc.yaml now uses
`${FURBO_IP}` (from `.env`, set to `<CAMERA_IP>`) so an IP change is a one-liner.
Verified: direct ffprobe at .40 = video+audio; go2rtc restream h264 1080p+aac; Frigate
reconnected (by container name, unaffected by the IP).

**Lesson:** after editing `.env`, `docker restart <svc>` does NOT reload it — the
container keeps its original env, so go2rtc kept dialing the old `.90` and timed out.
Use `docker compose up -d [--force-recreate] <svc>` to pick up `.env`/compose changes.

### Phase 2 — Frigate NVR working (2026-12-06)

Container `furbo-frigate`, UI `http://<HOST_IP>:5000`. Recording 7-day continuous
(`record.retain {days:7, mode:all}`), alerts/detections + snapshots 30 days. Objects
person+dog on the 360p substream (CPU detector), bark via audio detection. Confirmed:
camera 5.1 fps / detect 4.7 fps, audio_rms present, recordings accumulating in
`media/frigate/recordings`.

Storage (measured): stream0 ~1.03 Mbps → ~11 GB/day; 7-day continuous ≈ 78 GB; events
30 days ~tens of GB. 1.7 TB free. (Decided against a 1fps archive — full H.264 is cheap
enough that longer full-detail retention beats a lossy timelapse.)

**Networking lesson (important for all later phases):** the host firewall blocks
container→host traffic, so a container CANNOT reach go2rtc via the host IP
(<HOST_IP>) or the docker gateway — both time out. Fix: run services on the shared
compose bridge (`furbo-local_default`) and reference each other by **container name**
(Frigate → `rtsp://furbo-go2rtc:8554/furbo`). go2rtc moved OFF host networking to the
bridge with port mappings (1984/8554/8555) for LAN access; WebRTC needs
`webrtc.candidates: [<HOST_IP>:8555]` in go2rtc.yaml since it's NAT'd now. Scrypted
(Phase 4) will have the same host-firewall constraint — keep it on the bridge too, or
it won't reach go2rtc.

### Phase 1 — go2rtc restream working (2026-12-06)

Container `furbo-go2rtc` (host networking). View at `http://<HOST_IP>:1984` →
`stream.html?src=furbo` (MSE) / `webrtc.html?src=furbo`. Restream confirmed h264
1920x1080 + aac; snapshot `/api/frame.jpeg?src=furbo` returns a 141 KB JPEG.

Two gotchas (cost us a few iterations):
- **go2rtc's native RTSP client negotiates AUDIO-ONLY with this camera** (snapshot 200
  but 0 bytes; logs `codecs not matched … audio:AAC => video:…`). Fix: pull via ffmpeg —
  `furbo: "ffmpeg:rtsp://admin:${FURBO_PASS}@…/stream0#video=copy#audio=copy"`. Direct
  ffmpeg always demuxed both tracks fine; the camera itself was never the problem.
- **The mounted `config/go2rtc/go2rtc.yaml` is read only at startup.** Editing it +
  `docker compose up -d` does NOT reload (no image/env change → container not recreated).
  Must `docker restart furbo-go2rtc` after a config edit.

Password stays in `.env` only (`${FURBO_PASS}` substitution); keep one consumer
(go2rtc) on the camera — it caps at ~5 RTSP clients.

---

Rebooted to load the patched library. **While patched, RTSP accepts any credentials —
keep the camera firewalled on the IoT VLAN, never port-forward.** Manual revert (if ever):
write the original bytes back at each offset and reboot.

**VERIFIED WORKING (2026-12-06):** camera back ~10s after reboot. `ffprobe` DESCRIBE over
`rtsp://admin:…@<CAMERA_IP>:554/stream0` → SDP `h264 1920x1080` + `aac`. One-frame grab
pulled a real 1920×1080 JPEG (133 KB, `scratch/probe.jpg`) — **video + audio flowing
locally.** Encoder was running without a Phase-H start. `FURBO_RTSP_PATH=/stream0`
confirmed. Phase 0 + firmware patch complete; ready for Phase 1 (go2rtc).

### Next
- [ ] Clone + study reference repos (done, see reference/).
- [ ] Capture camera↔LAN traffic to look for creds / stream path.
- [ ] Try default/known credential sets and documented RTSP paths for this model.
- [ ] Identify firmware version; extract it to recover credentials if the traffic-capture and management-interface routes stall.
