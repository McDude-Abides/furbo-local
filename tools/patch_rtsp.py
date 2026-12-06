#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Patch the RTSP library on a Furbo you own so remote clients authenticate.

The stock `libamprotocol-rtsp.so` has an `authenticate` routine + four loopback
`strncmp("127.0.0.1")` gates that reject every non-loopback client before auth, so a
correct password still 401s remotely. This neutralizes them.

⚠ BUILD-SPECIFIC. The offsets/bytes below are for firmware build
   md5 8fa841beac219b225bce5c3dbd6c8428.
   OTHER BUILDS DIFFER (e.g. gbgbgb8/furbo-rtsp's ecd72214… build uses 7 patches at
   different offsets). This script refuses to run unless the on-device md5 matches,
   unless you pass --force (then YOU have verified your own offsets by disassembling).

⚠ After patching, RTSP accepts ANY credentials. Only safe on an isolated, no-egress VLAN.
   Never port-forward. Revert = write the original bytes back + reboot.

AUTHORIZATION: a camera you own, a network you control. See README "Ethics & legal".
Config: .env (FURBO_IP, FURBO_PASS). See tools/furbo_cgi.py.
"""
import sys, time
from furbo_cgi import run

LIB = "/usr/lib/libamprotocol-rtsp.so.2.0.0"
EXPECT_MD5 = "8fa841beac219b225bce5c3dbd6c8428"

# offset -> (expected original bytes, new bytes); None = don't check original
PATCHES = [
    (0x81f8, "2d e9 f0 4f", "01 20 70 47"),  # authenticate -> return 1 (covers NULL-field checks)
    (0x43d2, "fd f7 2c ef", "00 20 00 bf"),  # loopback gate 1
    (0x44ba, "fd f7 b8 ee", "00 20 00 bf"),  # loopback gate 2
    (0x474e, "fd f7 6e ed", "00 20 00 bf"),  # loopback gate 3
    (0x4830, "fd f7 fc ec", "00 20 00 bf"),  # loopback gate 4
]

def rd(off, n):
    return run(f"od -An -tx1 -j {off} -N {n} {LIB}").split()

def wr(off, hexbytes):
    esc = "".join("\\x" + b for b in hexbytes.split())
    run(f"printf '{esc}'|dd of={LIB} bs=1 seek={off} conv=notrunc 2>/dev/null")

def main():
    force = "--force" in sys.argv
    md5 = (run(f"md5sum {LIB}").split() or [""])[0]
    print(f"on-device {LIB}\n  md5 = {md5}")
    if md5 != EXPECT_MD5 and not force:
        sys.exit(f"!! md5 != {EXPECT_MD5}. Different build — disassemble and derive your own\n"
                 f"   offsets (capstone CS_MODE_THUMB), then re-run with --force. Aborting.")

    print(f"=== patching (expected build {EXPECT_MD5}) ===")
    originals = {}
    for off, exp, new in PATCHES:
        n = len(new.split())
        cur = rd(off, n); originals[off] = " ".join(cur)
        print(f"off {off:#06x}: orig {' '.join(cur)}", end="")
        if exp and cur != exp.split():
            sys.exit(f"  !! expected {exp} — ABORT (no further writes).")
        wr(off, new)
        back = rd(off, n)
        if back != new.split():
            sys.exit(f"  !! read-back {' '.join(back)} != {new} — ABORT.")
        print(f" -> {new}  [OK]")

    print("\nOriginal bytes (keep these for manual revert):")
    for off, o in originals.items():
        print(f"  {off:#06x}: {o}")
    print("\n=== all patches verified on disk. rebooting (returns in ~60-90s) ===")
    run("reboot", settle=1)

if __name__ == "__main__":
    main()
