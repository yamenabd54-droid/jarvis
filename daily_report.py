#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
daily_report.py  -  Vega/Jarvis daily portfolio report to Telegram (READ ONLY).

Reads your Trading 212 account summary and open positions, formats a short
report, and sends it to your Telegram bot. It ONLY reads. It never places,
changes or cancels any trade.

Reuses:
  trading212_check.py  for credentials, host and the Basic-auth request
  gold_alert.py        for send_telegram (Telegram token/chat id)
Run: python C:\\Users\\yamen\\Jarvis\\daily_report.py
"""
import base64, datetime
import trading212_check as t212
import gold_alert as tg


def build_auth(env):
    k = env.get("TRADING212_KEY", "").strip()
    s = env.get("TRADING212_SECRET", "").strip()
    return "Basic " + base64.b64encode(("%s:%s" % (k, s)).encode("utf-8")).decode("ascii")


def fmt_money(x):
    try:
        return "%.2f" % float(x)
    except (TypeError, ValueError):
        return str(x)


def main():
    env = t212.read_env(t212.ENV_PATH)
    mode = env.get("TRADING212_MODE", "live").strip().lower()
    base = t212.HOSTS.get(mode, t212.HOSTS["live"])
    auth = build_auth(env)

    try:
        summary = t212.get(base, auth, "/api/v0/equity/account/summary")
    except Exception as e:
        tg.send_telegram("\u062a\u0642\u0631\u064a\u0631 \u0627\u0644\u0645\u062d\u0641\u0638\u0629: \u0641\u0634\u0644 \u0627\u0644\u0627\u062a\u0635\u0627\u0644 \u0628\u0640 Trading 212 (%s)" % e)
        print("summary failed:", e)
        return
    try:
        positions = t212.get(base, auth, "/api/v0/equity/portfolio")
    except Exception as e:
        positions = []
        print("portfolio failed (continuing):", e)

    cur = summary.get("currency", "")
    total = summary.get("totalValue")
    cash = summary.get("cash", {}) or {}
    inv = summary.get("investments", {}) or {}
    today = datetime.date.today().strftime("%Y-%m-%d")

    lines = []
    lines.append("\U0001F4CA \u062a\u0642\u0631\u064a\u0631 \u0627\u0644\u0645\u062d\u0641\u0638\u0629 \u0627\u0644\u064a\u0648\u0645\u064a - %s (%s)" % (today, mode))
    lines.append("\u0627\u0644\u0642\u064a\u0645\u0629 \u0627\u0644\u0643\u0644\u064a\u0629: %s %s" % (fmt_money(total), cur))
    lines.append("\u0643\u0627\u0634 \u0645\u062a\u0627\u062d: %s | \u0645\u062d\u062c\u0648\u0632: %s | \u0641\u064a Pies: %s"
                 % (fmt_money(cash.get("availableToTrade")), fmt_money(cash.get("reservedForOrders")), fmt_money(cash.get("inPies"))))
    lines.append("\u0627\u0644\u0627\u0633\u062a\u062b\u0645\u0627\u0631\u0627\u062a: \u0642\u064a\u0645\u0629 %s | \u0643\u0644\u0641\u0629 %s"
                 % (fmt_money(inv.get("currentValue")), fmt_money(inv.get("totalCost"))))
    lines.append("\u0631\u0628\u062d/\u062e\u0633\u0627\u0631\u0629: \u0645\u062d\u0642\u0642 %s | \u063a\u064a\u0631 \u0645\u062d\u0642\u0642 %s"
                 % (fmt_money(inv.get("realizedProfitLoss")), fmt_money(inv.get("unrealizedProfitLoss"))))

    if positions:
        lines.append("")
        lines.append("\u0627\u0644\u0645\u0631\u0627\u0643\u0632 (%d):" % len(positions))
        for p in positions:
            tk = p.get("ticker", "?")
            qty = p.get("quantity")
            avg = p.get("averagePrice")
            cprice = p.get("currentPrice")
            ppl = p.get("ppl")
            lines.append("- %s | \u0643\u0645\u064a\u0629 %s | \u062f\u062e\u0648\u0644 %s | \u062d\u0627\u0644\u064a %s | \u0631/\u062e %s"
                         % (tk, qty, fmt_money(avg), fmt_money(cprice), fmt_money(ppl)))
    else:
        lines.append("\u0644\u0627 \u062a\u0648\u062c\u062f \u0645\u0631\u0627\u0643\u0632 \u0645\u0641\u062a\u0648\u062d\u0629.")

    lines.append("")
    lines.append("\u0642\u0631\u0627\u0621\u0629 \u0641\u0642\u0637 - \u0627\u0644\u062a\u0646\u0641\u064a\u0630 \u0628\u064a\u062f\u0643 \u0639\u0644\u0649 \u0627\u0644\u0645\u0646\u0635\u0629.")

    msg = "\n".join(lines)
    ok = tg.send_telegram(msg)
    print("sent:" if ok else "NOT sent:", "report")


if __name__ == "__main__":
    main()
