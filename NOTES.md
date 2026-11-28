# ringcam — notes

These are working details for maintaining the webcam pipeline. For what it is and how to install it, see [README.md](README.md).

## Data flow

```
Ring camera "Bayou View from Deck"
   │  (Ring cloud; Home Assistant's Ring integration holds the login)
   ▼
Home Assistant  https://ha.jackkozik.com
   │  GET /api/camera_proxy/camera.bayou_view_from_deck_live_view
   │  Authorization: Bearer $HA_TOKEN
   ▼
ring_snapshot.py on 192.168.100.128 (cron */5, via run_snapshot.sh)
   │  images/raw_snapshot.jpg  → stale check (sha256)  → images/camera_state.json
   │  ffmpeg heading overlay   → images/sancap-bayou-view.jpg
   │                           → images/camera_status.txt
   ▼  FTP, both files, to each target in config/ftp_config.json
192.168.100.208:30321  user sancap          → sancapweather.com
192.168.100.208:30521  user sancapvueweewx  → new.sancapweather.com
   │  (both FTP servers store their files on 192.168.100.153's NFS share)
   ▼
192.168.100.153:/home/nfs/weather-stations/sancap/public_html/webcam/
192.168.100.153:/home/nfs/weather-stations/sancapvueweewx/public_html/webcam/
   (the second is mounted on .128 at /mnt/weewxscwvue_share)
```

## Files

| File | In git | Purpose |
|---|---|---|
| `ring_snapshot.py` | yes | The whole pipeline: fetch, stale check, overlay, upload |
| `run_snapshot.sh` | yes | Cron wrapper: loads `.env`, activates `venv`, runs the script |
| `.env` | no | `HA_TOKEN=` (Home Assistant long-lived token) |
| `config/ftp_config.json` | no | A list of FTP targets (a single `{...}` object also works) |
| `config/ftp_config.json.example` | yes | Template for the above |
| `images/raw_snapshot.jpg` | no | Image exactly as Home Assistant returned it |
| `images/sancap-bayou-view.jpg` | no | Image with heading; the file that gets uploaded |
| `images/camera_state.json` | no | `{"sha256": …, "since": epoch}` of the current raw image |
| `images/camera_status.txt` | no | Stale status; uploaded next to the image |
| `logs/cron.log` | no | All output; one block per run |

## Stale-image detection

Home Assistant can keep answering with HTTP 200 and a perfectly valid JPEG that's hours or days old, so a successful fetch proves nothing. A live camera never returns byte-identical images, so the script compares fingerprints:

1. After each fetch, compute the sha256 of `raw_snapshot.jpg`. This is the raw image, before the heading is added; the heading contains the time, so the output image changes every run regardless.
2. If the hash differs from `camera_state.json`, save the new hash with `since = now`.
3. If the hash is unchanged for more than `STALE_AFTER_MINUTES` (60, set near the top of `ring_snapshot.py`), the image is stale:
   - The log gets `WARNING - Camera image STALE: unchanged since …`.
   - A red `STALE since YYYY-MM-DD HH:MM` is added at the right end of the heading. Nothing is drawn over the picture itself.
   - The first line of `camera_status.txt` becomes `STALE since …`.
4. The run still uploads and still exits 0. A stale image isn't a script failure, and the alert comes from Zabbix.

`camera_status.txt` looks like this:

```
OK
image unchanged for 0 min (stale after 60)
checked 2026-11-27 21:40:36 EST
```

or, when stale:

```
STALE since 2026-11-25 12:33:27 EST
image unchanged for 3427 min (stale after 60)
checked 2026-11-27 21:40:18 EST
```

To reset the check (for example after testing), delete `images/camera_state.json`.

## Zabbix monitoring

The checks run on **192.168.100.153**, the NFS server where the uploaded files land. They need the Zabbix agent there, use only built-in item keys, and need no scripts. The paths below are for the old site; repeat them with `sancapvueweewx` to watch the new site too.

**Items** (host: 192.168.100.153, type Zabbix agent, interval 5m):

| Name | Key | Type of information |
|---|---|---|
| Webcam status | `vfs.file.contents[/home/nfs/weather-stations/sancap/public_html/webcam/camera_status.txt]` | Text |
| Webcam image mtime | `vfs.file.time[/home/nfs/weather-stations/sancap/public_html/webcam/sancap-bayou-view.jpg,modify]` | Numeric (unsigned), units `unixtime` |

**Triggers** (replace `HOST` with the Zabbix host name of .153):

| Name | Expression | Catches |
|---|---|---|
| Webcam image STALE | `find(/HOST/vfs.file.contents[/home/nfs/weather-stations/sancap/public_html/webcam/camera_status.txt],,"like","STALE")=1` | Home Assistant serving the same image (the 2026-11-25 failure) |
| Webcam not updating | `now()-last(/HOST/vfs.file.time[/home/nfs/weather-stations/sancap/public_html/webcam/sancap-bayou-view.jpg,modify])>900` | cron, the script, HA unreachable, or FTP: anything that stops uploads |

Notes:
- The agent runs as the `zabbix` user, which needs read access to the `webcam/` folder. The files are uploaded as `-rw-r--r--`.
- Checking the uploaded image's checksum on .153 is useless: the heading's timestamp makes it change every run even when the camera is frozen. That's why the status file exists.
- `find()` and `now()` need Zabbix 5.4 or newer.

## Troubleshooting

**Image STALE / byte count identical every run.** Home Assistant is serving a cached image. Check the Ring integration in Home Assistant (Settings → Devices & services → Ring) for an authentication error, then re-authenticate. Changing the Ring account password makes this necessary. That's what fixed the 2026-11-28 freeze. You can test without uploading anything:

```bash
set -a; . ./.env; set +a
curl -s -o /tmp/t.jpg -w "%{http_code} %{size_download}\n" \
  -H "Authorization: Bearer $HA_TOKEN" \
  https://ha.jackkozik.com/api/camera_proxy/camera.bayou_view_from_deck_live_view
```

Run it twice a few minutes apart. The sizes should differ.

**`HTTP 401`.** The Home Assistant token in `.env` was revoked or has expired. Create a new long-lived token.

**`FTP upload failed for ['192.168.100.208:30521']`.** Only that target failed; the others were still uploaded. The port identifies the site: 30321 is the old site and 30521 the new one.

**`ffmpeg failed` / font errors.** Install `ffmpeg` and `fonts-dejavu-core`.

## History

- **2026-01** — First version used the Ring API directly (`ring-doorbell`, 2FA, `config/ring_token.json`). It was replaced by the Home Assistant camera proxy.
- **2026-11-25** — Added multiple FTP targets so the image goes to both sancapweather.com and new.sancapweather.com. The old site's FTP host moved from .204 to .208.
- **2026-11-25 → 11-28** — Home Assistant served one cached daytime image for about 2½ days, with every run reporting success. It was fixed by re-authenticating the Ring integration in Home Assistant after the Ring password change.
- **2026-11-27** — Old backup copies and Ring-API diagnostic scripts were removed from the repo. A real Ring password had been committed in `check_auth_structure.py`, so the password was changed.
- **2026-11-28** — Added stale-image detection, the STALE heading, the uploaded `camera_status.txt`, and the Zabbix checks on .153.

## Leftovers / known quirks

- `config/ring_config.json` and `config/ring_token.json` are unused. They're from the Ring-API version, and their secrets were replaced with `CHANGEME`. They can be deleted.
- `requirements.txt` still lists `ring-doorbell` and `python-dotenv`, which the script no longer uses. Only `requests` and `pytz` are needed.
- `files.zip` and `ringcam-project.tar.gz` are old January snapshots of the Ring-API version.
- The heading always says `EST`, even during daylight saving time. The clock is correct (America/New_York); only the label is hard-coded.
- At night the Ring still image may legitimately change less often. If STALE fires at night with no real problem, raise `STALE_AFTER_MINUTES`.
