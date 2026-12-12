#!/usr/bin/env python3
"""zombie-meetings: find the recurring meetings nobody remembers.

Parses a calendar export (.ics from Google Calendar, Outlook or
Apple Calendar), expands recurring series over the next 4 weeks,
and reports meeting hours, back-to-back chains, lunch blockers,
Friday-evening crimes, no-agenda rates, estimated cost, and a
kill list of zombie candidates with reasons.

100% local. No server, no account, no network code. Your calendar
is read into memory, counted, and forgotten. Nothing is uploaded
or stored anywhere. Zero dependencies.
"""
from __future__ import annotations

import argparse
import collections
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

__version__ = "0.1.0"
VAGUE = re.compile(r"\b(sync|check[- ]?in|catch[- ]?up|touch base|weekly|"
                   r"status|discussion|meeting|standup|stand-up|review|"
                   r"alignment|connect|huddle|forum)\b", re.I)


def _parse_dt(value: str):
    value = value.strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def parse_ics(text: str) -> list[dict]:
    # unfold continuation lines (RFC 5545: lines starting with space/tab)
    text = re.sub(r"\r?\n[ \t]", "", text)
    events, current = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if line == "BEGIN:VEVENT":
            current = {"attendees": 0, "description": "", "summary": "(untitled)",
                       "rrule": None, "created": None, "start": None, "end": None}
        elif line == "END:VEVENT" and current:
            if current["start"]:
                if not current["end"] or current["end"] <= current["start"]:
                    current["end"] = current["start"] + timedelta(hours=1)
                events.append(current)
            current = None
        elif current is not None and ":" in line:
            key, value = line.split(":", 1)
            key = key.split(";")[0].upper()
            value = value.replace("\\n", "\n").replace("\\,", ",").strip()
            if key == "SUMMARY":
                current["summary"] = value
            elif key == "DTSTART":
                current["start"] = _parse_dt(value)
            elif key == "DTEND":
                current["end"] = _parse_dt(value)
            elif key == "RRULE":
                current["rrule"] = value
            elif key == "DESCRIPTION":
                current["description"] = value
            elif key == "ATTENDEE":
                current["attendees"] += 1
            elif key == "CREATED":
                current["created"] = _parse_dt(value)
    return events


def expand(event: dict, window_start: datetime, window_end: datetime) -> list[dict]:
    """Occurrences of one event inside the window. Simple RRULE support:
    FREQ=DAILY/WEEKLY/MONTHLY, INTERVAL, COUNT, UNTIL."""
    duration = event["end"] - event["start"]
    starts = []
    if not event["rrule"]:
        starts = [event["start"]]
    else:
        rule = dict(part.split("=", 1) for part in event["rrule"].split(";")
                    if "=" in part)
        freq = rule.get("FREQ", "WEEKLY").upper()
        step = {"DAILY": timedelta(days=1), "WEEKLY": timedelta(weeks=1),
                "MONTHLY": timedelta(days=30)}.get(freq, timedelta(weeks=1))
        step *= int(rule.get("INTERVAL", 1) or 1)
        count = int(rule["COUNT"]) if rule.get("COUNT", "").isdigit() else None
        until = _parse_dt(rule["UNTIL"]) if rule.get("UNTIL") else None
        byday = [d for d in rule.get("BYDAY", "").split(",") if d]
        day_index = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4,
                     "SA": 5, "SU": 6}
        current, n = event["start"], 0
        while current <= window_end and n < 1000:
            if count is not None and n >= count:
                break
            if until and current > until:
                break
            if byday:
                week_start = current - timedelta(days=current.weekday())
                for d in byday:
                    occ = week_start + timedelta(days=day_index[d[-2:]])
                    if occ >= event["start"] and (not until or occ <= until):
                        starts.append(occ)
                        n += 1
            else:
                starts.append(current)
                n += 1
            current += step
    return [{**event, "start": s, "end": s + duration}
            for s in starts if window_start <= s <= window_end]


def zombie_score(event: dict, occurrences: int, today: date) -> tuple[int, list[str]]:
    score, reasons = 0, []
    age_days = (today - event["start"].date()).days
    if event["rrule"]:
        score += 25
        reasons.append("recurring")
        if age_days > 365:
            score += 25
            reasons.append(f"running for {age_days // 365}+ years")
        elif age_days > 180:
            score += 15
            reasons.append("running for 6+ months")
    if not event["description"].strip():
        score += 20
        reasons.append("no agenda or description")
    if VAGUE.search(event["summary"]):
        score += 15
        reasons.append("vague title")
    duration_h = (event["end"] - event["start"]).total_seconds() / 3600
    if duration_h >= 1:
        score += 10
        reasons.append(f"{duration_h:g}h long")
    if event["attendees"] >= 6:
        score += 10
        reasons.append(f"{event['attendees']} attendees")
    if occurrences >= 8:
        score += 10
        reasons.append(f"{occurrences} times in 4 weeks")
    return min(score, 100), reasons


def analyze(events: list[dict], today: date | None = None,
            hourly_rate: float = 50.0, weeks: int = 4) -> dict:
    today = today or date.today()
    start = datetime.combine(today, datetime.min.time())
    end = start + timedelta(weeks=weeks)
    occurrences = []
    series = []
    for event in events:
        occ = expand(event, start, end)
        if occ:
            occurrences += occ
            score, reasons = zombie_score(event, len(occ), today)
            hours = sum((o["end"] - o["start"]).total_seconds() / 3600
                        for o in occ)
            series.append({
                "summary": event["summary"], "score": score,
                "reasons": reasons, "occurrences": len(occ),
                "hours_in_window": round(hours, 1),
                "attendees": event["attendees"],
                "recurring": bool(event["rrule"]),
            })
    occurrences.sort(key=lambda o: o["start"])
    total_hours = sum((o["end"] - o["start"]).total_seconds() / 3600
                      for o in occurrences)
    person_hours = sum((o["end"] - o["start"]).total_seconds() / 3600
                       * max(o["attendees"], 1) for o in occurrences)
    back_to_back = sum(
        1 for a, b in zip(occurrences, occurrences[1:])
        if a["start"].date() == b["start"].date()
        and timedelta(0) <= b["start"] - a["end"] <= timedelta(minutes=5))
    lunch = sum(1 for o in occurrences
                if o["start"].hour < 14 and o["end"].hour >= 12
                and o["start"].weekday() < 5
                and not (o["end"].hour == 12 and o["end"].minute == 0))
    friday_crimes = sum(1 for o in occurrences
                        if o["start"].weekday() == 4 and o["start"].hour >= 16)
    after_hours = sum(1 for o in occurrences
                      if o["start"].hour < 9 or o["start"].hour >= 18
                      or o["start"].weekday() >= 5)
    no_agenda = sum(1 for o in occurrences if not o["description"].strip())
    kill_list = sorted([s for s in series if s["score"] >= 50],
                       key=lambda s: -s["score"])[:8]
    hours_per_week = round(total_hours / weeks, 1)
    if not occurrences:
        verdict = "No meetings in the next 4 weeks. Either free or unemployed."
    elif hours_per_week >= 20:
        verdict = "Your calendar is a full-time job about your job."
    elif hours_per_week >= 10:
        verdict = "Half your week is meetings. The other half is recovering."
    elif kill_list:
        verdict = "Manageable load, but zombies are feeding."
    else:
        verdict = "A calendar with a pulse. Guard it with your life."
    return {
        "window_weeks": weeks, "meetings": len(occurrences),
        "series": len(series), "verdict": verdict,
        "hours_per_week": hours_per_week,
        "total_hours": round(total_hours, 1),
        "person_hours": round(person_hours, 1),
        "estimated_cost": round(person_hours * hourly_rate),
        "hourly_rate": hourly_rate,
        "back_to_back": back_to_back, "lunch_blockers": lunch,
        "friday_evening": friday_crimes, "after_hours": after_hours,
        "no_agenda_pct": round(100 * no_agenda / len(occurrences))
        if occurrences else 0,
        "kill_list": kill_list,
        "kill_list_hours_saved": round(
            sum(s["hours_in_window"] for s in kill_list) / weeks, 1),
    }


def render_text(r: dict) -> str:
    lines = [f"\n  🧟 ZOMBIE-MEETINGS  -  next {r['window_weeks']} weeks, "
             f"{r['meetings']} meetings\n",
             f"  Verdict: {r['verdict']}",
             f"  Meeting load: {r['hours_per_week']} hrs/week "
             f"({r['total_hours']} hrs total, {r['person_hours']} person-hours)",
             f"  Estimated cost: ${r['estimated_cost']:,} "
             f"at ${r['hourly_rate']:g}/person-hour\n",
             f"  Back-to-back: {r['back_to_back']}   "
             f"Lunch blockers: {r['lunch_blockers']}   "
             f"Friday evening: {r['friday_evening']}   "
             f"After hours/weekend: {r['after_hours']}",
             f"  No agenda or description: {r['no_agenda_pct']}%\n"]
    if r["kill_list"]:
        lines.append("  Kill list (zombie candidates):")
        for s in r["kill_list"]:
            lines.append(f"    [{s['score']:>3}/100] {s['summary']} - "
                         f"{s['occurrences']}x, {s['hours_in_window']} hrs, "
                         f"{s['attendees']} people")
            lines.append(f"             {', '.join(s['reasons'])}")
        lines.append(f"\n  Killing the list saves about "
                     f"{r['kill_list_hours_saved']} hrs/week.")
    else:
        lines.append("  Kill list: empty. No zombies detected.")
    lines.append("\n  Nothing was uploaded or stored. "
                 "Cancelling is your superpower, use it kindly.\n")
    return "\n".join(lines)


def render_markdown(r: dict) -> str:
    out = [f"# 🧟 Zombie Meetings\n\n**{r['hours_per_week']} hrs/week** in "
           f"meetings over the next {r['window_weeks']} weeks. {r['verdict']}\n",
           f"Estimated cost **${r['estimated_cost']:,}**, back-to-back "
           f"**{r['back_to_back']}**, lunch blockers **{r['lunch_blockers']}**, "
           f"no agenda **{r['no_agenda_pct']}%**.\n", "## Kill list\n"]
    for s in r["kill_list"]:
        out.append(f"- **{s['summary']}** ({s['score']}/100): "
                   f"{', '.join(s['reasons'])}")
    out.append("\nGenerated locally by [zombie-meetings]"
               "(https://github.com/muditgauniyaal/zombie-meetings). "
               "Nothing uploaded or stored.")
    return "\n".join(out)


def render_card(r: dict) -> str:
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="330" viewBox="0 0 640 330">
<style>.title{{font:700 30px system-ui,sans-serif;fill:#fff}}
.label{{font:15px system-ui,sans-serif;fill:#aaa}}
.score{{font:700 64px system-ui,sans-serif;fill:#fff}}
.foot{{font:13px system-ui,sans-serif;fill:#888}}</style>
<rect width="640" height="330" rx="16" fill="#141414"/>
<text x="32" y="56" class="title">🧟 Zombie Meetings</text>
<text x="32" y="92" class="label">{r["meetings"]} meetings in {r["window_weeks"]} weeks · est. ${r["estimated_cost"]:,}</text>
<text x="32" y="196" class="score">{r["hours_per_week"]} hrs/wk</text>
<text x="32" y="232" class="label">in meetings · {len(r["kill_list"])} zombies on the kill list</text>
<text x="32" y="306" class="foot">{html.escape(r["verdict"])}</text>
</svg>
'''


def _demo(today: date) -> list[dict]:
    def ev(summary, start, hours=1, rrule=None, attendees=4, desc=""):
        return {"summary": summary, "start": start,
                "end": start + timedelta(hours=hours), "rrule": rrule,
                "attendees": attendees, "description": desc, "created": None}
    monday = datetime.combine(today - timedelta(days=today.weekday()),
                              datetime.min.time())
    return [
        ev("Weekly Sync", monday - timedelta(weeks=160) + timedelta(hours=10),
           1, "FREQ=WEEKLY", 9),
        ev("Team Check-in", monday - timedelta(weeks=80) + timedelta(days=2, hours=11),
           1, "FREQ=WEEKLY", 7),
        ev("Daily Standup", monday - timedelta(weeks=52) + timedelta(hours=9, minutes=30),
           0.5, "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", 6, "Yesterday, today, blockers."),
        ev("Lunch and Learn (mandatory)", monday + timedelta(days=3, hours=12, minutes=30),
           1, "FREQ=WEEKLY", 14),
        ev("Friday Status Review", monday - timedelta(weeks=30) + timedelta(days=4, hours=16, minutes=30),
           1.5, "FREQ=WEEKLY", 8),
        ev("Client call: launch plan", monday + timedelta(days=1, hours=15),
           1, None, 3, "Agenda: launch dates, owners, risks."),
        ev("Focus block", monday + timedelta(days=2, hours=14), 2, None, 1,
           "No meetings. Actual work."),
    ]


def main(argv=None) -> None:
    p = argparse.ArgumentParser(
        prog="zombie-meetings",
        description="Find the recurring meetings nobody remembers. 100% local.")
    p.add_argument("calendar", nargs="?", help="calendar export .ics file")
    p.add_argument("--demo", action="store_true", help="fictional demo calendar")
    p.add_argument("--hourly-rate", type=float, default=50.0,
                   help="cost per person-hour for the estimate (default 50)")
    p.add_argument("--weeks", type=int, default=4,
                   help="lookahead window in weeks (default 4)")
    p.add_argument("--markdown", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--card", metavar="PATH", help="write a shareable SVG card")
    p.add_argument("--version", action="version",
                   version=f"zombie-meetings {__version__}")
    a = p.parse_args(argv)
    if a.demo:
        events = _demo(date.today())
    elif a.calendar:
        events = parse_ics(Path(a.calendar).read_text(
            encoding="utf-8", errors="replace"))
    else:
        p.error("give me a calendar .ics export, or use --demo")
    result = analyze(events, hourly_rate=a.hourly_rate, weeks=a.weeks)
    if a.card:
        Path(a.card).write_text(render_card(result), encoding="utf-8")
        print(f"card written: {a.card}", file=sys.stderr)
    if a.json:
        print(json.dumps(result, indent=2, default=str))
    elif a.markdown:
        print(render_markdown(result))
    else:
        print(render_text(result))


if __name__ == "__main__":
    main()
