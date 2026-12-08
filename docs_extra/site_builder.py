#!/usr/bin/env python3
"""
site_builder.py  -  Jarvis mini landing-page generator.

Takes a local business's details and writes a clean, responsive one-page
website for it. Legit use: build a page for a business that HIRED you (or
asked for one). Does not scrape anyone and does not contact anyone.

Usage:
  python site_builder.py --name "Cafe Nour" --category "Cafe" \
      --address "Hauptstr. 1, 70178 Stuttgart" --phone "+49 711 123456" \
      --hours "Mon-Sat 8-18" --email info@example.com --out cafe_nour.html

  or:  python site_builder.py --json business.json
"""
import argparse, json, html, os, pathlib, sys

TEMPLATE = """<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} - {category}</title>
<style>
:root{{--bg:#0f1420;--card:#172033;--ink:#eaf2ff;--muted:#9fb2cc;--accent:{accent};--line:#26324a}}
*{{box-sizing:border-box}}
body{{margin:0;font-family:system-ui,Segoe UI,Tahoma,sans-serif;background:var(--bg);color:var(--ink);line-height:1.6}}
.wrap{{max-width:860px;margin:0 auto;padding:0 20px}}
header{{padding:72px 0 48px;text-align:center;background:radial-gradient(ellipse at 50% 0%,{accent}22,transparent 60%)}}
h1{{font-size:clamp(2rem,6vw,3.2rem);margin:0 0 10px}}
.tag{{color:var(--accent);letter-spacing:.2em;text-transform:uppercase;font-size:.8rem;font-weight:700}}
.lead{{color:var(--muted);max-width:44ch;margin:14px auto 0}}
.cta{{display:inline-block;margin-top:26px;background:var(--accent);color:#06121f;font-weight:700;padding:13px 26px;border-radius:10px;text-decoration:none}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin:40px 0}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px}}
.card h3{{margin:0 0 6px;font-size:1rem;color:var(--accent)}}
.card p{{margin:0;color:var(--muted)}}
footer{{border-top:1px solid var(--line);margin-top:40px;padding:28px 0;color:var(--muted);font-size:.9rem;text-align:center}}
a{{color:var(--accent)}}
</style>
</head>
<body>
<header><div class="wrap">
  <div class="tag">{category}</div>
  <h1>{name}</h1>
  <p class="lead">{about}</p>
  {cta}
</div></header>
<main class="wrap">
  <div class="grid">
    <div class="card"><h3>Adresse</h3><p>{address}</p></div>
    <div class="card"><h3>Telefon</h3><p><a href="tel:{phone_raw}">{phone}</a></p></div>
    <div class="card"><h3>Oeffnungszeiten</h3><p>{hours}</p></div>
    {email_card}
  </div>
</main>
<footer class="wrap">(c) {name} - {address}<br><span style="font-size:.8em">Seite erstellt mit Jarvis site_builder</span></footer>
</body>
</html>
"""

def build(b):
    name = html.escape(b.get("name", "Business"))
    category = html.escape(b.get("category", ""))
    address = html.escape(b.get("address", ""))
    phone = html.escape(b.get("phone", ""))
    phone_raw = "".join(c for c in b.get("phone", "") if c.isdigit() or c == "+")
    hours = html.escape(b.get("hours", "auf Anfrage"))
    about = html.escape(b.get("about", f"Willkommen bei {b.get('name','uns')}. Schauen Sie vorbei."))
    accent = b.get("accent", "#4fc3ff")
    email = b.get("email", "")
    email_card = f'<div class="card"><h3>E-Mail</h3><p><a href="mailto:{html.escape(email)}">{html.escape(email)}</a></p></div>' if email else ""
    cta = f'<a class="cta" href="tel:{phone_raw}">Jetzt anrufen</a>' if phone_raw else ""
    return TEMPLATE.format(name=name, category=category, address=address, phone=phone,
                           phone_raw=phone_raw, hours=hours, about=about, accent=accent,
                           email_card=email_card, cta=cta)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    for f in ("name", "category", "address", "phone", "hours", "email", "about", "accent"):
        ap.add_argument("--" + f)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.json:
        b = json.loads(pathlib.Path(a.json).read_text(encoding="utf-8"))
    else:
        b = {k: getattr(a, k) for k in ("name", "category", "address", "phone", "hours", "email", "about", "accent") if getattr(a, k)}
    if not b.get("name"):
        print("need at least --name"); sys.exit(1)
    # previews are saved locally for manual review only - never published, never sent
    if a.out:
        out = pathlib.Path(a.out)
    else:
        prev = pathlib.Path(os.path.expanduser("~")) / "Desktop" / "Jarvis_Previews"
        prev.mkdir(parents=True, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in b["name"]).strip("_") or "landing"
        out = prev / f"{safe}.html"
    out.write_text(build(b), encoding="utf-8")
    print(f"PREVIEW saved locally (review by hand, not sent): {out.resolve()}")

if __name__ == "__main__":
    main()
