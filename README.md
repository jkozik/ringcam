# ringcam — Bayou View webcam for sancapweather.com

## What

Every 5 minutes, cron runs a small Python script that:

1. Fetches the current still image of the Ring camera **"Bayou View from Deck"** from Home Assistant.
2. Adds a black heading with the camera name and the time.
3. Checks whether Home Assistant is stuck sending the same image. If it is, the heading also shows a red **STALE since …**.
4. Uploads `sancap-bayou-view.jpg` and a small `camera_status.txt` by FTP to both weather websites:
   - **sancapweather.com**
   - **new.sancapweather.com**

Zabbix watches the uploaded files on the NFS server 192.168.100.153 and raises an alert if the image stops updating or goes stale.

## Why

Ring cameras have no public snapshot URL, and the direct Ring API approach was fragile because of 2FA and tokens. Home Assistant's Ring integration already keeps a session with Ring, so this script borrows its camera image and leaves login to Home Assistant.

The stale check exists because between 2026-11-25 and 2026-11-28 Home Assistant served the same cached image for 2½ days. Every run "succeeded", and nobody noticed.

## How to install

Requirements: Linux host, Python 3.10+, `ffmpeg`, the DejaVu fonts, and a Home Assistant long-lived access token.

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

A good run ends like this, with two uploads for each site:

```
INFO - Fetched: 43,985 bytes → .../images/raw_snapshot.jpg
INFO - Uploaded: sancap-bayou-view.jpg → 192.168.100.208/public_html/webcam
INFO - Uploaded: camera_status.txt → 192.168.100.208/public_html/webcam
INFO - Uploaded: sancap-bayou-view.jpg → 192.168.100.208//public_html/webcam
INFO - Uploaded: camera_status.txt → 192.168.100.208//public_html/webcam
INFO - Completed successfully in 0.69s
```

Then check:

- **The image is live:** open the webcam image on each website. The heading time should be within the last 5 minutes, and there should be no red **STALE**.
- **The status file says OK:** `cat images/camera_status.txt`. Its first line should be `OK`.
- **The camera image is actually changing:** `grep Fetched logs/cron.log | tail`. The byte counts should vary from run to run. The same number every time means Home Assistant is stuck; see [NOTES.md → Troubleshooting](NOTES.md#troubleshooting).
- **Zabbix:** both items under the webcam host should show recent values.
