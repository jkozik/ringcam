#!/usr/bin/env python3
"""
Ring Camera Snapshot Capture and Upload
Fetches the latest Ring snapshot from Home Assistant (ring-mqtt snapshot entity), adds a
heading with the camera name and the time the picture was taken, and uploads via FTP.
If the picture is too old it is flagged STALE in the heading and in camera_status.txt,
which is uploaded next to the image for Zabbix to watch. See NOTES.md.
"""

import hashlib
import json
import logging
import os
import sys
import subprocess
import time
from datetime import datetime
from pathlib import Path
from ftplib import FTP
import requests
import pytz

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

EASTERN = pytz.timezone('America/New_York')

# ── Config ────────────────────────────────────────────────────────────────────
SCRIPT_DIR   = Path(__file__).parent
IMAGES_DIR   = SCRIPT_DIR / 'images'
IMAGES_DIR.mkdir(exist_ok=True)

HA_URL       = "https://ha.jackkozik.com"
HA_TOKEN     = os.environ.get('HA_TOKEN')
# ring-mqtt snapshot entity (fresh still every ~14 min; attribute "timestamp" = epoch seconds).
# The official Ring integration's camera.bayou_view_from_deck_live_view only shows the last
# motion recording, so it can be hours old.
ENTITY_ID    = "camera.bayou_view_from_deck_snapshot"
MIN_WIDTH    = 1280   # Ring snapshots are 640x360; enlarge so the heading fits
CAMERA_LABEL = "Bayou View from Deck - Sanibel Island, FL"

FTP_CONFIG_PATH = SCRIPT_DIR / 'config' / 'ftp_config.json'

# Stale-image detection: flag STALE if the picture is older than this. Age comes from the
# entity's "timestamp" attribute; if that is missing, from how long the image bytes are unchanged.
STALE_AFTER_MINUTES = 60
STATE_PATH  = IMAGES_DIR / 'camera_state.json'   # {"sha256": ..., "since": epoch} (fallback)
STATUS_PATH = IMAGES_DIR / 'camera_status.txt'   # uploaded; first word OK or STALE

# ── Helpers ───────────────────────────────────────────────────────────────────

def load_ftp_config():
    """ftp_config.json is one target {...} or a list of targets [{...}, ...]
    (2026-11-25: old sancapweather.com + new.sancapweather.com)."""
    with open(FTP_CONFIG_PATH) as f:
        cfg = json.load(f)
    return cfg if isinstance(cfg, list) else [cfg]


def fetch_image(raw_path: Path) -> bool:
    """Fetch fresh JPEG from Home Assistant camera proxy."""
    if not HA_TOKEN:
        logger.error("HA_TOKEN environment variable is not set")
        return False

    url = f"{HA_URL}/api/camera_proxy/{ENTITY_ID}"
    headers = {"Authorization": f"Bearer {HA_TOKEN}"}

    try:
        logger.info(f"Fetching image from {url}")
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code != 200:
            logger.error(f"HTTP {response.status_code}: {response.text[:200]}")
            return False
        raw_path.write_bytes(response.content)
        logger.info(f"Fetched: {len(response.content):,} bytes → {raw_path}")
        return True
    except requests.RequestException as e:
        logger.error(f"Request failed: {e}")
        return False


def fetch_picture_time():
    """Epoch seconds when the snapshot was taken (entity attribute 'timestamp'), or None."""
    try:
        r = requests.get(f"{HA_URL}/api/states/{ENTITY_ID}",
                         headers={"Authorization": f"Bearer {HA_TOKEN}"}, timeout=30)
        r.raise_for_status()
        ts = r.json().get('attributes', {}).get('timestamp')
        return float(ts) if ts else None
    except (requests.RequestException, ValueError, TypeError) as e:
        logger.warning(f"Could not read picture timestamp: {e}")
        return None


def check_stale(raw_path: Path, picture_ts=None):
    """Returns (stale, since): since is when the picture was taken (or, without a
    timestamp, when these exact image bytes were first seen)."""
    digest = hashlib.sha256(raw_path.read_bytes()).hexdigest()
    now = time.time()
    try:
        state = json.loads(STATE_PATH.read_text())
    except (OSError, ValueError):
        state = {}
    if state.get('sha256') != digest:
        state = {'sha256': digest, 'since': now}
        STATE_PATH.write_text(json.dumps(state) + "\n")
    since_ts = picture_ts if picture_ts else state['since']
    since = datetime.fromtimestamp(since_ts, EASTERN)
    age_min = (now - since_ts) / 60
    stale = age_min > STALE_AFTER_MINUTES
    logger.info(f"Picture taken {since:%Y-%m-%d %H:%M:%S %Z} ({age_min:.0f} min ago"
                f"{'' if picture_ts else ', no timestamp: age from unchanged image'})")
    if stale:
        logger.warning(f"Camera image STALE: no new picture since {since:%Y-%m-%d %H:%M:%S %Z} "
                       f"({age_min:.0f} min)")
    return stale, since


def write_status(stale: bool, since: datetime) -> None:
    """camera_status.txt: line 1 is 'OK' or 'STALE since ...' (Zabbix matches on it)."""
    checked = datetime.now(EASTERN)
    unchanged_min = (checked - since).total_seconds() / 60
    first = f"STALE since {since:%Y-%m-%d %H:%M:%S %Z}" if stale else "OK"
    STATUS_PATH.write_text(
        f"{first}\n"
        f"picture taken {since:%Y-%m-%d %H:%M:%S %Z}, {unchanged_min:.0f} min ago (stale after {STALE_AFTER_MINUTES})\n"
        f"checked {checked:%Y-%m-%d %H:%M:%S %Z}\n"
    )


def apply_timestamp_overlay(raw_path: Path, output_path: Path, picture_time=None,
                            stale: bool = False) -> bool:
    """Enlarge small images to MIN_WIDTH, then add a black banner with the camera name and
    the time the picture was taken (now, if unknown). If stale, add a red 'STALE since ...'
    at the right end of the banner."""
    eastern_time = picture_time or datetime.now(EASTERN)
    timestamp = eastern_time.strftime("%Y-%m-%d %H:%M:%S EST")
    # Escape special characters for ffmpeg drawtext: colons and spaces
    label = CAMERA_LABEL.replace("\\", "\\\\").replace(":", "\\:").replace(" ", "\\ ")
    ts    = timestamp.replace(":", "\\:")
    text  = f"{label}\\ \\ \\ {ts}"
    logger.info(f"Timestamp: {timestamp}")

    vf = (
        f"scale=w=max(iw\\,{MIN_WIDTH}):h=-2:flags=lanczos,"
        "drawbox=x=0:y=0:w=iw:h=35:color=black@0.85:t=fill,"
        f"drawtext=text='{text}'"
        ":fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        ":fontsize=20"
        ":fontcolor=white"
        ":x=10"
        ":y=8"
    )
    if stale and picture_time is not None:
        stale_txt = f"STALE since {picture_time:%Y-%m-%d %H:%M}".replace(":", "\\:").replace(" ", "\\ ")
        vf += (
            f",drawtext=text='{stale_txt}'"
            ":fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            ":fontsize=20"
            ":fontcolor=0xFF4040"
            ":x=w-tw-10"
            ":y=8"
        )

    cmd = [
        'ffmpeg',
        '-i', str(raw_path),
        '-vf', vf,
        '-y',
        '-loglevel', 'error',
        str(output_path)
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, timeout=30, text=True)
        if result.returncode != 0:
            logger.error(f"ffmpeg failed: {result.stderr}")
            return False
        logger.info(f"Overlay applied: {os.path.getsize(output_path):,} bytes → {output_path}")
        return True
    except subprocess.TimeoutExpired:
        logger.error("ffmpeg timed out")
        return False
    except FileNotFoundError:
        logger.error("ffmpeg not found - install with: sudo apt install ffmpeg")
        return False


def upload_to_ftp(image_path: Path, ftp_config: dict) -> bool:
    """Upload image to FTP server."""
    try:
        logger.info(f"Connecting to FTP {ftp_config['host']}:{ftp_config['port']}")
        ftp = FTP()
        ftp.connect(ftp_config['host'], ftp_config['port'], timeout=30)
        ftp.login(ftp_config['username'], ftp_config['password'])
        try:
            ftp.cwd(ftp_config['remote_path'])
        except Exception:
            ftp.mkd(ftp_config['remote_path'])
            ftp.cwd(ftp_config['remote_path'])

        remote_filename = image_path.name
        with open(image_path, 'rb') as f:
            ftp.storbinary(f'STOR {remote_filename}', f)

        ftp.quit()
        logger.info(f"Uploaded: {remote_filename} → {ftp_config['host']}/{ftp_config['remote_path']}")
        return True
    except Exception as e:
        logger.error(f"FTP upload failed: {e}")
        return False


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    start_time = time.time()
    logger.info("=" * 60)
    logger.info("Ring Camera Snapshot - Starting")
    logger.info("=" * 60)

    ftp_targets = load_ftp_config()

    raw_path    = IMAGES_DIR / 'raw_snapshot.jpg'
    output_path = IMAGES_DIR / 'sancap-bayou-view.jpg'

    # Step 1: Fetch from HA
    if not fetch_image(raw_path):
        logger.error("Image fetch failed — aborting")
        sys.exit(1)

    # Step 2: When was the picture taken, and is it too old?
    stale, since = check_stale(raw_path, fetch_picture_time())
    write_status(stale, since)

    # Step 3: Heading with picture time (plus STALE marker if too old)
    if not apply_timestamp_overlay(raw_path, output_path, since, stale):
        logger.error("ffmpeg overlay failed — aborting")
        sys.exit(1)

    # Step 4: Upload image + status file to every target (one failing doesn't stop the rest)
    failed = [f"{t['host']}:{t['port']}" for t in ftp_targets
              if not (upload_to_ftp(output_path, t) and upload_to_ftp(STATUS_PATH, t))]
    if failed:
        logger.error(f"FTP upload failed for {failed}")
        sys.exit(1)

    elapsed = time.time() - start_time
    logger.info("=" * 60)
    logger.info(f"Completed successfully in {elapsed:.2f}s")
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Interrupted")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unhandled error: {e}", exc_info=True)
        sys.exit(1)
