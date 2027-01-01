"""Attendance percentage, defaulter list and CSV export. Pure functions (no DB, no UI)."""
import csv
from datetime import datetime

HEADER = ["Student ID", "Name", "Class", "Roll", "Attended", "Held", "Percent", "Status"]


def _inside_intervals(events, day_end):
    """events: [(type, datetime)] for one student on one day -> [(entered, left)]."""
    spans, opened = [], None
    for kind, when in sorted(events, key=lambda e: e[1]):
        if kind in ("ENTRY", "RE-ENTRY"):
            opened = opened or when
        elif kind == "EXIT" and opened:
            spans.append((opened, when))
            opened = None
    if opened:  # no exit seen: assume inside until the last lecture ends
        spans.append((opened, day_end))
    return spans


def build_report(students, lectures, events, now, min_presence=0.5, required=75.0):
    """
    students: [(id, name, class, roll, enrolled_date)]
    lectures: [(class, date, start_time, end_time, status)]
    events:   [(student_id, type, datetime)]  (confirmed events only)

    A lecture counts as held once it has ended, was not cancelled, and at least one
    student of that class was seen (so a switched-off camera marks nobody absent).
    """
    tz = now.tzinfo
    by_day = {}
    for sid, kind, when in events:
        by_day.setdefault((sid, when.date()), []).append((kind, when))
    ends = {}
    for cls, day, _, end, _ in lectures:
        e = datetime.combine(day, end, tzinfo=tz)
        ends[(cls, day)] = max(e, ends.get((cls, day), e))

    totals = {s[0]: [0, 0] for s in students}
    for cls, day, start, end, status in lectures:
        begin = datetime.combine(day, start, tzinfo=tz)
        finish = datetime.combine(day, end, tzinfo=tz)
        if status == "CANCELLED" or finish > now or finish <= begin:
            continue
        seen = {}
        for sid, _, klass, _, _ in students:
            if klass != cls:
                continue
            spans = _inside_intervals(by_day.get((sid, day), []), ends[(cls, day)])
            secs = sum(max(0.0, (min(b, finish) - max(a, begin)).total_seconds()) for a, b in spans)
            seen[sid] = secs / (finish - begin).total_seconds()
        if not any(seen.values()):
            continue
        for sid, _, klass, _, enrolled in students:
            if klass == cls and (enrolled is None or enrolled <= day):
                totals[sid][1] += 1
                totals[sid][0] += seen[sid] >= min_presence

    rows = []
    for sid, name, cls, roll, _ in students:
        attended, held = totals[sid]
        pct = round(100.0 * attended / held, 1) if held else None
        status = "NO DATA" if pct is None else ("DEFAULTER" if pct < required else "OK")
        rows.append([sid, name, cls, roll or "", attended, held, "" if pct is None else pct, status])
    return sorted(rows, key=lambda r: (r[2], r[3], r[1]))


def build_subject_report(students, lectures, events, now, min_presence=0.5, required=75.0):
    """
    Like build_report, but one row per student per subject, with the subject as the last column.
    lectures: [(class, date, start_time, end_time, status, subject)]
    Subject names that differ only in capitals or spacing are treated as the same.
    """
    names, grouped = {}, {}
    for lec in lectures:
        label = " ".join(str(lec[5]).split())
        key = label.casefold()
        names.setdefault(key, label)
        grouped.setdefault(key, []).append(lec[:5])
    rows = []
    for key, group in grouped.items():
        classes = {lec[0] for lec in group}
        members = [s for s in students if s[2] in classes]
        rows += [r + [names[key]] for r in build_report(members, group, events, now, min_presence, required)]
    return sorted(rows, key=lambda r: (r[2], r[3], r[1], r[8].casefold()))


def _safe(value):
    """Stop spreadsheet programs from running typed text as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def export_csv(path, rows, header=HEADER):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows([[_safe(v) for v in r] for r in rows])
