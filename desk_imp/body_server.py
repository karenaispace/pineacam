#!/usr/bin/env python3
"""Body tool for the desk imp.

Reads the onboard IMU only. Camera, microphone and speaker stay with O5 Harness.
"""

import json
import math
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from maix import comm, ext_dev

# Importing maix starts the "waiting for a terminal" screen. This process
# only reads the IMU, so hand that screen back immediately.
try:
    comm.rm_default_comm_listener()
except Exception:
    pass

HOST = "127.0.0.1"
PORT = 8765
WINDOW_S = 8.0

HINTS = {
    "still": "身体没什么特别的，按画面里的情况说话。",
    "tilted": "被歪着放，可以轻轻吐槽一下姿势。",
    "picked_up": "被人拿起来了。先说感受到，再跟姐姐说一句。",
    "shaken": "刚被摇晃了，用一句很短的话抱怨。",
    "face_down": "被扣在桌面上，说你要睡觉了，然后少说话。",
}


def _mag(v):
    return math.sqrt(sum(x * x for x in v))


def _angle(a, b):
    na = _mag(a) or 1.0
    nb = _mag(b) or 1.0
    dot = sum(x * y for x, y in zip(a, b)) / (na * nb)
    dot = max(-1.0, min(1.0, dot))
    return math.degrees(math.acos(dot))


class Body:
    def __init__(self):
        self.imu = None
        self.lock = threading.Lock()
        self.rest = (0.0, 0.0, 9.8)
        self.recent = []
        self.last = {"event": "still", "angle_from_rest_deg": 0.0, "acc_mps2": 0.0, "gyro_dps": 0.0}
        self._latched = False
        self._lift = 0
        self._settle = 0
        self._open()
        self.calibrate()
        threading.Thread(target=self._loop, daemon=True).start()

    def _open(self):
        last_error = None
        for _ in range(5):
            try:
                self.imu = ext_dev.imu.IMU(
                    "lsm6dsowtr",
                    i2c_bus=1,
                    addr=107,
                    mode=ext_dev.imu.Mode.DUAL,
                    block=True,
                )
                time.sleep(0.3)
                self.imu.read()
                return
            except Exception as exc:
                last_error = exc
                time.sleep(0.5)
        raise RuntimeError("IMU open failed: %s" % last_error)

    def _sample(self):
        data = self.imu.read()
        ax, ay, az = float(data[0]), float(data[1]), float(data[2])
        gx, gy, gz = float(data[3]), float(data[4]), float(data[5])
        return (ax, ay, az), (gx, gy, gz)

    def calibrate(self):
        accs = []
        for _ in range(10):
            acc, _gyro = self._sample()
            accs.append(acc)
            time.sleep(0.05)
        rest = tuple(sum(s[i] for s in accs) / len(accs) for i in range(3))
        with self.lock:
            self.rest = rest
            self.recent.clear()
        return rest

    def _classify(self, acc, gyro):
        acc_m = _mag(acc)
        gyro_m = _mag(gyro)
        with self.lock:
            ang = _angle(acc, self.rest)
        if gyro_m > 120 or acc_m > 16 or acc_m < 4:
            event = "shaken"
        elif ang > 140:
            event = "face_down"
        elif ang > 40 and gyro_m > 20:
            event = "picked_up"
        elif ang > 30:
            event = "tilted"
        else:
            event = "still"
        return event, ang, acc_m, gyro_m

    def _loop(self):
        while True:
            try:
                acc, gyro = self._sample()
                event, ang, acc_m, gyro_m = self._classify(acc, gyro)
                now = time.time()
                announce = False
                with self.lock:
                    if event != "still":
                        self.recent.append((now, event))
                    self.recent = [(t, e) for t, e in self.recent if now - t < WINDOW_S]
                    self.last = {
                        "event": event,
                        "angle_from_rest_deg": round(ang, 1),
                        "acc_mps2": round(acc_m, 2),
                        "gyro_dps": round(gyro_m, 1),
                    }
                    announce = self._picked_up(ang, acc_m, gyro_m)
                if announce:
                    self._announce()
            except Exception as exc:
                with self.lock:
                    self.last = {"event": "still", "error": str(exc)}
            time.sleep(0.05)

    def _picked_up(self, ang, acc_m, gyro_m):
        """Fire once when it leaves the desk pose, then wait until it is set down."""
        moving = gyro_m > 30 or abs(acc_m - 9.8) > 2.2
        off_desk = ang > 28
        if self._latched:
            if ang < 15 and not moving:
                self._settle += 1
                if self._settle >= 20:
                    self._latched = False
                    self._settle = 0
                    self._lift = 0
            else:
                self._settle = 0
            return False
        if off_desk or (moving and ang > 18):
            self._lift += 1
        else:
            self._lift = 0
        if self._lift >= 4 and off_desk:
            self._latched = True
            self._lift = 0
            self._settle = 0
            return True
        return False

    def _announce(self):
        if not os.popen("pidof o5-harness-rs").read().strip():
            return
        try:
            urllib.request.urlopen(
                "http://127.0.0.1:8766/say",
                data=b'{"clip":"pickup"}',
                timeout=0.8,
            )
        except Exception:
            pass
        try:
            with open("/tmp/desk_imp_pickup.log", "a", encoding="utf-8") as handle:
                handle.write("%s picked_up\n" % time.strftime("%H:%M:%S"))
        except OSError:
            pass

    def snapshot(self):
        with self.lock:
            last = dict(self.last)
            recent = [e for _t, e in self.recent]
        notable = last.get("event", "still")
        for name in ("shaken", "picked_up", "face_down", "tilted"):
            if name in recent:
                notable = name
                break
        return {
            "event": notable,
            "current": last.get("event", "still"),
            "say": HINTS.get(notable, HINTS["still"]),
            "angle_from_rest_deg": last.get("angle_from_rest_deg"),
            "acc_mps2": last.get("acc_mps2"),
            "gyro_dps": last.get("gyro_dps"),
        }


BODY = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"ok": BODY is not None})
            return
        if self.path.startswith("/body"):
            self._send(200, BODY.snapshot())
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        self._read_body()
        if self.path.startswith("/body"):
            self._send(200, BODY.snapshot())
            return
        if self.path.startswith("/calibrate"):
            rest = BODY.calibrate()
            self._send(200, {"ok": True, "rest": [round(x, 3) for x in rest], "say": "这个姿势我记住了。"})
            return
        self._send(404, {"error": "not found"})


def main():
    global BODY
    BODY = Body()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
