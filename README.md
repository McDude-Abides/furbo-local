# furbo-local

Run a **Furbo 2.5T / Furbo 3** dog camera entirely on your own network — no vendor
cloud, no account, no phone-home — with local live view, NVR recording, person/dog/bark
detection, remote treat-tossing, and remote access over Tailscale.

> **Why:** own your camera's video locally — full stop. The feed and recordings should
> live on hardware you control, not a vendor's servers. (This particular model's
> cloud/P2P path happens to terminate in China, but the driver here is local ownership,
> not where the servers sit.) This project rebuilds the camera's useful functions as
> local services so it works the way it should, with all data staying on your hardware.

## Status — working

| Capability | How | State |
|---|---|---|
| Local RTSP (no cloud) | firmware RTSP library patched for remote auth | ✅ |
| Live view | `go2rtc` restream (RTSP / WebRTC / HLS) | ✅ |
| NVR + detection | `Frigate` — 7-day continuous, 30-day events, person/dog + bark | ✅ |
| Remote access | Tailscale (no port-forwarding) | ✅ |
| Treat toss | on-device `cec_motor toss` via the control CGI | ✅ |
| Two-way audio ("talk") | — | ⏳ see [ROADMAP](ROADMAP.md) |
| Phone app for non-technical users | — | ⏳ see [ROADMAP](ROADMAP.md) |

Two containers run the whole thing (`go2rtc` + `Frigate`); everything is local and
reachable from your phone over your tailnet.

## The device
- **Model:** Furbo 2.5T / Furbo 3 (Chicony ODM, Ambarella S2L-class SoC, ARM Cortex-A9 Linux).
- **No local storage:** the camera has no SD card and only ~100 MB of config flash — it
  never records; it only streams. All recording happens on your host.
- **Everything is digest-gated:** web (80/443, realm `ambarella`) and RTSP (554, realm
  `chicony.com`) both require credentials. Recovering them is the Phase 0 gate — see
  [`docs/device-api.md`](docs/device-api.md).

## Quickstart
```bash
cp .env.example .env          # fill in your camera IP + recovered creds
docker compose up -d go2rtc                 # live view  → :1984
docker compose --profile phase2 up -d frigate   # NVR     → :5000
```
Phase 0 (recovering credentials) and the RTSP firmware patch are prerequisites and are
documented in [`docs/device-api.md`](docs/device-api.md) and [`docs/runbook.md`](docs/runbook.md).

## Layout
- `docker-compose.yml` — the local stack.
- `config/` — per-service config (`go2rtc`, `frigate`). Secrets come from `.env`.
- `tools/` — small scripts for the device: the control-CGI runner, the RTSP patcher, treat toss.
- `docs/` — architecture, the recon log, and the full device API/command reference.
- `ROADMAP.md` — what's next (phone app, two-way audio, upstream contributions).

## Ethics & legal
This is interoperability / right-to-repair work on **a camera you own**, on an isolated
network you control, building on already-public CVEs (CVE-2021-32452, CVE-2020-24918) and
prior public research (see [`docs/device-api.md`](docs/device-api.md) credits). It
recovers *your own* device's credentials and re-enables a local RTSP path the hardware is
already capable of. **Do not** use any of this against devices you do not own. The camera
stays on an isolated VLAN with no inbound from the internet and is never port-forwarded;
remote access is Tailscale-only. No vendor branding, accounts, or servers are impersonated
or involved.

## Security note
While the RTSP library is patched, RTSP accepts any credentials — this is only safe
because the camera is firewalled on an isolated IoT VLAN with no WAN egress and no inbound.
Never port-forward it.

## License
Copyright (C) 2026 McDude-Abides.

This project is free software: you can redistribute it and/or modify it under the terms of
the **GNU Affero General Public License, version 3 or later** (AGPL-3.0-or-later) — see
[`LICENSE`](LICENSE). It is distributed WITHOUT ANY WARRANTY. Notably, under AGPL §13, if
you run a modified version as a network-accessible service, you must offer that service's
users the corresponding source of your modified version.

Third-party research cloned under `reference/` is git-ignored and **not** redistributed
here; it keeps its own terms (see the credits in [`docs/device-api.md`](docs/device-api.md)).
