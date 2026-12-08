"""
youtube_auth.py - connect Jarvis to Yamen's YouTube channel ONCE (opens the Google sign-in in the browser).

Before: Google Cloud Console -> new project -> enable "YouTube Data API v3" -> OAuth consent screen
(External, add yourself as test user) -> Credentials -> OAuth client ID -> "Desktop app" -> download JSON
and save it as C:\\Users\\yamen\\Jarvis\\youtube_client_secret.json
Then:  pip install google-api-python-client google-auth-oauthlib
       python youtube_auth.py          general channel -> youtube_token.json
       python youtube_auth.py gta      GTA channel     -> youtube_token_gta.json (sign in with the GTA channel's account)
"""
import os, sys
from google_auth_oauthlib.flow import InstalledAppFlow

HERE = os.path.dirname(os.path.abspath(__file__))
flow = InstalledAppFlow.from_client_secrets_file(os.path.join(HERE, "youtube_client_secret.json"),
                                                 ["https://www.googleapis.com/auth/youtube.upload"])
creds = flow.run_local_server(port=0)
name = "youtube_token_gta.json" if sys.argv[1:2] == ["gta"] else "youtube_token.json"
open(os.path.join(HERE, name), "w", encoding="utf-8").write(creds.to_json())
print("YouTube connected. Jarvis can now publish when you tap 🚀 in Telegram.")
