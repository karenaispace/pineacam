#!/usr/bin/env python3
"""Replace the Harness camera view with Sebastian, a butler.

Frames from the Rust app are read and discarded so the pipe does not stall.
Touch on 退出, or the side Func key, leaves the app.
"""

import os
import select
import signal
import struct
import sys
import threading
import time

from maix import display, image, touchscreen

W, H = 640, 480
if len(sys.argv) >= 3:
    W, H = int(sys.argv[1]), int(sys.argv[2])

LOG = "/maixapp/modelbest/current/apps/map_omni_cam2/o5_harness_rs.log"
FONT = "/maixapp/share/font/SourceHanSansCN-Regular.otf"
PCM_STATUS = (
    "/proc/asound/card0/pcm1p/sub0/status",
    "/proc/asound/card0/pcm0p/sub0/status",
)

MUSIC_FLAG = "/tmp/desk_imp_music"
PHASES = ("connect", "queue", "listen", "talk", "play", "fail")
LABELS = {
    "connect": "连接中",
    "queue": "排队中",
    "listen": "在听",
    "talk": "在说",
    "play": "在奏",
    "fail": "连接失败",
}


def rgb(r, g, b):
    return image.Color.from_rgb(r, g, b)


BG = rgb(18, 20, 26)
SUIT = rgb(24, 28, 38)
SKIN = rgb(228, 196, 168)
HAIR = rgb(28, 24, 26)
SHIRT = rgb(236, 236, 238)
TIE = rgb(92, 18, 28)
EYE = rgb(32, 36, 44)
WHITE = rgb(248, 244, 238)
BROW = rgb(36, 30, 28)
MOUTH = rgb(146, 86, 82)
CREAM = rgb(232, 220, 196)
EXIT_BG = rgb(52, 42, 38)
# Screen rects. Touches use the same coordinates.
EXIT_RECT = (488, 14, 136, 56)
STOP_RECT = (16, 14, 136, 56)
KEY_DISPLAYTOGGLE = 431


def _load_fonts():
    image.load_font("imp_title", FONT, 46)
    image.load_font("imp_status", FONT, 36)
    image.load_font("imp_exit", FONT, 32)


def _text(img, x, y, text, color, font_name):
    try:
        img.draw_string(x, y, text, color, scale=1, thickness=-1, font=font_name)
    except Exception:
        img.draw_string(x, y, text, color, scale=1, thickness=-1)


def make_face(blink, mouth_open, phase):
    img = image.Image(W, H, image.Format.FMT_RGB888)
    img.draw_rect(0, 0, W, H, BG, thickness=-1)
    img.draw_ellipse(320, 560, 240, 210, 0, 0, 360, SUIT, thickness=-1)
    img.draw_ellipse(320, 430, 46, 90, 0, 0, 360, SHIRT, thickness=-1)
    img.draw_ellipse(250, 470, 80, 130, 0, 0, 360, SUIT, thickness=-1)
    img.draw_ellipse(390, 470, 80, 130, 0, 0, 360, SUIT, thickness=-1)
    img.draw_ellipse(320, 348, 28, 40, 0, 0, 360, SKIN, thickness=-1)
    img.draw_ellipse(292, 356, 18, 12, 0, 0, 360, TIE, thickness=-1)
    img.draw_ellipse(348, 356, 18, 12, 0, 0, 360, TIE, thickness=-1)
    img.draw_circle(320, 356, 7, TIE, thickness=-1)
    img.draw_ellipse(214, 214, 14, 26, 0, 0, 360, SKIN, thickness=-1)
    img.draw_ellipse(426, 214, 14, 26, 0, 0, 360, SKIN, thickness=-1)
    img.draw_ellipse(320, 196, 104, 124, 0, 0, 360, SKIN, thickness=-1)
    img.draw_ellipse(300, 118, 108, 58, 0, 0, 360, HAIR, thickness=-1)
    img.draw_ellipse(392, 132, 46, 36, 0, 0, 360, HAIR, thickness=-1)
    img.draw_ellipse(236, 150, 28, 34, 0, 0, 360, HAIR, thickness=-1)
    img.draw_line(246, 168, 304, 160, BROW, thickness=4)
    img.draw_line(336, 160, 394, 168, BROW, thickness=4)
    if blink:
        img.draw_line(252, 196, 304, 196, EYE, thickness=4)
        img.draw_line(336, 196, 388, 196, EYE, thickness=4)
    else:
        img.draw_ellipse(278, 198, 16, 9, 0, 0, 360, WHITE, thickness=-1)
        img.draw_ellipse(362, 198, 16, 9, 0, 0, 360, WHITE, thickness=-1)
        img.draw_circle(282, 198, 5, EYE, thickness=-1)
        img.draw_circle(366, 198, 5, EYE, thickness=-1)
    img.draw_line(320, 214, 316, 242, rgb(196, 150, 124), thickness=2)
    if mouth_open:
        img.draw_ellipse(320, 268, 16, 10, 0, 0, 360, MOUTH, thickness=-1)
    else:
        img.draw_line(300, 266, 340, 266, MOUTH, thickness=3)
    _text(img, 168, 18, "Sebastian", CREAM, "imp_title")
    _text(img, 250, 420, LABELS.get(phase, "Sebastian"), WHITE, "imp_status")
    if phase == "play":
        sx, sy, sw, sh = STOP_RECT
        img.draw_rect(sx, sy, sw, sh, EXIT_BG, thickness=-1)
        _text(img, sx + 28, sy + 8, "停止", CREAM, "imp_exit")
    ex, ey, ew, eh = EXIT_RECT
    img.draw_rect(ex, ey, ew, eh, EXIT_BG, thickness=-1)
    _text(img, ex + 28, ey + 8, "退出", CREAM, "imp_exit")
    return img


def build_frames():
    _load_fonts()
    frames = {}
    for phase in PHASES:
        for blink in (0, 1):
            for mouth in (0, 1):
                if phase != "talk" and mouth:
                    continue
                if phase == "talk" and blink:
                    continue
                frames[(phase, blink, mouth)] = make_face(bool(blink), bool(mouth), phase)
    return frames


def music_playing():
    try:
        return bool(open(MUSIC_FLAG, "r", encoding="utf-8").read().strip())
    except OSError:
        return False


def speaker_running():
    for path in PCM_STATUS:
        try:
            text = open(path, "r", encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        if "state: RUNNING" in text:
            return True
    return False


def phase_from_log():
    try:
        with open(LOG, "rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - 8000))
            tail = handle.read().decode("utf-8", "replace")
    except OSError:
        return "connect"
    mark = tail.rfind("state -> ")
    if mark < 0:
        return "connect"
    line = tail[mark:mark + 60]
    if "Failed" in line:
        return "fail"
    if "Ready" in line:
        if music_playing():
            return "play"
        return "talk" if speaker_running() else "listen"
    if "Waiting" in line:
        return "queue"
    return "connect"


_exit_sent = False


def stop_music():
    try:
        import urllib.request
        urllib.request.urlopen("http://127.0.0.1:8766/stop", data=b"{}", timeout=0.6)
    except Exception:
        pass


def request_exit():
    global _exit_sent
    if _exit_sent:
        return
    _exit_sent = True
    try:
        os.kill(os.getppid(), signal.SIGTERM)
    except OSError:
        pass


def _watch_exit():
    try:
        ts = touchscreen.TouchScreen()
    except Exception:
        ts = None
    try:
        key_fd = os.open("/dev/input/event0", os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        key_fd = None
    event = struct.Struct("qqHHi")
    ex, ey, ew, eh = EXIT_RECT
    while not _exit_sent:
        if key_fd is not None:
            readable, _, _ = select.select([key_fd], [], [], 0)
            if readable:
                try:
                    data = os.read(key_fd, 24 * 16)
                except OSError:
                    data = b""
                for offset in range(0, len(data) - 23, 24):
                    _sec, _usec, etype, code, value = event.unpack_from(data, offset)
                    if etype == 1 and code == KEY_DISPLAYTOGGLE and value == 1:
                        if music_playing():
                            stop_music()
                            continue
                        request_exit()
                        return
        if ts is not None:
            try:
                hit = ts.available(0) and ts.read()
            except Exception:
                hit = None
            if hit and len(hit) >= 3 and hit[2]:
                x, y = hit[0], hit[1]
                if music_playing():
                    sx, sy, sw, sh = STOP_RECT
                    if sx <= x <= sx + sw and sy <= y <= sy + sh:
                        stop_music()
                        continue
                if ex <= x <= ex + ew and ey <= y <= ey + eh:
                    request_exit()
                    return
        time.sleep(0.05)


def main():
    print("[cartoon_feeder] drawing", file=sys.stderr, flush=True)
    frames = build_frames()
    threading.Thread(target=_watch_exit, daemon=True).start()
    print("[cartoon_feeder] ready", file=sys.stderr, flush=True)
    disp = None
    last_error = None
    for _ in range(20):
        try:
            disp = display.Display(width=W, height=H)
            break
        except Exception as exc:
            last_error = exc
            time.sleep(0.25)
    if disp is None:
        raise last_error
    frame_len = W * H * 3
    raw = sys.stdin.buffer
    phase = "connect"
    last_check = 0.0
    try:
        while True:
            hdr = raw.read(4)
            if not hdr or len(hdr) < 4:
                break
            (ln,) = struct.unpack("<I", hdr)
            remain = ln
            while remain > 0:
                chunk = raw.read(min(remain, 1 << 20))
                if not chunk:
                    return
                remain -= len(chunk)
            if ln != frame_len:
                continue
            now = time.time()
            if now - last_check > 0.2:
                phase = phase_from_log()
                last_check = now
            blink = 1 if phase != "talk" and (now % 4.2) > 4.0 else 0
            mouth = int(now * 8) % 2 if phase == "talk" else 0
            disp.show(frames[(phase, blink, mouth)])
    finally:
        try:
            import urllib.request
            urllib.request.urlopen("http://127.0.0.1:8766/stop", data=b"{}", timeout=0.4)
        except Exception:
            pass
        try:
            disp.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
