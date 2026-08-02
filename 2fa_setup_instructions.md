# Ring 2FA Setup Instructions

## Enhanced Script with 2FA Support

The updated `ring_snapshot.py` now handles Ring's Two-Factor Authentication (2FA) automatically!

## How It Works

### First Run (Interactive - Manual)

1. **Run the script manually** (one time only):
   ```bash
   cd /home/jkozik/projects/ringcam
   source venv/bin/activate
   python ring_snapshot.py
   ```

2. **You'll see**:
   ```
   INFO - Authenticating with Ring...
   INFO - No saved token found. Starting fresh authentication...
   INFO - You will receive a 2FA code via text/email...
   INFO - 2FA code sent to your device
   Enter the 2FA code you received: _
   ```

3. **Check your phone** for the 2FA code (text message or email)

4. **Enter the code** at the prompt

5. **Script will**:
   - Authenticate with Ring
   - Save a refresh token to `config/ring_token.json`
   - Complete the snapshot capture
   - Upload to FTP

   ```
   INFO - 2FA authentication successful!
   INFO - Token saved to config/ring_token.json
   INFO - Ring authentication successful
   ```

### Subsequent Runs (Automated - Cron)

**All future runs use the saved token** - no 2FA needed!

```bash
# Cron runs every 5 minutes automatically:
*/5 * * * * /home/jkozik/projects/ringcam/run_snapshot.sh
```

The script will:
- Load the saved token from `config/ring_token.json`
- Authenticate silently
- Capture images
- Upload to FTP
- Automatically renew the token

**No interaction needed!**

## Token Maintenance

### Token Lifespan

- **Refresh tokens last 6+ months** (possibly longer)
- **Automatically renewed** with each use
- With cron running every 5 minutes, tokens stay fresh indefinitely

### When Token Expires

If after several months the token expires:

1. **You'll see errors in logs**:
   ```
   ERROR - Ring authentication failed
   ERROR - Please run this script manually to re-authenticate
   ```

2. **Just run manually once**:
   ```bash
   cd /home/jkozik/projects/ringcam
   source venv/bin/activate
   python ring_snapshot.py
   # Enter 2FA code when prompted
   ```

3. **Cron jobs resume automatically**

## Security Notes

### Token File

- Saved to: `config/ring_token.json`
- Permissions: `600` (only you can read)
- Never commit to git (already in `.gitignore`)

### What's Stored

```json
{
  "access_token": "...",
  "refresh_token": "...",
  "expires_at": 1234567890
}
```

This token file allows the script to authenticate **without storing your password in plain text**.

## Troubleshooting

### "2FA required but running non-interactively"

**Problem**: Cron job failed because token expired and needs re-authentication.

**Solution**: Run manually once to re-authenticate:
```bash
cd /home/jkozik/projects/ringcam
source venv/bin/activate
python ring_snapshot.py
```

### "Ring authentication failed"

**Possible causes**:
1. Invalid token (expired after months)
2. Ring password changed
3. Ring account issue

**Solution**:
1. Delete token file: `rm config/ring_token.json`
2. Run manually: `python ring_snapshot.py`
3. Enter 2FA code when prompted

### Camera Not Found

**Symptoms**:
```
WARNING - Camera not found: Bayou view from deck
INFO - Available cameras: ['Front Door', 'Backyard Cam', ...]
```

**Solution**:
- Check the log output for available camera names
- Update `config/ring_config.json` with exact name (case-sensitive)
- The script lists all available cameras to help you find the right name

## Your Specific Configuration

For "Bayou view from deck" at Osprey House:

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

## Testing Checklist

- [ ] Run script manually first time
- [ ] Enter 2FA code when prompted
- [ ] Verify `config/ring_token.json` created
- [ ] Check `images/sancap-bayou-view.jpg` exists
- [ ] Verify FTP upload succeeded
- [ ] Set up cron job
- [ ] Wait 5 minutes, check logs to confirm automated run works

## Quick Commands

```bash
# First-time manual run (interactive)
cd /home/jkozik/projects/ringcam
source venv/bin/activate
python ring_snapshot.py

# Check if token exists
ls -l config/ring_token.json

# View recent logs
tail -f logs/ring_snapshot_*.log

# Test cron wrapper
./run_snapshot.sh

# Check cron logs
tail -f logs/cron.log
```

## Summary

✅ **One-time setup**: Run manually, enter 2FA code  
✅ **Token saved**: Future runs automatic  
✅ **Cron works**: No more 2FA needed  
✅ **Lasts months**: Token refreshes automatically  
✅ **Re-auth easy**: Just run manually again if needed  

You're all set! 🎉
