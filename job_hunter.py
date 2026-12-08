"""
job_hunter.py - job search for Yamen through the official, free job board of the Bundesagentur fuer Arbeit
(rest.arbeitsagentur.de, public API key "jobboerse-jobsuche"). It lists StepStone, Indeed, company and partner
ads too, so no scraping of StepStone/Indeed is needed: those sites block bots, and Jarvis does not get around bot checks.
Their search pages are added as plain links for Yamen to open himself.

  python job_hunter.py "Koch" "Stuttgart" [count] [--radius 25] [--send]
  python job_hunter.py call search <args.json> <out.json>        (bridge used by server.ps1)

Every result: title, company, city, key requirements, apply link / e-mail, reference number.
The last search is saved in logs/jobs/last.json so "Anschreiben fuer Job 2" can use the full job text.
"""
import base64, datetime, json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
HEADERS = {"X-API-Key": "jobboerse-jobsuche", "User-Agent": "Jarvis-Jobsuche/1.0 (personal use)", "Accept": "application/json"}
LAST = os.path.join(HERE, "logs", "jobs", "last.json")
DELAY = 1.2                     # polite pause between detail requests
REQ = re.compile(r"(?i)(ausbildung|erfahrung|kenntnisse|deutsch|englisch|führerschein|fuehrerschein|zuverlässig|teamf|"
                 r"belastbar|hygiene|haccp|schicht|wochenende|abgeschlossen|berufserfahrung|qualifikation|voraussetzung|"
                 r"du bringst|sie bringen|ihr profil|dein profil|anforderung|gesundheitszeugnis|infektionsschutz)")
PROFILE_HEAD = re.compile(r"(?i)^(ihr profil|dein profil|das bringst du mit|das bringen sie mit|was du mitbringst|was sie mitbringen|"
                          r"anforderungen|voraussetzungen|qualifikation(en)?|wir erwarten|profil)\b")
NEXT_HEAD = re.compile(r"(?i)^(wir bieten|das bieten wir|was wir bieten|unser angebot|benefits|deine vorteile|ihre vorteile|"
                       r"kontakt|bewerbung|über uns|ueber uns|deine aufgaben|ihre aufgaben|aufgaben)\b")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _get(path, params=None, timeout=25):
    url = API + path + (("?" + urllib.parse.urlencode(params)) if params else "")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError("Jobboerse HTTP %s" % e.code)
        except urllib.error.URLError as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise RuntimeError("Jobboerse not reachable: %s" % e.reason)


def requirements(text, limit=5):
    """Key requirement lines: the 'Ihr Profil' block if there is one, else lines with requirement words."""
    lines = [re.sub(r"^[\s\-•*·▪●✓✔–]+", "", l).strip() for l in str(text or "").replace("\r", "").split("\n")]
    lines = [l for l in lines if 3 < len(l) < 220]
    block, inside = [], False
    for l in lines:
        if PROFILE_HEAD.match(l):
            inside = True
            continue
        if inside and NEXT_HEAD.match(l):
            break
        if inside:
            block.append(l)
    picked = block or [l for l in lines if REQ.search(l)]
    out = []
    for l in picked:
        if l not in out:
            out.append(l)
    return out[:limit]


def details(refnr):
    return _get("/v4/jobdetails/" + base64.b64encode(refnr.encode("utf-8")).decode("ascii"))


def search(keyword, location="Stuttgart", count=5, radius=25, with_details=True):
    """-> {"ok", "jobs": [card...], "more_links": {...}}. Never raises."""
    try:
        count = max(1, min(15, int(count or 5)))
        d = _get("/v6/jobs", {"was": keyword, "wo": location, "umkreis": int(radius or 25), "size": count, "page": 1,
                             "angebotsart": 1})
        jobs = []
        for i, j in enumerate(d.get("ergebnisliste") or [], 1):
            loc = ((j.get("stellenlokationen") or [{}])[0].get("adresse") or {})
            ref = j.get("referenznummer", "")
            card = {"n": i, "title": j.get("stellenangebotsTitel") or j.get("hauptberuf", ""), "company": j.get("firma", ""),
                    "city": " ".join(x for x in (loc.get("plz"), loc.get("ort")) if x), "distance_km": j.get("entfernung"),
                    "since": j.get("datumErsteVeroeffentlichung", ""), "ref": ref,
                    "link": j.get("externeURL") or "https://www.arbeitsagentur.de/jobsuche/jobdetail/" + ref,
                    "ba_link": "https://www.arbeitsagentur.de/jobsuche/jobdetail/" + ref,
                    "zeitarbeit": None, "requirements": [], "email": "", "description": ""}
            if with_details and ref:
                time.sleep(DELAY)
                try:
                    x = details(ref)
                    desc = x.get("stellenangebotsBeschreibung") or ""
                    card.update(description=desc, requirements=requirements(desc), zeitarbeit=x.get("istArbeitnehmerUeberlassung"))
                    mails = EMAIL.findall(desc)
                    card["email"] = mails[0] if mails else ""
                except Exception as e:
                    card["detail_error"] = str(e)[:120]
            jobs.append(card)
        res = {"ok": True, "keyword": keyword, "location": location, "total": d.get("maxErgebnisse"), "jobs": jobs,
               "more_links": {"StepStone": "https://www.stepstone.de/jobs/%s/in-%s" % (urllib.parse.quote(keyword.lower()), urllib.parse.quote(location.lower())),
                              "Indeed": "https://de.indeed.com/jobs?" + urllib.parse.urlencode({"q": keyword, "l": location})},
               "at": datetime.datetime.now().isoformat(timespec="seconds")}
        os.makedirs(os.path.dirname(LAST), exist_ok=True)
        json.dump(res, open(LAST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        res["text"] = cards_text(res)
        return res
    except Exception as e:
        return {"ok": False, "error": str(e)[:300], "text": "❌ ما قدرت دوّر على وظائف هلأ: %s" % str(e)[:200]}


def last_job(n):
    """Job number n from the last search (for the cover letter)."""
    try:
        jobs = json.load(open(LAST, encoding="utf-8")).get("jobs") or []
        return next((j for j in jobs if int(j["n"]) == int(n)), None)
    except Exception:
        return None


def cards_text(res):
    if not res.get("jobs"):
        return "🔎 ما لقيت وظائف «%s» بـ %s. جرّب كلمة تانية أو مسافة أكبر." % (res.get("keyword"), res.get("location"))
    out = ["🔎 %s وظيفة «%s» حوالين %s (عرضتلك %d):" % (res.get("total") or "?", res["keyword"], res["location"], len(res["jobs"]))]
    for j in res["jobs"]:
        out.append("")
        out.append("%d) %s" % (j["n"], j["title"]))
        out.append("🏢 %s%s" % (j["company"], " (Zeitarbeit)" if j.get("zeitarbeit") else ""))
        out.append("📍 %s%s" % (j["city"], " · %s km" % j["distance_km"] if j.get("distance_km") is not None else ""))
        for r in j.get("requirements") or []:
            out.append("  • " + r[:110])
        if j.get("email"):
            out.append("✉️ " + j["email"])
        out.append("🔗 " + j["link"])
    out.append("")
    out.append("بدك Anschreiben لوحدة منهن؟ قلّي «اعملي Anschreiben للوظيفة رقم 2».")
    out.append("كمان: StepStone %s | Indeed %s" % (res["more_links"]["StepStone"], res["more_links"]["Indeed"]))
    return "\n".join(out)


# ---------- Pixel HQ telemetry (web_hq/) ----------
try:
    import hq_telemetry as _hq
    search = _hq.traced("jobs", lambda keyword, *a, **k: "Scraping jobs: %s" % keyword,
                        done=lambda r: "%d jobs found" % len(r.get("jobs") or []))(search)
except Exception:
    pass


if __name__ == "__main__":
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = sys.argv[1:]
    if a[:1] == ["call"]:
        args = json.load(open(a[2], encoding="utf-8-sig")) if os.path.exists(a[2]) else {}
        r = search(args.get("keyword", ""), args.get("location") or "Stuttgart", args.get("count") or 5, args.get("radius") or 25)
        r.pop("jobs_full", None)
        slim = dict(r, jobs=[{k: v for k, v in j.items() if k != "description"} for j in r.get("jobs") or []])
        json.dump(slim, open(a[3], "w", encoding="utf-8"), ensure_ascii=False)
        sys.exit(0)
    if not a:
        print(__doc__)
        sys.exit(0)
    send = "--send" in a
    radius = 25
    if "--radius" in a:
        radius = int(a[a.index("--radius") + 1])
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] != "--radius")]
    r = search(pos[0], pos[1] if len(pos) > 1 else "Stuttgart", pos[2] if len(pos) > 2 else 5, radius)
    print(r.get("text"))
    if send and r.get("ok"):
        import gold_alert
        gold_alert.send_telegram(r["text"][:4000])
    sys.exit(0 if r.get("ok") else 1)
