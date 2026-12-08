"""
ig_login_niche.py - one-time Instagram login for account 2 (@cybe.rch) -> session_insta.json in the project folder.

Run it YOURSELF in a terminal (it may ask for the code Instagram sends):
    python ig_login_niche.py            reuse a live session_insta.json, else ONE password login, save the session
    python ig_login_niche.py --check    only test the saved session (never uses the password)

Reads from .env (missing keys give a clear message, never a KeyError):
    IG_NICHE_USERNAME=cybe.rch
    IG_NICHE_PASSWORD=...
After this, publishing uses session_insta.json only (publish_manager.ig_session_client): no further password logins,
so Instagram has no reason to ask for codes again. The password can be removed from .env afterwards.
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import publish_common as pc
import publish_manager as pm

SESSION = os.path.join(HERE, "session_insta.json")


def alive():
    """-> username if session_insta.json works, else None."""
    if not os.path.exists(SESSION):
        return None
    cl = pm._ig_new_client(False)
    try:
        cl.load_settings(SESSION)
        cl.account_info()
        return cl.username or pc.env("IG_NICHE_USERNAME")
    except Exception as e:
        print("saved session does not work:", type(e).__name__, str(e)[:120])
        return None


def login():
    user = (pc.env("IG_NICHE_USERNAME") or "").strip().lstrip("@")
    pw = pc.env("IG_NICHE_PASSWORD") or ""
    if not user or not pw:
        print("Missing in .env: %s. Add them, then run again." % ", ".join(
            k for k, v in (("IG_NICHE_USERNAME", user), ("IG_NICHE_PASSWORD", pw)) if not v))
        return 1
    cl = pm._ig_new_client(True)                    # asks for the code in this terminal if Instagram wants one
    try:
        cl.login(user, pw)
    except Exception as e:
        print("Login failed (%s): %s" % (type(e).__name__, str(e)[:200]))
        print("Do not retry many times in a row. Log in once on the phone, approve the device, then try again.")
        return 1
    cl.dump_settings(SESSION)
    info = cl.account_info()
    print("OK: logged in as @%s, session saved to %s" % (info.username, SESSION))
    if info.username.lower() != user.lower():
        print("Warning: .env says %s but Instagram says %s" % (user, info.username))
    return 0


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    u = alive()
    if u:
        print("OK: session_insta.json is alive (@%s). Nothing to do." % u)
        sys.exit(0)
    if "--check" in sys.argv:
        print("No working session_insta.json. Run: python ig_login_niche.py")
        sys.exit(1)
    sys.exit(login())
