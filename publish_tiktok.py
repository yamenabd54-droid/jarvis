"""
publish_tiktok.py - post a queued video to TikTok (Content Posting API, Direct Post, file upload).

.env:  TIKTOK_CLIENT_KEY=...       from developers.tiktok.com -> your app
       TIKTOK_CLIENT_SECRET=...
       TIKTOK_REDIRECT_URI=...     exactly as registered in the app (Login Kit)
       TIKTOK_PRIVACY=SELF_ONLY    until TikTok audits the app, only SELF_ONLY (private) is allowed
tiktok_token.json is written by:  python publish_tiktok.py --auth
tiktok_token_niche.json (2nd account, channel "niche") by:  python publish_tiktok.py --auth niche

Account 2 (@cyber_chronos_ai) can also post with browser cookies instead of the API (public posts, no app audit):
  cookies_tiktok.txt  (Netscape cookies.txt export of tiktok.com while logged in)  ->  tiktok-uploader + Edge, headless.
  Used first when the file exists AND tiktok-uploader is installed; otherwise the official API path below.

  python publish_tiktok.py --check [niche] | --auth [niche] | <queue_id> [niche]
"""
import base64, hashlib, json, os, secrets, sys, time, urllib.parse, urllib.request
import publish_common as pc

TOKEN = os.path.join(pc.HERE, "tiktok_token.json")


def token_file(channel=None):
    return os.path.join(pc.HERE, "tiktok_token_niche.json") if channel == "niche" else TOKEN
API = "https://open.tiktokapis.com"


def _post(path, body=None, form=None, token=None):
    headers = {"Content-Type": "application/json; charset=UTF-8"}
    data = json.dumps(body or {}).encode("utf-8")
    if form is not None:
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        data = urllib.parse.urlencode(form).encode("utf-8")
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, data=data, method="POST", headers=headers), timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode("utf-8", "replace")[:300])


def auth(channel=None):
    """One-time login: open the printed link, allow, then paste the full address you land on."""
    miss = pc.missing("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REDIRECT_URI")
    if miss:
        return pc.result(False, error="fill %s in .env first" % ", ".join(miss))
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_hex(8)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": pc.env("TIKTOK_CLIENT_KEY"), "scope": "user.info.basic,video.publish,video.upload",
        "response_type": "code", "redirect_uri": pc.env("TIKTOK_REDIRECT_URI"), "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print("1) Open this link and allow Jarvis:\n" + url)
    back = input("2) Paste the full address of the page you land on: ").strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)
    if q.get("state", [""])[0] != state or not q.get("code"):
        return pc.result(False, error="no code / state mismatch - try again")
    tok = _post("/v2/oauth/token/", form={"client_key": pc.env("TIKTOK_CLIENT_KEY"), "client_secret": pc.env("TIKTOK_CLIENT_SECRET"),
                                          "code": q["code"][0], "grant_type": "authorization_code",
                                          "redirect_uri": pc.env("TIKTOK_REDIRECT_URI"), "code_verifier": verifier})
    if "access_token" not in tok:
        return pc.result(False, error="TikTok: %s" % tok)
    tok["saved_at"] = time.time()
    json.dump(tok, open(token_file(channel), "w", encoding="utf-8"))
    return pc.result(True, connected=True, token=token_file(channel))


def _token(channel=None):
    tok = json.load(open(token_file(channel), encoding="utf-8"))
    if time.time() - tok.get("saved_at", 0) > int(tok.get("expires_in", 86400)) - 300:     # access token lives ~24 h
        new = _post("/v2/oauth/token/", form={"client_key": pc.env("TIKTOK_CLIENT_KEY"), "client_secret": pc.env("TIKTOK_CLIENT_SECRET"),
                                              "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        if "access_token" not in new:
            raise RuntimeError("token refresh failed, run  python publish_tiktok.py --auth  again: %s" % new)
        new["saved_at"] = time.time()
        json.dump(new, open(token_file(channel), "w", encoding="utf-8"))
        tok = new
    return tok["access_token"]


def check(channel=None):
    miss = pc.missing("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REDIRECT_URI")
    if miss:
        return pc.result(False, error="TikTok not set up: fill %s in .env" % ", ".join(miss))
    if not os.path.exists(token_file(channel)):
        return pc.result(False, error="not connected yet: run  python publish_tiktok.py --auth%s  once" % (" niche" if channel == "niche" else ""))
    try:
        info = _post("/v2/post/publish/creator_info/query/", token=_token(channel)).get("data", {})
        return pc.result(True, ready=True, user=info.get("creator_username"), privacy_options=info.get("privacy_level_options"))
    except Exception as e:
        return pc.result(False, error="TikTok: %s" % e)


COOKIES_NICHE = os.path.join(pc.HERE, "cookies_tiktok.txt")           # Netscape cookies.txt export
COOKIES_NICHE_JSON = os.path.join(pc.HERE, "cookies_tiktok.json")     # or a JSON export (list of cookie objects)
COOKIE_SUFFIX = {"niche": "", "arabic": "_arabic"}                     # each account has its own cookie files, never shared


def cookie_paths(channel="niche"):
    sfx = COOKIE_SUFFIX[channel]
    return (os.path.join(pc.HERE, "cookies_tiktok%s.txt" % sfx), os.path.join(pc.HERE, "cookies_tiktok%s.json" % sfx))


def _cookie_file(channel="niche"):
    for f in cookie_paths(channel):
        if os.path.exists(f) and os.path.getsize(f) >= 100:
            return f
    return None


def cookies_ready(channel="niche"):
    """-> (ready, why). Cookie posting needs the cookies file and the tiktok-uploader package."""
    if channel not in COOKIE_SUFFIX:
        return False, "cookie posting is only set up for accounts 2 and 3"
    if not _cookie_file(channel):
        return False, "missing %s or %s" % cookie_paths(channel)
    try:
        import tiktok_uploader  # noqa: F401
    except ImportError:
        return False, "tiktok-uploader is not installed"
    return True, "ok"


def publish_cookies(item, desc, channel="niche"):
    """Upload with the logged-in browser cookies (tiktok-uploader drives Edge headless). Never uses a password."""
    from tiktok_uploader.upload import upload_video
    import tiktok_uploader.upload as _up
    if not getattr(_up, "_jarvis_modal_fix", False):    # TikTok pops a modal (content check / tips) over the Post button
        _orig_post, _orig_desc = _up._post_video, _up._set_description

        def _set_description(page, description):      # the same modal also blocks the caption box
            _dismiss(page)
            return _orig_desc(page, description)
        _up._set_description = _set_description

        def _post_video(page):
            _dismiss(page)
            return _orig_post(page)

        _orig_inter = _up._set_interactivity

        def _set_interactivity(page, *a, **k):          # the onboarding tour already covers the page here
            _dismiss(page)
            return _orig_inter(page, *a, **k)
        _up._set_interactivity = _set_interactivity

        def _dismiss(page):
            try:                                        # TikTok's onboarding tour (react-joyride) overlays the caption box and Post
                page.add_style_tag(content="#react-joyride-portal,.react-joyride__overlay,.react-joyride__spotlight,"
                                           "[id^='react-joyride-step']{display:none!important;pointer-events:none!important}")
            except Exception:
                pass
            for _ in range(3):
                modal = page.locator(".TUXModal-overlay, [data-floating-ui-portal] .common-modal-body")
                if not modal.count() or not modal.first.is_visible():
                    break
                page.keyboard.press("Escape")
                page.wait_for_timeout(600)
                for txt in ("Post now", "Continue", "Got it", "Not now", "Turn on", "OK"):
                    b = page.locator("[data-floating-ui-portal] button:has-text('%s')" % txt)
                    if b.count() and b.first.is_visible():
                        b.first.click()
                        page.wait_for_timeout(800)
                        break
        _up._post_video = _post_video
        _up._jarvis_modal_fix = True
    import contextlib

    class _NoCookieEcho:                               # tiktok_uploader/auth.py prints every session cookie to stdout (= the bot log)
        def __init__(self, s):
            self.s = s

        def write(self, t):
            return 0 if "Adding cookie" in t else self.s.write(t)

        def flush(self):
            self.s.flush()
    with contextlib.redirect_stdout(_NoCookieEcho(sys.stdout)):
        return _upload_cookies(item, desc, channel)


def _upload_cookies(item, desc, channel="niche"):
    from tiktok_uploader.upload import upload_video
    f = _cookie_file(channel)
    if f.endswith(".json"):                            # JSON export -> cookies_list (name, value, domain, path ...)
        raw = json.load(open(f, encoding="utf-8"))
        raw = raw.get("cookies", raw) if isinstance(raw, dict) else raw
        cl = [{"name": c["name"], "value": c["value"], "domain": c.get("domain", ".tiktok.com"), "path": c.get("path", "/")}
              for c in raw if c.get("name") and "value" in c]
        failed = upload_video(item["path"], description=desc[:2150], cookies_list=cl, browser="edge", headless=True)
    else:
        failed = upload_video(item["path"], description=desc[:2150], cookies=f, browser="edge", headless=True)
    if failed:
        return pc.result(False, error="tiktok-uploader could not post (cookies expired? re-export %s)" % f)
    return pc.result(True, via="cookies", url="https://www.tiktok.com/@me")


def publish(qid, dry_run=False, channel=None):
    item = pc.queue_get(qid)
    if not item:
        return pc.result(False, error="unknown video in queue")
    if (item.get("published") or {}).get("tiktok"):
        return pc.result(True, url=item["published"]["tiktok"], already=True)
    _, desc, _ = pc.caption(item, 2200)
    if dry_run:
        return pc.result(True, dry_run=True, title=desc[:120])
    ok, why = cookies_ready(channel)
    if ok:
        try:
            r = publish_cookies(item, desc, channel)
        except Exception as e:
            r = pc.result(False, error="tiktok cookies upload: %s" % str(e)[:200])
        if r.get("ok"):
            pub = dict(item.get("published") or {}, tiktok=r.get("url"))
            pc.queue_set(qid, published=pub)
        return r
    c = check(channel)
    if not c["ok"]:
        return c
    try:
        token = _token(channel)
        privacy = pc.env("TIKTOK_PRIVACY", "SELF_ONLY")
        if c.get("privacy_options") and privacy not in c["privacy_options"]:
            privacy = c["privacy_options"][0]
        size = os.path.getsize(item["path"])
        init = _post("/v2/post/publish/video/init/", token=token, body={
            "post_info": {"title": desc, "privacy_level": privacy, "disable_duet": False, "disable_comment": False,
                          "disable_stitch": False, "video_cover_timestamp_ms": 1000},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}})
        d = init.get("data") or {}
        if not d.get("upload_url"):
            return pc.result(False, error="TikTok init: %s" % init.get("error"))
        put = urllib.request.Request(d["upload_url"], data=open(item["path"], "rb").read(), method="PUT",
                                     headers={"Content-Type": "video/mp4", "Content-Range": "bytes 0-%d/%d" % (size - 1, size)})
        with urllib.request.urlopen(put, timeout=600) as r:
            r.read()
        for _ in range(60):
            st = (_post("/v2/post/publish/status/fetch/", token=token, body={"publish_id": d["publish_id"]}).get("data") or {})
            if st.get("status") == "PUBLISH_COMPLETE":
                break
            if st.get("status") == "FAILED":
                return pc.result(False, error="TikTok: %s" % st.get("fail_reason"))
            time.sleep(5)
        note = "tiktok publish_id %s (%s)" % (d["publish_id"], privacy)
        pc.queue_set(qid, published=dict(item.get("published") or {}, tiktok=note), status="published")
        return pc.result(True, url=note)
    except Exception as e:
        return pc.result(False, error="TikTok: %s" % str(e)[:300])


if __name__ == "__main__":
    a = sys.argv[1:3]
    ch = "niche" if "niche" in a else "arabic" if "arabic" in a else None
    print(check(ch) if a[:1] == ["--check"] else auth(ch) if a[:1] == ["--auth"] else publish(a[0], channel=ch))
