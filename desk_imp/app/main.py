#!/usr/bin/env python3
"""Home-screen entry for the desk imp.

The cartoon is drawn by cartoon_feeder.py. Speech, interruption and
proactive remarks stay in O5 Harness.
"""

import json
import os
import runpy
import subprocess
import sys
import time

CFG = "/root/o5_config.json"
FEEDER = "/root/desk_imp/cartoon_feeder.py"


def ensure_feeder():
    with open(CFG, "r", encoding="utf-8") as handle:
        cfg = json.load(handle)
    device = cfg.setdefault("device", {})
    if device.get("displayFeederPath") == FEEDER:
        return
    device["displayFeederPath"] = FEEDER
    tmp = CFG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(tmp, 0o600)
    os.replace(tmp, CFG)
    os.chmod(CFG, 0o600)


def _display_busy():
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        fd_dir = "/proc/%s/fd" % pid
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink("%s/%s" % (fd_dir, fd))
            except OSError:
                continue
            if target in ("/dev/fb0", "/dev/vo_layer0"):
                return True
    return False


def _home():
    for _ in range(40):
        if not _display_busy():
            break
        time.sleep(0.25)
    subprocess.call(
        ["systemctl", "start", "launcher.service"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    try:
        ensure_feeder()
        mix = "/root/desk_imp/libmusic_mix.so"
        if os.path.isfile(mix):
            os.environ["LD_PRELOAD"] = mix
        os.environ["O5_HARNESS_CONFIG"] = CFG
        sys.argv = [sys.argv[0]]
        runpy.run_path("/maixapp/apps/map_omni_cam2/main.py", run_name="__main__")
    finally:
        _home()
