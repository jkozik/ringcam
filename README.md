# Ring Camera Snapshot Capture

Automatically capture images from Ring cameras and upload to FTP server for website integration.

**Note**: Ring cameras record videos, not snapshots. This tool downloads the latest recording and extracts a frame using ffmpeg.

## Features

✅ **Token persistence** - authenticate once, works for months  
✅ **No 2FA after initial setup** - fully automated after first run  
✅ **Automatic video-to-image conversion** - uses ffmpeg  
✅ **FTP/FTPS upload support** - deploy to web servers  
✅ **Cron-ready** - runs every 5 minutes unattended  
✅ **Compatible with ring-doorbell 0.9.x**  

## Requirements

- Python 3.10+
- ffmpeg (for video frame extraction)
- Ring account with 2FA enabled
- Ring camera with recent recordings

## Installation

### 1. Install System Dependencies

```bash
sudo apt install ffmpeg
```

### 2. Clone and Setup

```bash
git clone https://github.com/yourusername/ringcam.git
cd ringcam
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure

Create configuration files from examples:

```bash
cd config
cp ring_config.json.example ring_config.json
cp ftp_config.json.example ftp_config.json
```

**Edit config/ring_config.json:**
```json
{
  "username": "your-ring-email@example.com",
  "password": "your-ring-password",
  "cameras": [
    {
      "name": "Bayou view from deck",
      "output_filename": "sancap-bayou-view.jpg"
    }
  ]
}
```

**Important**: Camera name must match exactly what appears in the Ring app (case-sensitive).

**Edit config/ftp_config.json:**
```json
{
  "host": "ftp.example.com",
  "port": 21,
  "username": "ftpuser",
  "password": "ftppassword",
  "remote_path": "/public_html/images",
  "use_tls": false
}
```

### 4. First Run (Interactive - ONE TIME ONLY)

The first run requires manual interaction to complete 2FA:

```bash
python ring_snapshot.py
```

**What happens:**
1. Script requests 2FA code
2. You receive code via SMS/email
3. Enter the code
4. Token saved to `config/ring_token.json`
5. Image captured and uploaded successfully
6. **All future runs are completely automatic!**

### 5. Verify Token Persistence

Wait 5-10 minutes, then run again:

```bash
python ring_snapshot.py
```

**Expected output:**
```
INFO - Loaded saved token
INFO - Saved token is valid!
INFO - Completed: 1/1 successful
INFO - Elapsed: 2.24s
```

✅ **No 2FA prompt** - token reuse is working!  
✅ **Fast execution** - ~2-3 seconds  

### 6. Setup Cron Automation

Make the wrapper script executable:

```bash
chmod +x run_snapshot.sh
```

Add to crontab:

```bash
crontab -e
```

Add this line for updates every 5 minutes:

```cron
*/5 * * * * /home/youruser/projects/ringcam/run_snapshot.sh >> /home/youruser/projects/ringcam/logs/cron.log 2>&1
```

Save and exit. Your camera images will now update automatically every 5 minutes!

## How It Works

### The Complete Workflow

1. **Authentication** 
   - Uses saved token from `config/ring_token.json`
   - Token automatically refreshes on each use
   - Valid for months without re-authentication

2. **Fetch Recording History**
   - Queries Ring API for recent recordings
   - Gets list of last 10 motion/doorbell events

3. **Download Video**
   - Downloads latest recording (MP4 format, ~2.5MB)
   - Saves temporarily to `images/` directory

4. **Extract Frame**
   - Uses ffmpeg to extract first frame
   - Converts to JPG (~130KB)
   - Deletes temporary video file

5. **Upload to FTP**
   - Uploads JPG to configured FTP server
   - Updates your website automatically

6. **Complete**
   - Total execution time: ~2-3 seconds
   - Ready for next scheduled run

### Token Management

The token file (`config/ring_token.json`) contains:
- `access_token` - Valid for 4 hours
- `refresh_token` - Used to get new access tokens
- `expires_at` - Timestamp of expiration

The script automatically refreshes the access token using the refresh token, so you never need to re-authenticate unless the refresh token itself expires (typically after many months of inactivity).

## Project Structure

```
ringcam/
├── ring_snapshot.py              # Main script
├── run_snapshot.sh               # Cron wrapper script
├── requirements.txt              # Python dependencies
├── README.md                     # This file
├── .gitignore                    # Git ignore rules
├── config/
│   ├── ring_config.json          # Ring credentials (YOU CREATE)
│   ├── ring_config.json.example  # Template
│   ├── ftp_config.json           # FTP settings (YOU CREATE)
│   ├── ftp_config.json.example   # Template
│   └── ring_token.json           # Auto-generated auth token
├── images/                       # Downloaded images (temporary)
└── logs/                         # Execution logs
    ├── ring_snapshot_YYYYMM.log  # Monthly log files
    └── cron.log                  # Cron execution log
```

## Troubleshooting

### "No recording history found"

**Cause**: Camera has no recent recordings

**Solutions**:
- Camera needs recent motion/doorbell event to create recordings
- Recordings typically expire after 24-48 hours (depending on Ring subscription)
- Check Ring app to verify recordings exist
- Wave in front of camera to trigger a recording, then try again

### "2FA required but running non-interactively"

**Cause**: Token expired (happens after months of inactivity)

**Solution**:
```bash
cd /home/youruser/projects/ringcam
source venv/bin/activate
python ring_snapshot.py
# Enter 2FA code when prompted
```

Cron jobs will resume automatically after manual re-authentication.

### "Camera not found: [Camera Name]"

**Cause**: Camera name doesn't match exactly

**Solutions**:
- Camera names are case-sensitive
- Must match exactly what appears in Ring app
- Check for extra spaces or special characters
- Run script with debug output to see available cameras

### "ffmpeg not found"

**Cause**: ffmpeg not installed

**Solution**:
```bash
sudo apt install ffmpeg
```

### Token Keeps Requiring 2FA

**Possible causes**:
1. Using old version of ring-doorbell library
2. Token file corrupted or missing fields
3. System clock significantly wrong (affects token expiration)

**Solutions**:
```bash
# Check ring-doorbell version
pip show ring-doorbell
# Should be 0.9.x or higher

# Check token file
cat config/ring_token.json | jq .
# Should have: access_token, refresh_token, expires_at

# If all else fails, delete token and re-authenticate
rm config/ring_token.json
python ring_snapshot.py
```

### Upload Successful But Image Not Appearing

**Check**:
1. FTP path is correct: `remote_path` in ftp_config.json
2. Permissions on FTP server allow file writes
3. Filename matches what your website expects
4. Website is looking in correct directory

## Security Notes

- **Never commit** `config/ring_config.json` or `config/ring_token.json` to version control
- These files are in `.gitignore` by default
- Token file has permissions set to `600` (owner read/write only)
- Consider using environment variables for production deployments
- Change your Ring password if accidentally exposed

## Dependencies

From `requirements.txt`:

```txt
ring-doorbell>=0.9.0
requests>=2.31.0
python-dotenv>=1.0.0
```

## Website Integration Example

Once the image is uploaded to your FTP server, display it on your website:

```php
<?php
// webcam.php
header("Refresh: 300"); // Auto-refresh every 5 minutes
?>
<!DOCTYPE html>
<html>
<head>
    <title>Live Bayou View</title>
</head>
<body>
    <h1>Current View from Deck</h1>
    <img src="/images/sancap-bayou-view.jpg" alt="Bayou View">
    <p>Updated: <?php echo date('Y-m-d H:i:s', filemtime('images/sancap-bayou-view.jpg')); ?></p>
</body>
</html>
```

## Performance

- **First run** (with 2FA): ~20-30 seconds
- **Subsequent runs** (with token): ~2-3 seconds
- **Network usage**: ~2.6MB download per execution
- **Disk usage**: ~130KB per final image

## Advanced Configuration

### Multiple Cameras

Add multiple cameras to `ring_config.json`:

```json
{
  "username": "your-email@example.com",
  "password": "your-password",
  "cameras": [
    {
      "name": "Front Door",
      "output_filename": "front-door.jpg"
    },
    {
      "name": "Backyard",
      "output_filename": "backyard.jpg"
    },
    {
      "name": "Garage",
      "output_filename": "garage.jpg"
    }
  ]
}
```

Each camera will be processed sequentially.

### Different Cron Schedules

```cron
# Every 5 minutes
*/5 * * * * /path/to/run_snapshot.sh

# Every 15 minutes
*/15 * * * * /path/to/run_snapshot.sh

# Every hour at :00
0 * * * * /path/to/run_snapshot.sh

# Daylight hours only (6 AM - 8 PM)
*/5 6-20 * * * /path/to/run_snapshot.sh

# Business hours on weekdays
*/5 9-17 * * 1-5 /path/to/run_snapshot.sh
```

## Logs

Logs are written to `logs/ring_snapshot_YYYYMM.log` (monthly rotation).

**View recent activity:**
```bash
tail -f logs/ring_snapshot_$(date +%Y%m).log
```

**Check for errors:**
```bash
grep ERROR logs/ring_snapshot_*.log
```

**Check cron execution:**
```bash
tail -f logs/cron.log
```

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## License

MIT License

## Acknowledgments

- Built with [python-ring-doorbell](https://github.com/tchellomello/python-ring-doorbell)
- Uses [ffmpeg](https://ffmpeg.org/) for video processing

## Support

For issues or questions:
1. Check this README and troubleshooting section
2. Review logs for error messages
3. Open an issue on GitHub with logs and system info
