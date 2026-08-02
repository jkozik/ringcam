#!/usr/bin/env python3
"""
Ring Authentication Diagnostic Tool - v0.9.13 Compatible
Handles new RingDevices object API
"""

import sys
from pathlib import Path

try:
    from ring_doorbell import Ring, Auth
    from ring_doorbell.exceptions import Requires2FAError
    import ring_doorbell
except ImportError:
    print("Error: ring-doorbell not installed")
    print("Run: pip install ring-doorbell")
    sys.exit(1)

print("=" * 60)
print("Ring Authentication Diagnostic")
print("=" * 60)
print(f"ring-doorbell version: {ring_doorbell.__version__}")
print()

# Get credentials
username = input("Enter your Ring email: ").strip()
password = input("Enter your Ring password: ").strip()

print()
print("Attempting authentication...")
print("(You should receive a 2FA code shortly)")
print()

try:
    # Create auth object
    auth = Auth("RingDiagnostic/1.0")
    
    print("Step 1: Calling fetch_token...")
    try:
        auth.fetch_token(username, password)
        print("✓ Authentication successful without 2FA!")
        
    except Requires2FAError:
        print("✓ 2FA required (this is expected)")
        print()
        
        code = input("Enter the 2FA code you received: ").strip()
        
        print(f"Step 2: Submitting 2FA code...")
        auth.fetch_token(username, password, code)
        print("✓ 2FA authentication successful!")
        
    except Exception as e:
        print(f"✗ Authentication failed at fetch_token:")
        print(f"   Error type: {type(e).__name__}")
        print(f"   Error message: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print()
    print("Step 3: Creating Ring object...")
    ring = Ring(auth)
    
    print("Step 4: Fetching devices...")
    ring.update_data()
    
    print()
    print("✓ Successfully connected to Ring!")
    print()
    print("=" * 60)
    print("Your Ring Devices:")
    print("=" * 60)
    
    # In v0.9.x, devices() returns a RingDevices object with direct attributes
    devices = ring.devices()
    
    # List doorbells
    doorbells = devices.doorbots  # Changed from devices.get('doorbots', [])
    if doorbells:
        print("\nDoorbells:")
        for db in doorbells:
            print(f"  - {db.name} (ID: {db.device_id})")
    
    # List stickup cameras
    cameras = devices.stickup_cams  # Changed from devices.get('stickup_cams', [])
    if cameras:
        print("\nStickup Cameras:")
        for cam in cameras:
            print(f"  - {cam.name} (ID: {cam.device_id})")
    
    # List other devices
    other = devices.other  # Changed from devices.get('other', [])
    if other:
        print("\nOther Devices:")
        for dev in other:
            print(f"  - {dev.name} (ID: {dev.device_id})")
    
    # Count total devices
    total = len(doorbells) + len(cameras) + len(other)
    print(f"\nTotal devices: {total}")
    
    # List locations
    try:
        locations = ring.groups()
        if locations:
            print("\nRing Locations:")
            for loc in locations:
                print(f"  - {loc.get('name', 'Unknown')}")
    except Exception as e:
        print(f"\nCould not fetch locations: {e}")
    
    print()
    print("=" * 60)
    print("Token Information:")
    print("=" * 60)
    if hasattr(auth, 'token') and auth.token:
        print(f"Access token: {auth.token.get('access_token', '')[:20]}...")
        print(f"Refresh token: {auth.token.get('refresh_token', '')[:20]}...")
        print(f"Expires at: {auth.token.get('expires_at', 'Unknown')}")
    else:
        print("Token object not accessible")
    print()
    print("This token can be saved to config/ring_token.json")
    print("=" * 60)
    
    # Offer to save token
    save = input("\nSave this token to config/ring_token.json? (y/n): ").strip().lower()
    if save == 'y':
        import json
        import os
        
        config_dir = Path(__file__).parent / "config"
        config_dir.mkdir(exist_ok=True)
        token_file = config_dir / "ring_token.json"
        
        with open(token_file, 'w') as f:
            json.dump(auth.token, f, indent=2)
        os.chmod(token_file, 0o600)
        print(f"✓ Token saved to {token_file}")
        print("  You can now run the main script!")
        print()
        print("Next steps:")
        print("  1. Update ring_snapshot.py with the v0.9.x API changes")
        print("  2. Run: python ring_snapshot.py")
        print("  3. Set up cron job")

except Exception as e:
    print()
    print("=" * 60)
    print("✗ AUTHENTICATION FAILED")
    print("=" * 60)
    print(f"Error type: {type(e).__name__}")
    print(f"Error message: {e}")
    print()
    print("Full traceback:")
    import traceback
    traceback.print_exc()
    sys.exit(1)



