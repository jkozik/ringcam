from ring_doorbell import Auth
from ring_doorbell.exceptions import Requires2FAError

auth = Auth("TokenTest/1.0")

username = "jackkozik@email.com"  
password = "Klick?123"  # Use new password after you changed it

try:
    auth.fetch_token(username, password)
except Requires2FAError:
    code = input("2FA code: ")
    auth.fetch_token(username, password, code)

print("Auth object type:", type(auth))
print("\nAuth attributes (non-private):")
for attr in dir(auth):
    if not attr.startswith('_'):
        print(f"  {attr}")

print("\n\nTrying to access token data:")
print("Has 'token' attr:", hasattr(auth, 'token'))
print("Has '_token' attr:", hasattr(auth, '_token'))
print("Has '_oauth' attr:", hasattr(auth, '_oauth'))

# Try different ways to get token
if hasattr(auth, '_token'):
    print("\n_token value:", auth._token)
