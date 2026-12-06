# tools

Small scripts for a Furbo 2.5T/3 **you own**. All read config from `.env` (never hardcode
secrets) and talk to the camera's control CGI. See [`../docs/device-api.md`](../docs/device-api.md)
for how each works, and the repo README's "Ethics & legal" section for authorization.

| Script | What it does |
|---|---|
| `furbo_cgi.py` | Library + CLI: `run("<cmd>")` → root shell output via `ldc.cgi` (CVE-2021-32452). `python tools/furbo_cgi.py id` |
| `toss_treat.py` | Dispense one treat: `cec_motor toss`. |
| `patch_rtsp.py` | Patch the RTSP library so remote clients authenticate. **Build-specific — refuses to run unless the on-device md5 matches; disassemble your own build otherwise.** |

Setup:
```bash
cp .env.example .env     # fill in FURBO_IP, FURBO_PASS, ...
python tools/toss_treat.py
```
No third-party dependencies (standard library only).
