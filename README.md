# ringcam — Bayou View webcam for sancapweather.com

## What

Every 5 minutes, cron runs a small Python script that:

1. Fetches the latest still of the Ring camera **"Bayou View from Deck"** from Home Assistant. Ring takes one every 14 minutes, and ring-mqtt publishes it to Home Assistant.
2. Adds a black heading with the camera name and the time the picture was taken.
3. Checks the picture's age. If it's over an hour old, the heading also shows a red **STALE since …**.
4. Uploads `sancap-bayou-view.jpg` and a small `camera_status.txt` by FTP to both weather websites:
   - **sancapweather.com**
   - **new.sancapweather.com**

Zabbix watches the uploaded files on the NFS server 192.168.100.153 and raises an alert if the image stops updating or goes stale.

## Why

Ring cameras have no public snapshot URL, and talking to the Ring API directly from a script was fragile because of 2FA and tokens. Home Assistant on osprey already talks to Ring, so this script just asks Home Assistant.

The official Ring integration only shows a frame from the last *motion recording*, which can be hours old. ring-mqtt exposes Ring's periodic Snapshot Capture stills, which are never more than about 14 minutes old.

The stale check exists because between 2026-11-25 and 2026-11-28 the website showed the same picture for 2½ days. Every run "succeeded", and nobody noticed.

## How to install

Requirements:
- A Linux host with Python 3.10+, `ffmpeg` and the DejaVu fonts
- A Home Assistant long-lived access token
- On the Home Assistant side: ring-mqtt with this camera's snapshot mode set to **Interval**, so that `camera.bayou_view_from_deck_snapshot` exists (see [NOTES.md](NOTES.md#picture-source-why-the-ring-mqtt-snapshot-entity))

```bash
sudo apt install ffmpeg fonts-dejavu-core python3-venv
git clone https://github.com/jkozik/ringcam.git ~/projects/ringcam
cd ~/projects/ringcam
python3 -m venv venv
venv/bin/pip install requests pytz
```

Secrets (both files are git-ignored):

```bash
# Home Assistant token: Profile → Security → Long-lived access tokens
echo "HA_TOKEN=<your token>" > .env && chmod 600 .env

# FTP targets: one entry per website
cp config/ftp_config.json.example config/ftp_config.json
chmod 600 config/ftp_config.json
nano config/ftp_config.json     # real usernames/passwords
```

Schedule it with `crontab -e`:

```cron
*/5 * * * * /home/jkozik/projects/ringcam/run_snapshot.sh >> /home/jkozik/projects/ringcam/logs/cron.log 2>&1
```

To set up Zabbix monitoring, see [NOTES.md → Zabbix monitoring](NOTES.md#zabbix-monitoring).

## How to verify

Run it once by hand:

```bash
cd ~/projects/ringcam && ./run_snapshot.sh && tail -20 logs/cron.log
```

A good run ends like this, with a picture under about 15 minutes old and two uploads for each site:

```
INFO - Fetched: 19,347 bytes → .../images/raw_snapshot.jpg
INFO - Picture taken 2026-11-28 19:14:57 EST (6 min ago)
INFO - Uploaded: sancap-bayou-view.jpg → 192.168.100.208/public_html/webcam
INFO - Uploaded: camera_status.txt → 192.168.100.208/public_html/webcam
INFO - Uploaded: sancap-bayou-view.jpg → 192.168.100.208//public_html/webcam
INFO - Uploaded: camera_status.txt → 192.168.100.208//public_html/webcam
INFO - Completed successfully in 0.69s
```

Then check:

- **The image is live:** open the webcam image on each website. The heading time (when the picture was taken) should be within the last 15 minutes or so, and there should be no red **STALE**.
- **The status file says OK:** `cat images/camera_status.txt`. Its first line should be `OK`.
- **New pictures keep arriving:** `grep "Picture taken" logs/cron.log | tail`. The time should move forward about every 14 minutes. If it doesn't, see [NOTES.md → Troubleshooting](NOTES.md#troubleshooting).
- **Zabbix:** both items under the webcam host should show recent values.
