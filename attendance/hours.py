"""Cumulative rehearsal and performance hours, from attendance cross-referenced with cached gigs."""
import datetime
from collections import Counter, defaultdict

from django.conf import settings

from blowcomotion.models import AttendanceRecord, CachedGig

TAGS = ("Rehearsal", "Performance")


def attendance_events(since=None):
    """Return ({rehearsal date: attendee count}, {performance date: [entries per attendee]}).

    Each attendance record is one person (member or guest) on one date. Notes hold
    ';'-joined entries such as 'Rehearsal', 'Performance: <gig title>' or
    'Guest - Rehearsal'. Any other segment is free text from a note that contained
    a semicolon. A record with no tagged entry counts as rehearsal, the default event type.
    """
    rehearsals, performances = Counter(), defaultdict(list)
    records = AttendanceRecord.objects.all()
    if since:
        records = records.filter(date__gte=since)
    for day, notes in records.values_list("date", "notes"):
        entries = [e.strip().removeprefix("Guest - ") for e in (notes or "").split(";")]
        tagged = [e for e in entries if e in TAGS or e.startswith(tuple(f"{t}: " for t in TAGS))]
        performed = [e for e in tagged if e.startswith("Performance")]
        if performed:
            performances[day].append(performed)
        if not tagged or len(performed) < len(tagged):
            rehearsals[day] += 1
    return rehearsals, performances


MAX_GIG_HOURS = 8


def gig_hours(gig):
    """Hours from the gig's set time to its end time, or None if either is missing
    or the span is implausible (end before set, read as a near-24-hour wrap)."""
    raw = gig.raw_data or {}
    try:
        start = datetime.datetime.strptime(raw.get("set_time") or "", "%H:%M")
        end = datetime.datetime.strptime(raw.get("end_time") or "", "%H:%M")
    except (TypeError, ValueError):
        return None
    # .seconds wraps a set that crosses midnight into the next day
    hours = (end - start).seconds / 3600
    return hours if 0 < hours <= MAX_GIG_HOURS else None


def hours_played(rehearsal_hours, default_performance_hours, days=None):
    """Cumulative person-hours: each rehearsal attendance counts rehearsal_hours; each
    performance attendance counts the set length of the confirmed cached gig it names;
    one naming no gig gets the gigs others named that day, or every confirmed gig
    that day when nobody named one (default_performance_hours
    for a gig without times, or for a day with no cached gig). days limits the count
    to the last N days; None counts all time."""
    since = datetime.date.today() - datetime.timedelta(days=days) if days else None
    rehearsals, performances = attendance_events(since)
    gigs_by_date = defaultdict(list)
    for gig in CachedGig.objects.filter(
        date__in=performances,
        gig_status__iexact="confirmed",
        band__iexact=getattr(settings, "GIGO_BAND_NAME", "Blowcomotion"),
    ):
        gigs_by_date[gig.date].append(gig)

    performance_total = 0
    for day, attendees in performances.items():
        gigs = gigs_by_date[day]
        named = [g for g in gigs if any(f"Performance: {g.title}" in entries for entries in attendees)]
        for entries in attendees:
            played = [g for g in gigs if f"Performance: {g.title}" in entries] or named or gigs
            performance_total += sum(gig_hours(g) or default_performance_hours for g in played) or default_performance_hours

    rehearsal_attendance = sum(rehearsals.values())
    performance_attendance = sum(len(a) for a in performances.values())
    rehearsal_total = rehearsal_attendance * rehearsal_hours
    return {
        "rehearsals": len(rehearsals),
        "performances": len(performances),
        "rehearsal_attendance": rehearsal_attendance,
        "performance_attendance": performance_attendance,
        "total_attendance": rehearsal_attendance + performance_attendance,
        "rehearsal_hours": rehearsal_total,
        "performance_hours": performance_total,
        "total_hours": rehearsal_total + performance_total,
    }
