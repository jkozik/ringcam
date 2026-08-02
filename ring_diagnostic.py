#!/usr/bin/env python3
"""
Ring Authentication Diagnostic Tool
Helps identify what's failing with Ring API authentication
"""

import sys
from pathlib import Path

try:
    from ring_doorbell import Ring, Auth
    from oauthlib.oauth2 import MissingTokenError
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
        
    except MissingTokenError as e:
        print("✓ 2FA required (this is normal)")
        print(f"   Error details: {e}")
        print()
        
        code = input("Enter the 2FA code you received: ").strip()
        
        print(f"Step 2: Submitting 2FA code: {code}")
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
    
    devices = ring.devices()
    print()
    print("✓ Successfully connected to Ring!")
    print()
    print("=" * 60)
    print("Your Ring Devices:")
    print("=" * 60)
    
    # List doorbells
    doorbells = devices.get('doorbots', [])
    if doorbells:
        print("\nDoorbells:")
        for db in doorbells:
            print(f"  - {db.name}")
    
    # List cameras
    cameras = devices.get('stickup_cams', [])
    if cameras:
        print("\nStickup Cameras:")
        for cam in cameras:
            print(f"  - {cam.name}")
    
    # List other devices
    other = devices.get('other', [])
    if other:
        print("\nOther Devices:")
        for dev in other:
            print(f"  - {dev.name}")
    
    # List locations
    try:
        locations = ring.groups()
        print("\nRing Locations:")
        for loc in locations:
            print(f"  - {loc.get('name', 'Unknown')}")
    except:
        pass
    
    print()
    print("=" * 60)
    print("Token Information:")
    print("=" * 60)
    print(f"Access token: {auth.token.get('access_token', '')[:20]}...")
    print(f"Refresh token: {auth.token.get('refresh_token', '')[:20]}...")
    print(f"Expires at: {auth.token.get('expires_at', 'Unknown')}")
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
            json.dump(auth.token, f)
        os.chmod(token_file, 0o600)
        print(f"✓ Token saved to {token_file}")
        print("  You can now run the main script!")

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


