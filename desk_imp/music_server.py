#!/usr/bin/env python3
"""Play an original piano piece on the board speaker.

Speech keeps the speaker through a shared mix. This process only opens
the music half of that mix, and only while a piece is playing.
"""

import glob
import json
import os
import random
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 8766
SYNTH = "/root/desk_imp/music_synth"
LIBRARY = "/root/desk_imp/music"
VOICE = "/root/desk_imp/voice"
FLAG = "/tmp/desk_imp_music"
HOLD = "/tmp/desk_imp_music_hold"
DEVICE = "music_out"
HARNESS_LOG = "/maixapp/modelbest/current/apps/map_omni_cam2/o5_harness_rs.log"

MOODS = {
    "calm": "一段舒缓的钢琴，已经开始了。",
    "evening": "一段安静的夜曲，已经开始了。",
    "bright": "一段明快的钢琴，已经开始了。",
}

_lock = threading.Lock()
_proc = None
_say_proc = None


def _set_flag(text):
    if text:
        with open(FLAG, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        try:
            os.remove(FLAG)
        except OSError:
            pass


def _stop_locked():
    global _proc
    proc = _proc
    _proc = None
    _set_flag("")
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        proc.terminate()


def _watch(proc):
    proc.wait()
    with _lock:
        global _proc
        if _proc is proc:
            _proc = None
            _set_flag("")


def _piece_path(mood):
    os.makedirs(LIBRARY, exist_ok=True)
    path = os.path.join(LIBRARY, mood + ".wav")
    if os.path.isfile(path) and os.path.getsize(path) > 1000:
        return path
    made = subprocess.run([SYNTH, mood, path], timeout=20)
    if made.returncode == 0 and os.path.isfile(path):
        return path
    return None


def play(mood):
    if mood not in MOODS:
        mood = "calm"
    with _lock:
        _stop_locked()
        path = _piece_path(mood)
        if not path:
            return {"ok": False, "say": "这首没写成，稍后再试。"}
        proc = subprocess.Popen(
            ["aplay", "-D", DEVICE, "-q", path],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        global _proc
        _proc = proc
        _set_flag(mood)
        try:
            os.remove(HOLD)
        except OSError:
            pass
        threading.Thread(target=_watch, args=(proc,), daemon=True).start()
    return {"ok": True, "mood": mood, "playing": True, "say": MOODS[mood]}


def say(clip):
    """Speak a prepared line without touching the music flag."""
    if clip != "pickup":
        return {"ok": False, "say": "没有这句。"}
    paths = sorted(glob.glob(os.path.join(VOICE, "pickup_*.wav")))
    paths = [path for path in paths if os.path.getsize(path) > 1000]
    if not paths:
        return {"ok": False, "say": "这句话还没准备好。"}
    with _lock:
        global _say_proc
        if _say_proc is not None and _say_proc.poll() is None:
            return {"ok": True, "playing": True, "skipped": True}
        proc = subprocess.Popen(
            ["aplay", "-D", DEVICE, "-q", random.choice(paths)],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        _say_proc = proc
    return {"ok": True, "playing": True, "say": "感受到。"}


def stop():
    with _lock:
        _stop_locked()
        with open(HOLD, "w", encoding="utf-8") as handle:
            handle.write("1")
    return {"ok": True, "playing": False, "say": "好，音乐停下了。"}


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

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeError):
            return {}

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"ok": os.path.isfile(SYNTH), "playing": os.path.exists(FLAG)})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        body = self._json()
        if self.path.startswith("/play"):
            self._send(200, play(str(body.get("mood") or "calm")))
            return
        if self.path.startswith("/stop"):
            self._send(200, stop())
            return
        if self.path.startswith("/say"):
            self._send(200, say(str(body.get("clip") or "")))
            return
        self._send(404, {"error": "not found"})


def _mood_from(line):
    if any(word in line for word in ("夜曲", "晚上", "深夜")):
        return "evening"
    if any(word in line for word in ("明快", "欢快", "轻快")):
        return "bright"
    return "calm"


def _watch_speech():
    """The session sometimes drops the tool call, then only says it will play.

    When that spoken line shows up, start the piece anyway.
    """
    while True:
        try:
            with open(HARNESS_LOG, "r", encoding="utf-8", errors="replace") as handle:
                handle.seek(0, 2)
                while True:
                    pos = handle.tell()
                    line = handle.readline()
                    if not line:
                        time.sleep(0.2)
                        handle.seek(pos)
                        continue
                    if "口播回合" not in line:
                        continue
                    try:
                        if any(word in line for word in ("停下", "别放", "停止播放", "关掉音乐")):
                            stop()
                            continue
                        if "播放" in line:
                            if os.path.exists(HOLD) and "为你播放" not in line and "为姐姐播放" not in line:
                                continue
                            play(_mood_from(line))
                    except Exception:
                        continue
        except OSError:
            time.sleep(1)


def main():
    threading.Thread(target=_watch_speech, daemon=True).start()
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
