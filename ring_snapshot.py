#!/usr/bin/env python3
"""
Ring Camera Snapshot Capture and Upload
Fetches image from Home Assistant camera proxy, applies timestamp overlay, uploads via FTP.
"""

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
ENTITY_ID    = "camera.bayou_view_from_deck_live_view"
CAMERA_LABEL = "Bayou View from Deck - Sanibel Island, FL"

FTP_CONFIG_PATH = SCRIPT_DIR / 'config' / 'ftp_config.json'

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


def apply_timestamp_overlay(raw_path: Path, output_path: Path) -> bool:
    """Apply black banner + timestamp overlay using ffmpeg."""
    eastern_time = datetime.now(EASTERN)
    timestamp = eastern_time.strftime("%Y-%m-%d %H:%M:%S EST")
    # Escape special characters for ffmpeg drawtext: colons and spaces
    label = CAMERA_LABEL.replace("\\", "\\\\").replace(":", "\\:").replace(" ", "\\ ")
    ts    = timestamp.replace(":", "\\:")
    text  = f"{label}\\ \\ \\ {ts}"
    logger.info(f"Timestamp: {timestamp}")

    vf = (
        "drawbox=x=0:y=0:w=iw:h=35:color=black@0.85:t=fill,"
        f"drawtext=text='{text}'"
        ":fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        ":fontsize=20"
        ":fontcolor=white"
        ":x=10"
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

    # Step 2: Apply timestamp overlay
    if not apply_timestamp_overlay(raw_path, output_path):
        logger.error("ffmpeg overlay failed — aborting")
        sys.exit(1)

    # Step 3: Upload via FTP to every target (one failing doesn't stop the rest)
    failed = [f"{t['host']}:{t['port']}" for t in ftp_targets if not upload_to_ftp(output_path, t)]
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
