"""
publish_youtube.py - upload a queued video as a YouTube Short (YouTube Data API v3).

Setup (once):  youtube_client_secret.json in Jarvis  ->  python youtube_auth.py  ->  youtube_token.json
.env (optional): YT_PRIVACY=public | unlisted | private   (default public)
Note: Google keeps uploads from an unverified API project PRIVATE until the project passes their audit.

  python publish_youtube.py --check          is YouTube set up?
  python publish_youtube.py <queue_id>       upload (normally called from the Telegram button)
"""
import os, sys
import publish_common as pc

SECRET = os.path.join(pc.HERE, "youtube_client_secret.json")
TOKEN = os.path.join(pc.HERE, "youtube_token.json")             # main / general channel


def token_file(channel=None):
    """gta -> youtube_token_gta.json (python youtube_auth.py gta); main/None -> youtube_token.json."""
    return os.path.join(pc.HERE, "youtube_token_gta.json") if channel == "gta" else TOKEN
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def check(channel=None):
    if not os.path.exists(SECRET):
        return pc.result(False, error="youtube_client_secret.json is missing in the Jarvis folder")
    if not os.path.exists(token_file(channel)):
        return pc.result(False, error="not connected yet: run  python youtube_auth.py%s  once" % (" gta" if channel == "gta" else ""))
    try:
        import googleapiclient, google_auth_oauthlib  # noqa: F401
    except ImportError:
        return pc.result(False, error="pip install google-api-python-client google-auth-oauthlib")
    return pc.result(True, ready=True)


def publish(qid, dry_run=False, channel=None):
    item = pc.queue_get(qid)
    if not item:
        return pc.result(False, error="unknown video in queue")
    slot = "youtube" + ("_" + channel if channel else "")
    tok = token_file(channel)
    if (item.get("published") or {}).get(slot):
        return pc.result(True, url=item["published"][slot], already=True)
    title, desc, tags = pc.caption(item, 4900)
    title = (title[:90] + " #Shorts")[:100]
    if dry_run:
        return pc.result(True, dry_run=True, title=title, tags=tags)
    c = check(channel)
    if not c["ok"]:
        return c
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        creds = Credentials.from_authorized_user_file(tok, SCOPES)
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            open(tok, "w", encoding="utf-8").write(creds.to_json())
        body = {"snippet": {"title": title, "description": desc, "tags": tags + ["Shorts"], "categoryId": "27", "defaultLanguage": "ar"},
                "status": {"privacyStatus": pc.env("YT_PRIVACY", "public"), "selfDeclaredMadeForKids": False}}
        yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
        res = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(item["path"], mimetype="video/mp4", resumable=True)).execute()
        url = "https://youtube.com/shorts/" + res["id"]
        pub = dict(item.get("published") or {}, **{slot: url})
        pc.queue_set(qid, published=pub, status="published")
        return pc.result(True, url=url)
    except Exception as e:
        return pc.result(False, error="YouTube: %s" % str(e)[:300])


if __name__ == "__main__":
    ch = sys.argv[2] if len(sys.argv) > 2 else None
    print(check(ch) if sys.argv[1:2] == ["--check"] else publish(sys.argv[1], channel=ch))
