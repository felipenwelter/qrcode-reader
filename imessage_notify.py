"""Send iMessages through the macOS Messages app (AppleScript via osascript).

Recipient: pass a phone number / Apple ID email, or set IMESSAGE_TO in `.env`.
The Mac must be signed in to Messages with your Apple ID. macOS asks once to
let your terminal control Messages (System Settings > Privacy & Security > Automation).

Test:  uv run imessage_notify.py "+5511999999999"
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

ENV_FILE = Path(__file__).parent / ".env"


def load_env() -> None:
    """Load KEY=VALUE lines from .env into os.environ (existing env vars win)."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# Recipient and text are passed as argv, never interpolated into the script.
SCRIPT = """
on run argv
    set targetHandle to item 1 of argv
    set msgText to item 2 of argv
    tell application "Messages"
        set svc to 1st account whose service type = iMessage
        send msgText to participant targetHandle of svc
    end tell
end run
"""


class IMessageNotifier:
    def __init__(self, to: str | None = None):
        load_env()
        self.to = to or os.environ.get("IMESSAGE_TO", "")
        if not self.to:
            raise SystemExit("Give a recipient with --imessage NUMBER or set IMESSAGE_TO in .env.")

    def send(self, text: str) -> None:
        r = subprocess.run(["osascript", "-e", SCRIPT, self.to, text],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or "osascript failed")

    def send_async(self, text: str) -> None:
        def run():
            try:
                self.send(text)
            except Exception as e:  # noqa: BLE001 - report and keep scanning
                print(f"  ! iMessage send failed: {e}", file=sys.stderr, flush=True)
        threading.Thread(target=run, daemon=True).start()


if __name__ == "__main__":
    IMessageNotifier(sys.argv[1] if len(sys.argv) > 1 else None).send("✅ QR reader test message")
    print("Sent.")
