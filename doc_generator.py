"""
doc_generator.py - German application documents as clean PDFs (fpdf2, pure Python, no GTK needed on Windows).

  Anschreiben  DIN-5008-style letter: sender, recipient, date, bold subject, salutation, body, closing, Anlagen
  Lebenslauf   modern one-column CV from applicant.json (photo optional)

Your data: applicant.json (name, address, phone, e-mail, experience, ...). Empty fields are simply left out.
Output:    Documents\\Jarvis\\Bewerbungen\\*.pdf

  python doc_generator.py anschreiben --job 2                         job 2 of the last job_hunter search
  python doc_generator.py anschreiben --title "Koch (m/w/d)" --company "Eltoa" [--details "..."] [--body-file text.txt]
  python doc_generator.py lebenslauf
  python doc_generator.py call cover_letter|cv <args.json> <out.json>   (bridge used by server.ps1)
"""
import datetime, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.expanduser("~"), "Documents", "Jarvis", "Bewerbungen")
APPLICANT = os.path.join(HERE, "applicant.json")
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
NO_WINDOW = 0x08000000
ACCENT = (24, 62, 110)


def need_fpdf():
    try:
        import fpdf
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "fpdf2"], capture_output=True, timeout=600,
                       creationflags=NO_WINDOW)
        import fpdf
    return fpdf


def applicant():
    try:
        return json.load(open(APPLICANT, encoding="utf-8-sig"))
    except Exception:
        return {"name": "Mohamad Yamen Abdullah"}


def _pdf():
    fpdf = need_fpdf()
    pdf = fpdf.FPDF(format="A4", unit="mm")
    reg, bold = os.path.join(FONTS, "arial.ttf"), os.path.join(FONTS, "arialbd.ttf")
    if os.path.exists(reg):
        pdf.add_font("Body", "", reg)
        pdf.add_font("Body", "B", bold if os.path.exists(bold) else reg)
        pdf.add_font("Body", "I", os.path.join(FONTS, "ariali.ttf") if os.path.exists(os.path.join(FONTS, "ariali.ttf")) else reg)
    else:                                   # core font fallback (no umlaut problems with latin-1)
        pdf.core_fonts_encoding = "latin-1"
    pdf.set_auto_page_break(True, margin=20)
    return pdf


def _font(pdf, style="", size=11):
    pdf.set_font("Body" if "body" in pdf.fonts else "Helvetica", style, size)


def _safe(name):
    return re.sub(r"[^A-Za-z0-9ÄÖÜäöüß_-]+", "_", name).strip("_")[:40] or "Firma"


def _out(prefix, company=""):
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, "%s_%s_%s.pdf" % (prefix, _safe(company) if company else _safe(applicant().get("name", "")),
                                              datetime.date.today().strftime("%Y-%m-%d")))


# ---------- Anschreiben ----------

def default_body(job_title, company, details=""):
    """Plain German fallback when Jarvis did not write a tailored body. Uses only facts from applicant.json."""
    a = applicant()
    d = (details or "").lower()
    extra = []
    if "haccp" in d or "hygiene" in d:
        extra.append("Sauberes Arbeiten nach HACCP ist für mich selbstverständlich.")
    if "team" in d:
        extra.append("Ich arbeite gern im Team und behalte auch im vollen Service den Überblick.")
    if "führerschein" in d or "fuehrerschein" in d:
        extra.append("Einen Führerschein der Klasse B besitze ich.")
    if "wochenende" in d or "schicht" in d:
        extra.append("Schicht- und Wochenenddienste sind für mich kein Problem.")
    p1 = ("mit großem Interesse habe ich Ihre Stellenanzeige als %s gelesen. Gerne möchte ich mein Können in Ihrer Küche "
          "bei %s einbringen." % (job_title, company))
    p2 = ("Meine Ausbildung zum Koch habe ich im Mövenpick Hotel Stuttgart Airport absolviert und im Juli 2025 erfolgreich vor der "
          "IHK abgeschlossen. Danach habe ich als Koch in verschiedenen Küchen in Stuttgart gearbeitet. Dabei habe ich gelernt, "
          "auch unter Zeitdruck sauber, schnell und zuverlässig zu arbeiten.")
    p3 = " ".join(extra) or "Ich bin belastbar, pünktlich und arbeite gern im Team."
    p4 = ("Ich stehe Ihnen ab sofort zur Verfügung. Über die Einladung zu einem persönlichen Gespräch oder einem Probearbeiten "
          "freue ich mich sehr.")
    return "\n\n".join([p1, p2, p3, p4])


def cover_letter(job_title, company, recipient="Sehr geehrte Damen und Herren", details="", body="", company_address="",
                 job=None, city=None):
    """-> {"ok", "path", "msg"}. body = the letter text written by Jarvis (German); empty -> safe template."""
    try:
        if job:                                       # job number from the last search
            import job_hunter
            j = job_hunter.last_job(job)
            if not j:
                return {"ok": False, "msg": "ما لقيت وظيفة رقم %s بآخر بحث. دوّر من جديد أول." % job}
            job_title = job_title or j["title"]
            company = company or j["company"]
            details = details or j.get("description", "")
            company_address = company_address or j.get("city", "")
        if not job_title or not company:
            return {"ok": False, "msg": "لازم اسم الوظيفة واسم الشركة (أو رقم وظيفة من آخر بحث)."}
        a = applicant()
        body = (body or "").strip() or default_body(job_title, company, details)
        body = re.sub(r"^(sehr geehrte[^\n]*|hallo[^\n]*)\n+", "", body, flags=re.I)                 # salutation is added here
        body = re.sub(r"\n*(mit freundlichen grüßen|mit freundlichen gruessen|viele grüße)[\s\S]*$", "", body, flags=re.I)
        salutation = (recipient or "Sehr geehrte Damen und Herren").strip().rstrip(",") + ","
        pdf = _pdf()
        pdf.add_page()
        pdf.set_margins(25, 20, 20)
        # sender (top right, small)
        _font(pdf, "B", 12)
        pdf.set_xy(25, 18)
        pdf.cell(0, 6, a.get("name", ""), align="R", new_x="LMARGIN", new_y="NEXT")
        _font(pdf, "", 9.5)
        for line in (a.get("street"), a.get("city"), a.get("phone"), a.get("email")):
            if line:
                pdf.cell(0, 4.6, line, align="R", new_x="LMARGIN", new_y="NEXT")
        # recipient block (DIN 5008 address field ~45 mm from top)
        pdf.set_xy(25, 50)
        _font(pdf, "", 7.5)
        pdf.set_text_color(110, 110, 110)
        pdf.cell(0, 4, " · ".join(x for x in (a.get("name"), a.get("street"), a.get("city")) if x), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        _font(pdf, "", 11)
        pdf.set_x(25)
        pdf.cell(0, 5.5, company, new_x="LMARGIN", new_y="NEXT")
        for line in str(company_address or "").split("\n"):
            if line.strip():
                pdf.set_x(25)
                pdf.cell(0, 5.5, line.strip(), new_x="LMARGIN", new_y="NEXT")
        # date right
        pdf.set_xy(25, 92)
        place = city or re.sub(r"^\d{5}\s*", "", a.get("city", "Stuttgart")).split("-")[0] or "Stuttgart"
        pdf.cell(0, 5.5, "%s, %s" % (place, datetime.date.today().strftime("%d.%m.%Y")), align="R", new_x="LMARGIN", new_y="NEXT")
        # subject
        pdf.set_xy(25, 104)
        _font(pdf, "B", 12)
        pdf.multi_cell(0, 6, "Bewerbung als %s" % job_title, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)
        _font(pdf, "", 11)
        pdf.multi_cell(0, 5.6, salutation, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
        for para in [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]:
            pdf.multi_cell(0, 5.6, re.sub(r"\s*\n\s*", " ", para), align="J", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)
        pdf.ln(2)
        pdf.multi_cell(0, 5.6, "Mit freundlichen Grüßen", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(12)
        pdf.multi_cell(0, 5.6, a.get("name", ""), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(8)
        _font(pdf, "", 9.5)
        pdf.multi_cell(0, 5, "Anlagen: Lebenslauf, Zeugnisse", new_x="LMARGIN", new_y="NEXT")
        path = _out("Anschreiben", company)
        pdf.output(path)
        missing = [k for k in ("street", "phone") if not a.get(k)]
        note = (" ⚠️ ناقص بـ applicant.json: %s" % ", ".join(missing)) if missing else ""
        return {"ok": True, "path": path, "pages": pdf.page_no(),
                "msg": "📄 Anschreiben جاهز: %s لـ %s.%s" % (job_title, company, note)}
    except Exception as e:
        return {"ok": False, "msg": "الطابعة الافتراضية علّقت 🖨️ ما قدرت اعمل الـ PDF.", "error": str(e)[:300]}


# ---------- Lebenslauf ----------

def _section(pdf, title):
    pdf.ln(4)
    _font(pdf, "B", 12.5)
    pdf.set_text_color(*ACCENT)
    pdf.cell(0, 7, title.upper(), new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*ACCENT)
    pdf.set_line_width(0.5)
    y = pdf.get_y()
    pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(2.5)


def _row(pdf, when, head, sub="", points=()):
    left = 38
    y0 = pdf.get_y()
    _font(pdf, "", 10)
    pdf.set_text_color(90, 90, 90)
    pdf.set_xy(pdf.l_margin, y0)
    pdf.multi_cell(left - 3, 5.2, when or "", new_x="RIGHT", new_y="TOP")
    pdf.set_text_color(0, 0, 0)
    x = pdf.l_margin + left
    pdf.set_xy(x, y0)
    _font(pdf, "B", 11)
    pdf.multi_cell(0, 5.4, head, new_x="LMARGIN", new_y="NEXT")
    if sub:
        pdf.set_x(x)
        _font(pdf, "I", 10)
        pdf.multi_cell(0, 5, sub, new_x="LMARGIN", new_y="NEXT")
    _font(pdf, "", 10)
    for p in points or ():
        pdf.set_x(x)
        pdf.multi_cell(0, 5, "• " + p, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)


def _span(e):
    f, t = e.get("from", ""), e.get("to", "")
    return "%s – %s" % (f, t) if f and t else (("bis " + t) if t else (("seit " + f) if f else ""))


def cv(data=None):
    try:
        a = data or applicant()
        pdf = _pdf()
        pdf.add_page()
        pdf.set_margins(20, 18, 20)
        photo = a.get("photo") or ""
        if photo and os.path.exists(photo):
            pdf.image(photo, x=pdf.w - 20 - 32, y=16, w=32)
        pdf.set_xy(20, 18)
        _font(pdf, "B", 22)
        pdf.set_text_color(*ACCENT)
        pdf.cell(0, 10, a.get("name", ""), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(60, 60, 60)
        _font(pdf, "", 12)
        if a.get("headline"):
            pdf.cell(0, 6.5, a["headline"], new_x="LMARGIN", new_y="NEXT")
        _font(pdf, "", 9.5)
        contact = " · ".join(x for x in (a.get("street"), a.get("city"), a.get("phone"), a.get("email")) if x)
        pdf.multi_cell(120 if photo else 0, 5, contact, new_x="LMARGIN", new_y="NEXT")
        if a.get("birth"):
            pdf.cell(0, 5, "Geboren: " + a["birth"], new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        if photo and os.path.exists(photo):
            pdf.set_y(max(pdf.get_y(), 58))
        if a.get("summary"):
            _section(pdf, "Profil")
            _font(pdf, "", 10.5)
            pdf.multi_cell(0, 5.4, a["summary"], new_x="LMARGIN", new_y="NEXT")
        if a.get("experience"):
            _section(pdf, "Berufserfahrung")
            for e in a["experience"]:
                _row(pdf, _span(e), e.get("role", ""), e.get("company", ""), e.get("points") or [])
        if a.get("education"):
            _section(pdf, "Ausbildung")
            for e in a["education"]:
                _row(pdf, _span(e), e.get("title", ""), e.get("place", ""))
        extras = [("Sprachen", ", ".join(a.get("languages") or [])), ("Kenntnisse", ", ".join(a.get("skills") or [])),
                  ("Führerschein", a.get("license", "")), ("Interessen", ", ".join(a.get("interests") or []))]
        extras = [x for x in extras if x[1]]
        if extras:
            _section(pdf, "Weitere Kenntnisse")
            for k, v in extras:
                _row(pdf, k, v)
        pdf.ln(6)
        _font(pdf, "", 10)
        place = re.sub(r"^\d{5}\s*", "", a.get("city", "Stuttgart")).split("-")[0] or "Stuttgart"
        pdf.cell(0, 5, "%s, %s" % (place, datetime.date.today().strftime("%d.%m.%Y")), new_x="LMARGIN", new_y="NEXT")
        path = _out("Lebenslauf")
        pdf.output(path)
        missing = [k for k in ("street", "phone", "birth") if not a.get(k)]
        note = (" ⚠️ ناقص بـ applicant.json: %s" % ", ".join(missing)) if missing else ""
        return {"ok": True, "path": path, "pages": pdf.page_no(), "msg": "📄 Lebenslauf جاهز.%s" % note}
    except Exception as e:
        return {"ok": False, "msg": "الـ Lebenslauf ما طلع، شكله خجول 😅", "error": str(e)[:300]}


# ---------- Pixel HQ telemetry (web_hq/) ----------
try:
    import hq_telemetry as _hq
    cover_letter = _hq.traced("docs", lambda *a, **k: "Writing Anschreiben...", done="Anschreiben ready",
                              artifact=lambda r: r.get("path"))(cover_letter)
    cv = _hq.traced("docs", "Writing Lebenslauf...", done="Lebenslauf ready", artifact=lambda r: r.get("path"))(cv)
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
        if a[1] == "cv":
            r = cv()
        else:
            r = cover_letter(args.get("job_title", ""), args.get("company", ""), args.get("recipient") or "Sehr geehrte Damen und Herren",
                             args.get("details", ""), args.get("body", ""), args.get("company_address", ""), args.get("job_number") or None)
        json.dump(r, open(a[3], "w", encoding="utf-8"), ensure_ascii=False)
        sys.exit(0)
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)

    def opt(k, d=""):
        return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    if a[0] == "lebenslauf":
        r = cv()
    else:
        body = open(opt("--body-file"), encoding="utf-8").read() if opt("--body-file") else ""
        r = cover_letter(opt("--title"), opt("--company"), opt("--recipient", "Sehr geehrte Damen und Herren"), opt("--details"),
                         body, opt("--address"), opt("--job") or None)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    sys.exit(0 if r.get("ok") else 1)
