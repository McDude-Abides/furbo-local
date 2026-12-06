# furbo-control (Phase 3 — not built yet)

Planned backend for the non-technical phone app (see [`../../ROADMAP.md`](../../ROADMAP.md)):
serves the single-screen PWA and exposes local endpoints that drive the camera via the
control CGI —

- `POST /treat` → `cec_motor toss` (mechanism works today; see `tools/toss_treat.py`).
- `POST /talk`  → stream audio to the speaker (blocked on local two-way audio; ROADMAP §2).

`docker-compose.yml` already has a profile-gated `furbo-control` service pointing here
(`build: ./services/furbo-control`, port `:8099`). Empty until the app phase.
