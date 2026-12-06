#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dispense one treat on a Furbo you own: ldc.cgi -> `cec_motor toss`.

Usage:  python tools/toss_treat.py
Config: .env (FURBO_IP, FURBO_PASS). See tools/furbo_cgi.py.
Note:   fires the physical launcher (dry-fires if the hopper is empty). One treat per call.
"""
from furbo_cgi import run

if __name__ == "__main__":
    out = run("cec_motor toss")
    # cec_motor prints nothing on success; empty/clean output is normal.
    print("treat tossed" + (f" (device said: {out})" if out else ""))
