# Furbo 2.5T / 3 — device API & command reference

Everything discovered while bringing this camera local: the control CGI, the auth scheme,
on-device commands, credential locations, and the RTSP firmware patch. All of it is
exercised on **a camera you own**, on an isolated network, building on public CVEs and the
prior research credited at the bottom.

Secrets below are shown as `<PLACEHOLDER>`; real values live in your `.env` /
`docs/LOCAL-NOTES.md` (git-ignored).

---

## 1. Hardware / OS
- SoC: Ambarella S2L-class; board id `S2LM_FURBO25`. ARM Cortex-A9, 32-bit, Thumb-2.
- Linux; WiFi only (`wlan0`) — the USB port is power/data-disabled, network is the only interface.
- Flash (survives reboot):
  - `/` — `ubi0:rootfs` UBIFS (~92 MB) — firmware, binaries, the patched RTSP lib.
  - `/dev/adc` — `ubi1_0` UBIFS (~100 MB) — config/state, incl. the RTSP password node.
- RAM-only (wiped on reboot): `/tmp`, `/run`, `/var/*`, `/webSvr/logs`.
- **No SD card, no large partition — the camera never records; it only streams.**

## 2. Network surface
| Port | Service | Notes |
|---|---|---|
| 53  | DNS  | open (legacy cloud-setup resolver) |
| 80  | HTTP | lighttpd 1.4.40; digest realm `ambarella`; **jams under load — avoid** |
| 443 | HTTPS| same lighttpd; expired Ambarella sample cert (ignore); **use this** |
| 554 | RTSP | digest realm `chicony.com`; `OPTIONS` ok, `DESCRIBE` → 401 until patched |

## 3. Authentication
Digest auth everywhere. Two quirks:
- **Web realm quirk:** the server *challenges* with realm `ambarella`, but credentials are
  computed and sent against realm **`ycam.com`**. The factory web account is
  `admin` / `admin`, i.e. `HA1 = MD5("admin:ycam.com:admin")`.
- **RTSP:** user `admin`, realm `chicony.com`, per-device password (`<FURBO_PASS>`).

Credential files on the device (read via the control CGI, §4):
| Path | Contents |
|---|---|
| `/etc/Account.txt` | `admin:0:<FURBO_PASS>` |
| `/dev/adc/furbo2_rtsp.password` | `<FURBO_PASS>` (no newline) |
| `/etc/webpass.txt` | `admin:chicony.com:<MD5(admin:chicony.com:FURBO_PASS)>` |

## 4. Control CGI — `ldc.cgi` command injection (CVE-2021-32452)
The web CGI `ldc.cgi` passes its `mode` parameter into a shell unsanitized. Authenticated
as `admin` (realm `ycam.com`), this yields **root** command execution:

```
GET /cgi-bin/ldc.cgi?mode=;<url-encoded shell command>;
```

- `id` → `uid=0(root)`.
- HTTPS (:443) only — :80 jams.
- Responses may come back `HTTP 500` or time out **but still execute**; pace requests and
  re-read state rather than retrying blindly.
- Output is the command's stdout (filter the CGI's own `test_ldc` / `unknown option` noise).

Runner: [`tools/furbo_cgi.py`](../tools/furbo_cgi.py) — `run("<cmd>")` → cleaned stdout.
Available on-device: `od printf dd wget curl nc base64 busybox reboot` and the SDK tools below.

## 5. On-device commands discovered
### Treat toss — `cec_motor`
```
cec_motor toss      # dispenses one treat (dry-fires if the hopper is empty)
```
Its only function is `toss`. One treat per call. Wrapper: [`tools/toss_treat.py`](../tools/toss_treat.py).

### Audio playback — `cec_test_audio_playback`
Plays audio to the speaker. Takes `--client_id <n>` / `audio_channel <n>` and reads a
hardcoded `g711a_8000_16_0.wav` (**G.711 A-law, 8 kHz, mono**). Invoked naively it blocks —
it needs the audio service pipeline + a valid client/channel. Driving it locally is the
open problem for two-way "talk" (§7).

### SDK test tools (in `/usr/bin`, from `ls`)
`apps_launcher`, `cec_motor`, `cec_test_audio_capture/playback/streaming`,
`cec_test_video_streaming`, `test_{audio,image,media_dyn,playback,event,hibernation,efm_src}_service_air_api`,
`test_oryx_{adevice,audio_capture,record,playback,playback_new,video_control,video_edit,video_reader,file_sink,data_export,signature_and_verify}`,
`test_mp4_{combine,fixer,parser,split}`, `test_api_helper`, `test_event_plugin`.
The `*_air_api` tools are the SDK service controllers; `cec_*` are the device peripherals.

## 6. RTSP: stream paths & the firmware patch
### Stream paths
- `/stream0` — 1920×1080 H.264 + AAC (main).
- `/stream2` — ~640×360 (substream; used for detection).

### Why remote RTSP fails on stock firmware
`/usr/lib/libamprotocol-rtsp.so.2.0.0` contains an `authenticate` routine plus four
`strncmp(..., "127.0.0.1")` **loopback gates** that reject every non-loopback client
*before* auth. So a correct password still gets a 401 from any remote client.

### The patch (⚠ build-specific)
Patch table below is for build **md5 `8fa841beac219b225bce5c3dbd6c8428`**. A different
firmware build (e.g. the one in `gbgbgb8/furbo-rtsp`, md5 `ecd72214…`) has *different*
offsets and uses 7 patches — **do not apply these bytes blind; disassemble your own `.so`
first** (capstone `CS_MODE_THUMB`; in this ELF vaddr == file offset).

| offset | original | patched | effect |
|--------|----------|---------|--------|
| `0x81f8` | `2d e9 f0 4f` | `01 20 70 47` | `authenticate` → `return 1` (also covers the in-function NULL-field checks) |
| `0x43d2` | `fd f7 2c ef` | `00 20 00 bf` | loopback gate 1 (`blx strncmp`) → no-op |
| `0x44ba` | `fd f7 b8 ee` | `00 20 00 bf` | loopback gate 2 |
| `0x474e` | `fd f7 6e ed` | `00 20 00 bf` | loopback gate 3 |
| `0x4830` | `fd f7 fc ec` | `00 20 00 bf` | loopback gate 4 |

On the `ecd72214…` build the two extra patches are NULL-field checks at `0x4544`/`0x4842`
that are *outside* `authenticate`; on this build those checks live *inside* `authenticate`,
so forcing it to return 1 subsumes them — **5 patches, not 7.**

### Extract → patch → verify (method)
1. **Extract:** copy the `.so` into the web root (`/webSvr/web/`), download it via the
   authenticated login, delete the copy. (A read; no writes.)
2. **Disassemble** locally and derive offsets for your build.
3. **Write** each patch through the CGI, then read back and byte-compare; abort on any
   mismatch. Write primitive (escaping matters — single backslash):
   ```
   printf '\xNN\xNN...' | dd of=<lib> bs=1 seek=<offset> conv=notrunc
   ```
4. **Reboot** (`reboot` via CGI) and re-test with `ffprobe`.

Tool: [`tools/patch_rtsp.py`](../tools/patch_rtsp.py) (does the record→write→read-back→verify loop).

> ⚠ **After patching, RTSP accepts *any* credentials.** Only safe behind an isolated,
> no-egress VLAN. Never port-forward. Revert by writing the original bytes back + reboot.

## 7. Two-way audio ("talk") — unsolved locally
The vendor app streamed phone-mic audio to the speaker over **TUTK P2P** (cloud-brokered;
see `furbo_p2p.py talk` in `willbeeching/ha-furbo`). That path depends on the vendor cloud
we firewalled off. The local alternative is the on-device audio service
(`cec_test_audio_playback` / the `oryx` audio pipeline), which still needs reverse
engineering. See [ROADMAP](../ROADMAP.md).

## Credits / prior work
- **gbgbgb8/furbo-rtsp** — the RTSP-library patch method and the realm quirk (different build).
- **Somerset-Recon/furbo-research** — CVE-2021-32452 (ldc.cgi) and CVE-2020-24918 (RTSP) analysis.
- **willbeeching/ha-furbo** — the TUTK P2P protocol and Home Assistant integration.

This document adds: the patch derivation for the `8fa841…` build (5 patches), the
`cec_motor toss` treat command, the audio-tool enumeration, and the end-to-end local
pipeline. See [ROADMAP](../ROADMAP.md) §Upstream for what to contribute back.
