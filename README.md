# qrcode-reader

Real-time QR code reader for macOS. It watches a camera, a video file or a network stream, decodes every QR code it sees, logs it, and can send you an iMessage alert as soon as a new URL shows up.

It started as an experiment: point a camera (or a phone with Continuity Camera) at a TV and get notified the moment a QR code appears on screen.

## Features

- **Robust detection** with OpenCV's WeChat QR detector, two small CNNs that run fully offline (models in [`models/`](models)). Falls back to OpenCV's classic `QRCodeDetectorAruco` if the models are missing.
- **Any video source**: built-in webcam, iPhone Continuity Camera, USB cameras, video files, RTSP/HTTP streams.
- **CSV log** of every new code, with timestamp and type (URL or text).
- **iMessage alerts** through the macOS Messages app (AppleScript, no API keys or accounts).
- **Keeps the Mac awake** while running (via `caffeinate`, released automatically when the script exits).
- Optional: open each new URL in the browser, report non-URL payloads, headless mode.

## Requirements

- macOS (iMessage alerts and keep-awake are macOS-only; detection itself is cross-platform)
- Python 3.12+ and [uv](https://docs.astral.sh/uv/)

## Setup

```bash
git clone https://github.com/felipenwelter/qrcode-reader.git
cd qrcode-reader
uv sync
```

The first run asks for camera permission for your terminal app.

## Usage

```bash
uv run qr_reader.py                        # default camera
uv run qr_reader.py --list                 # list camera indexes (incl. Continuity Camera)
uv run qr_reader.py --source 1             # camera index 1
uv run qr_reader.py --source clip.mp4      # video file
uv run qr_reader.py --source rtsp://<host>:8554/live   # network stream
```

Press `q` or `Esc` in the preview window to quit.

| Option | Description |
| --- | --- |
| `--source` | Camera index, video file path, or stream URL (default `0`) |
| `--list` | List camera indexes and exit |
| `--log FILE` | CSV file to append decoded codes to (default `qr_log.csv`) |
| `--open` | Open each new URL in the default browser |
| `--all` | Report non-URL QR payloads too |
| `--no-window` | Headless: print results only |
| `--imessage [NUMBER]` | Send an iMessage for each new code (number, or `IMESSAGE_TO` from `.env`) |
| `--allow-sleep` | Don't keep the Mac awake while running |
| `--cooldown SECONDS` | Seconds before re-reporting the same code (default `5`) |

## iMessage alerts

1. Sign in to the Messages app with your Apple ID.
2. Copy `.env.example` to `.env` and set the recipient:

   ```bash
   cp .env.example .env
   # IMESSAGE_TO=+5511999999999
   ```

3. Run with `--imessage` (or `--imessage +5511999999999` to override):

   ```bash
   uv run qr_reader.py --imessage
   ```

macOS asks once to let your terminal control Messages (System Settings → Privacy & Security → Automation). Send alerts to a **different** number or Apple ID than your own: messages you send to yourself arrive without a notification.

Test the notifier alone with `uv run imessage_notify.py "+5511999999999"`.

## Notes

- `.env` and `qr_log.csv` are gitignored, since they hold your phone number and the codes you scanned.
- OpenCV is pinned below 5 because OpenCV 5 can't load the WeChat Caffe models.
- The WeChat QR models come from [opencv/opencv_3rdparty](https://github.com/opencv/opencv_3rdparty/tree/wechat_qrcode) (Apache 2.0).
