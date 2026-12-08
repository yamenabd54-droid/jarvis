"""
publish_instagram.py - publish a queued video as an Instagram Reel (Instagram Graph API, resumable upload,
no public video URL needed).

.env:  IG_USER_ID=...          the Instagram professional account id (python publish_instagram.py --whoami)
       IG_ACCESS_TOKEN=...     long-lived token (60 days) with instagram_basic + instagram_content_publish
       IG_GRAPH_VERSION=v23.0  optional
Channels (publish_manager.py): channel "gta" -> IG_GTA_USER_ID / IG_GTA_ACCESS_TOKEN,
       channel "main" -> IG_MAIN_USER_ID / IG_MAIN_ACCESS_TOKEN (falls back to IG_USER_ID / IG_ACCESS_TOKEN).

  python publish_instagram.py --check [gta|main] | --whoami [gta|main] | <queue_id> [gta|main]
"""
import json, os, sys, time, urllib.parse, urllib.request
import publish_common as pc


def _ver():
    return pc.env("IG_GRAPH_VERSION", "v23.0")


def keys(channel=None):
    """-> (user_id_key, token_key) for a channel; "main" falls back to the old single-account keys."""
    if channel in ("gta", "main"):
        u, t = "IG_%s_USER_ID" % channel.upper(), "IG_%s_ACCESS_TOKEN" % channel.upper()
        if channel == "main" and not pc.env(u) and not pc.env(t):
            return "IG_USER_ID", "IG_ACCESS_TOKEN"
        return u, t
    return "IG_USER_ID", "IG_ACCESS_TOKEN"


def _graph(method, path, params=None, timeout=60, channel=None):
    params = dict(params or {}, access_token=pc.env(keys(channel)[1]))
    url = "https://graph.facebook.com/%s/%s" % (_ver(), path)
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode("utf-8")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method), timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode("utf-8", "replace")[:300])


def check(channel=None):
    uk, tk = keys(channel)
    miss = pc.missing(uk, tk)
    if miss:
        return pc.result(False, error="Instagram%s not set up: fill %s in .env" % (" (%s)" % channel if channel else "", ", ".join(miss)))
    try:
        me = _graph("GET", pc.env(uk), {"fields": "username"}, channel=channel)
        return pc.result(True, ready=True, username=me.get("username"))
    except Exception as e:
        return pc.result(False, error="Instagram token/user id rejected: %s" % e)


def whoami(channel=None):
    """Prints the Instagram business account id behind the token's Facebook Pages."""
    if not pc.env(keys(channel)[1]):
        return pc.result(False, error="put %s in .env first" % keys(channel)[1])
    pages = _graph("GET", "me/accounts", {"fields": "name,instagram_business_account{id,username}"}, channel=channel).get("data", [])
    return pc.result(True, accounts=[{"page": p.get("name"), "IG_USER_ID": (p.get("instagram_business_account") or {}).get("id"),
                                       "username": (p.get("instagram_business_account") or {}).get("username")} for p in pages])


def publish(qid, dry_run=False, channel=None):
    item = pc.queue_get(qid)
    if not item:
        return pc.result(False, error="unknown video in queue")
    slot = "instagram" + ("_" + channel if channel else "")
    if (item.get("published") or {}).get(slot):
        return pc.result(True, url=item["published"][slot], already=True)
    _, desc, _ = pc.caption(item, 2200)
    if dry_run:
        return pc.result(True, dry_run=True, caption=desc[:120], account=keys(channel)[0])
    c = check(channel)
    if not c["ok"]:
        return c

    def g(m, path, prm=None):
        return _graph(m, path, prm, channel=channel)
    try:
        uid, token = pc.env(keys(channel)[0]), pc.env(keys(channel)[1])
        box = g("POST", "%s/media" % uid, {"media_type": "REELS", "upload_type": "resumable", "caption": desc, "share_to_feed": "true"})
        size = os.path.getsize(item["path"])
        up = urllib.request.Request(box["uri"], data=open(item["path"], "rb").read(), method="POST",
                                    headers={"Authorization": "OAuth " + token, "offset": "0", "file_size": str(size)})
        with urllib.request.urlopen(up, timeout=600) as r:
            r.read()
        for _ in range(60):                       # Instagram processes the video before it can be published
            st = g("GET", box["id"], {"fields": "status_code,status"})
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") == "ERROR":
                return pc.result(False, error="Instagram rejected the video: %s" % st.get("status"))
            time.sleep(5)
        media = g("POST", "%s/media_publish" % uid, {"creation_id": box["id"]})
        url = g("GET", media["id"], {"fields": "permalink"}).get("permalink", "")
        pc.queue_set(qid, published=dict(item.get("published") or {}, **{slot: url or media["id"]}), status="published")
        return pc.result(True, url=url or "instagram media %s" % media["id"])
    except Exception as e:
        return pc.result(False, error="Instagram: %s" % str(e)[:300])


if __name__ == "__main__":
    a = sys.argv[1:2]
    ch = sys.argv[2] if len(sys.argv) > 2 else None
    print(check(ch) if a == ["--check"] else whoami(ch) if a == ["--whoami"] else publish(sys.argv[1], channel=ch))
