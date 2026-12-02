"""Real-time QR code reader for webcam, phone cameras, video files and network streams.

Detection uses OpenCV's WeChat QR detector (a small local CNN, in ./models) and
falls back to OpenCV's classic QRCodeDetectorAruco when the models are missing.

Examples:
    uv run qr_reader.py                       # default camera (built-in FaceTime cam)
    uv run qr_reader.py --list                # list available cameras (incl. iPhone Continuity Camera)
    uv run qr_reader.py --source 1            # use camera index 1
    uv run qr_reader.py --source clip.mp4     # read a video file
    uv run qr_reader.py --source rtsp://192.168.0.10:8554/live   # stream from another device
    uv run qr_reader.py --source http://192.168.0.10:8080/video  # e.g. IP Webcam app on Android

Press q / Esc in the preview window to quit.
"""

from __future__ import annotations

import argparse
import csv
import os
import shutil
import subprocess
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import cv2
import numpy as np

MODELS = Path(__file__).parent / "models"


def build_detector():
    files = [MODELS / n for n in ("detect.prototxt", "detect.caffemodel", "sr.prototxt", "sr.caffemodel")]
    if all(f.exists() for f in files):
        det = cv2.wechat_qrcode_WeChatQRCode(*map(str, files))

        def detect(frame):
            texts, points = det.detectAndDecode(frame)
            return [(t, p.reshape(-1, 2)) for t, p in zip(texts, points) if t]

        return detect, "WeChat CNN"

    det = cv2.QRCodeDetectorAruco()

    def detect(frame):
        ok, texts, points, _ = det.detectAndDecodeMulti(frame)
        if not ok or points is None:
            return []
        return [(t, p.reshape(-1, 2)) for t, p in zip(texts, points) if t]

    return detect, "OpenCV Aruco"


def is_url(text: str) -> bool:
    p = urlparse(text.strip())
    return p.scheme in ("http", "https") and bool(p.netloc)


def open_source(source: str) -> cv2.VideoCapture:
    if source.isdigit():
        cap = cv2.VideoCapture(int(source), cv2.CAP_AVFOUNDATION)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    else:
        cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise SystemExit(
            f"Could not open source {source!r}. For cameras, grant your terminal Camera access in "
            "System Settings > Privacy & Security > Camera, then retry."
        )
    return cap


def keep_awake(display: bool) -> subprocess.Popen | None:
    """Hold a macOS power assertion (caffeinate) for as long as this process lives."""
    if not shutil.which("caffeinate"):
        return None
    flags = "-dis" if display else "-is"  # -i idle sleep, -s system sleep on AC, -d display sleep
    # -w ties it to our PID, so the Mac can sleep again even if this script crashes.
    return subprocess.Popen(["caffeinate", flags, "-w", str(os.getpid())])


def list_cameras(max_index: int = 6) -> None:
    for i in range(max_index):
        cap = cv2.VideoCapture(i, cv2.CAP_AVFOUNDATION)
        if cap.isOpened():
            # Continuity Camera (iPhone) can take a moment to deliver its first frame.
            frame, deadline = None, time.time() + 5
            while frame is None and time.time() < deadline:
                ok, f = cap.read()
                if ok and f is not None and f.mean() > 1:
                    frame = f
                else:
                    time.sleep(0.1)
            size = f"{frame.shape[1]}x{frame.shape[0]}" if frame is not None else "no frame"
            print(f"  camera {i}: {size}")
        cap.release()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="camera index, video file path, or stream URL (default 0)")
    ap.add_argument("--list", action="store_true", help="list camera indexes and exit")
    ap.add_argument("--log", default="qr_log.csv", help="CSV file to append decoded codes to")
    ap.add_argument("--open", action="store_true", help="open each new URL in the default browser")
    ap.add_argument("--all", action="store_true", help="report non-URL QR payloads too")
    ap.add_argument("--no-window", action="store_true", help="headless: print results only")
    ap.add_argument("--imessage", nargs="?", const="", default=None, metavar="NUMBER",
                    help="send each new code by iMessage to NUMBER (or IMESSAGE_TO from .env)")
    ap.add_argument("--allow-sleep", action="store_true", help="don't keep the Mac awake while running")
    ap.add_argument("--cooldown", type=float, default=5.0, help="seconds before re-reporting the same code")
    args = ap.parse_args()

    if args.list:
        list_cameras()
        return

    notifier = None
    if args.imessage is not None:
        from imessage_notify import IMessageNotifier
        notifier = IMessageNotifier(args.imessage or None)
        print(f"iMessage alerts -> {notifier.to}")

    awake = None if args.allow_sleep else keep_awake(display=not args.no_window)
    if awake:
        print("Keeping the Mac awake while running (--allow-sleep to disable).")

    detect, name = build_detector()
    cap = open_source(args.source)
    print(f"Detector: {name} | source: {args.source} | Ctrl+C or q to quit")

    last_seen: dict[str, float] = {}
    log_path = Path(args.log)
    new_log = not log_path.exists()
    log = log_path.open("a", newline="")
    writer = csv.writer(log)
    if new_log:
        writer.writerow(["timestamp", "type", "content"])

    is_file = not args.source.isdigit() and Path(args.source).exists()
    fps_t, fps = time.time(), 0.0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                if is_file:
                    print("End of video.")
                    break
                time.sleep(0.05)
                continue

            now = time.time()
            for text, pts in detect(frame):
                url = is_url(text)
                if not url and not args.all:
                    continue
                if now - last_seen.get(text, 0) > args.cooldown:
                    kind = "URL" if url else "TEXT"
                    print(f"[{datetime.now():%H:%M:%S}] {kind}: {text}", flush=True)
                    writer.writerow([datetime.now().isoformat(timespec="seconds"), kind, text])
                    log.flush()
                    if notifier:
                        notifier.send_async(f"📷 QR {kind.lower()} detected:\n{text}")
                    if url and args.open:
                        webbrowser.open(text)
                last_seen[text] = now

                if not args.no_window:
                    poly = pts.astype(np.int32)
                    cv2.polylines(frame, [poly], True, (0, 255, 0) if url else (0, 200, 255), 3)
                    x, y = poly.min(axis=0)
                    cv2.putText(frame, text[:60], (int(x), max(int(y) - 10, 20)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

            if not args.no_window:
                dt = time.time() - fps_t
                fps_t = time.time()
                fps = 0.9 * fps + 0.1 * (1 / dt if dt > 0 else 0)
                cv2.putText(frame, f"{name}  {fps:4.1f} fps", (10, 25),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                cv2.imshow("QR reader", frame)
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        log.close()
        if awake:
            awake.terminate()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
