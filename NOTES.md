# ringcam — notes

These are working details for maintaining the webcam pipeline. For what it is and how to install it, see [README.md](README.md).

## Data flow

```
Ring camera "Bayou View from Deck"  (battery + solar; Ring app Snapshot Capture: 14 min)
   │  Ring cloud
   ▼
ring-mqtt (Docker on osprey, 192.168.0.28; its own Ring login/refresh token)
   │  snapshot mode Interval → MQTT ring/<location>/camera/<device>/snapshot/{image,attributes}
   ▼
Home Assistant  https://ha.jackkozik.com  (on osprey, same MQTT broker)
   │  entity camera.bayou_view_from_deck_snapshot, attribute timestamp (epoch s)
   │  GET /api/camera_proxy/camera.bayou_view_from_deck_snapshot   → JPEG (640x360)
   │  GET /api/states/camera.bayou_view_from_deck_snapshot         → timestamp
   │  Authorization: Bearer $HA_TOKEN
   ▼
ring_snapshot.py on 192.168.100.128 (cron */5, via run_snapshot.sh)
   │  images/raw_snapshot.jpg  → picture age from timestamp → STALE if > 60 min
   │  ffmpeg: enlarge to 1280 wide + heading → images/sancap-bayou-view.jpg
   │                                         → images/camera_status.txt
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
| `images/camera_state.json` | no | `{"sha256": …, "since": epoch}`: fallback age if the timestamp is missing |
| `images/camera_status.txt` | no | Stale status; uploaded next to the image |
| `logs/cron.log` | no | All output; one block per run |

## Picture source: why the ring-mqtt snapshot entity

The official Ring integration's `camera.bayou_view_from_deck_live_view` returns a frame from the camera's **last motion recording**, not a live still. With no motion (all night, or a calm day), it serves the same picture for hours. That caused the 2026-11-25 → 11-28 "freeze", and it was still happening after Home Assistant was re-authenticated.

Ring battery cameras do take periodic stills (**Snapshot Capture** in the Ring app, set to 14 min, rated "minimal battery impact"). The official integration doesn't expose them, but **ring-mqtt** does. In Interval mode it reads the Snapshot Capture interval and publishes each still as `camera.bayou_view_from_deck_snapshot`, with a `timestamp` attribute (`{"timestamp": 1795911297, "type": "interval"}`).

Notes:
- Snapshots are **640×360**. The script enlarges them to 1280 wide (`MIN_WIDTH`) so the heading fits and the website layout is unchanged. The picture is softer than the old 1080p recording frames.
- ring-mqtt has its own Ring login. If it's ever lost, redo the 2FA login on its web page, `http://192.168.0.28:55123`.
- ring-mqtt and Home Assistant must use the **same** MQTT broker (osprey's). The Naperville ↔ osprey broker-to-broker link isn't in this path, and `ring/#` should stay off that link.
- The old `…_live_view` entity still exists and can be used as an emergency fallback by changing `ENTITY_ID`.
- The 14-minute interval is deliberate, because the camera runs on a solar-charged battery. The 5-minute cron job doesn't wake the camera. It only reads the latest snapshot Home Assistant already has, and only ring-mqtt asks the camera for pictures. Running cron more often costs no battery; it just gets each new snapshot onto the websites within 5 minutes.
- To check the whole path from .128 (network, Cloudflare tunnel, token, entity name):
  ```bash
  set -a; . ./.env; set +a
  curl -s -o /tmp/bayou.jpg -w 'HTTP %{http_code}, %{size_download} bytes\n' \
    -H "Authorization: Bearer $HA_TOKEN" \
    https://ha.jackkozik.com/api/camera_proxy/camera.bayou_view_from_deck_snapshot
  ```
  Expect `HTTP 200` and tens of KB. `401` means a bad or revoked token, `404` a wrong entity name, and `000` or a hang a network or Cloudflare problem.

## Stale-image detection

Home Assistant can keep answering with HTTP 200 and a perfectly valid JPEG that's hours old, so a successful fetch proves nothing. The script checks the picture's age instead:

1. After fetching the image, read the entity's `timestamp` attribute, which says when Ring took the picture.
2. If it's older than `STALE_AFTER_MINUTES` (60, set near the top of `ring_snapshot.py`), the picture is stale. With 14-minute snapshots, that's 4 missed in a row:
   - The log gets `WARNING - Camera image STALE: no new picture since …`.
   - A red `STALE since YYYY-MM-DD HH:MM` is added at the right end of the heading. Nothing is drawn over the picture itself.
   - The first line of `camera_status.txt` becomes `STALE since …`.
3. **Fallback:** if the timestamp can't be read, the age is how long the image bytes have been unchanged, using its sha256 stored in `camera_state.json`. The heading then shows the time the bytes were first seen.
4. The run still uploads and still exits 0. A stale image isn't a script failure, and the alert comes from Zabbix.

The heading's time is **when the picture was taken**, not when the script ran.

`camera_status.txt` looks like this:

```
OK
picture taken 2026-11-28 19:14:57 EST, 6 min ago (stale after 60)
checked 2026-11-28 19:20:37 EST
```

or, when stale:

```
STALE since 2026-11-28 16:14:57 EST
picture taken 2026-11-28 16:14:57 EST, 186 min ago (stale after 60)
checked 2026-11-28 19:20:28 EST
```

To reset the fallback state (for example after testing), delete `images/camera_state.json`.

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
| Webcam image STALE | `find(/HOST/vfs.file.contents[/home/nfs/weather-stations/sancap/public_html/webcam/camera_status.txt],,"like","STALE")=1` | No new Ring snapshot for over an hour (ring-mqtt, its Ring login, MQTT, or the camera) |
| Webcam not updating | `now()-last(/HOST/vfs.file.time[/home/nfs/weather-stations/sancap/public_html/webcam/sancap-bayou-view.jpg,modify])>900` | cron, the script, HA unreachable, or FTP: anything that stops uploads |

Notes:
- The agent runs as the `zabbix` user, which needs read access to the `webcam/` folder. The files are uploaded as `-rw-r--r--`.
- Checking the uploaded image's checksum on .153 is useless: the heading's timestamp makes it change every run even when the camera is frozen. That's why the status file exists.
- `find()` and `now()` need Zabbix 5.4 or newer.

## Troubleshooting

**Image STALE.** ring-mqtt has stopped delivering snapshots. Check, in this order:
1. **The timestamp in Home Assistant.** It should be under 15 minutes old:
   ```bash
   set -a; . ./.env; set +a
   curl -s -H "Authorization: Bearer $HA_TOKEN" \
     https://ha.jackkozik.com/api/states/camera.bayou_view_from_deck_snapshot | python3 -m json.tool
   ```
2. **The ring-mqtt container on osprey.** Is it running? Do its logs show auth errors? If the Ring login was lost, for example after a Ring password change, redo it at `http://192.168.0.28:55123`.
3. **The camera's snapshot mode** in Home Assistant. It should still be **Interval**.
4. **The Ring app.** Snapshot Capture should still be on (14 min), and the camera online and charged.

While it's being fixed, the website keeps showing the last picture with STALE in the heading.

**`HTTP 401`.** The Home Assistant token in `.env` was revoked or has expired. Create a new long-lived token.

**`FTP upload failed for ['192.168.100.208:30521']`.** Only that target failed; the others were still uploaded. The port identifies the site: 30321 is the old site and 30521 the new one.

**`ffmpeg failed` / font errors.** Install `ffmpeg` and `fonts-dejavu-core`.

## History

- **2026-01** — First version used the Ring API directly (`ring-doorbell`, 2FA, `config/ring_token.json`). It was replaced by the Home Assistant camera proxy.
- **2026-11-25** — Added multiple FTP targets so the image goes to both sancapweather.com and new.sancapweather.com. The old site's FTP host moved from .204 to .208.
- **2026-11-25 → 11-28** — Home Assistant served one cached daytime image for about 2½ days, with every run reporting success. It was fixed by re-authenticating the Ring integration in Home Assistant after the Ring password change.
- **2026-11-27** — Old backup copies and Ring-API diagnostic scripts were removed from the repo. A real Ring password had been committed in `check_auth_structure.py`, so the password was changed.
- **2026-11-28** — Added stale-image detection, the STALE heading, the uploaded `camera_status.txt`, and the Zabbix checks on .153. It immediately showed that the `…_live_view` image only changes on motion.
- **2026-11-28** — Ring Snapshot Capture changed from 1 h to 14 min, and ring-mqtt set up on osprey.
- **2026-11-29** — Switched to `camera.bayou_view_from_deck_snapshot`. The heading now shows when the picture was taken, STALE is based on that time, and 640×360 snapshots are enlarged to 1280 wide.
- **2026-11-30** — The Claude session on osprey updated ring-mqtt and Home Assistant, then asked for an end-to-end check from .128 (network, Cloudflare tunnel, token, entity name). From .128, `camera_proxy/camera.bayou_view_from_deck_snapshot` returned HTTP 200, 30,912 bytes, 640×360 and a current daytime picture, with timestamp attribute `1796063619` (18:33:39 UTC, about 9 minutes old, type `interval`). The previous 24 hours of cron runs showed 104 different pictures about every 14 minutes, no STALE warnings and no errors. The .128 side needed no change.

## Leftovers / known quirks

- `config/ring_config.json` and `config/ring_token.json` are unused. They're from the Ring-API version, and their secrets were replaced with `CHANGEME`. They can be deleted.
- `requirements.txt` still lists `ring-doorbell` and `python-dotenv`, which the script no longer uses. Only `requests` and `pytz` are needed.
- `files.zip` and `ringcam-project.tar.gz` are old January snapshots of the Ring-API version.
- The heading always says `EST`, even during daylight saving time. The clock is correct (America/New_York); only the label is hard-coded.
- ring-mqtt pauses interval snapshots while the camera is recording motion, and a battery camera can't take a snapshot mid-recording. A long run of motion could briefly delay snapshots. If STALE fires with no real problem, raise `STALE_AFTER_MINUTES`.
