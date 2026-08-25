#!/usr/bin/env python3
"""
Generate an auto-updating iCalendar (.ics) feed for Chelsea FC.

Covers every competition Chelsea appear in -- Premier League, FA Cup, EFL Cup,
Europe, Club World Cup, Community Shield, friendlies -- and re-polls all of
them on every run, so fixtures that don't exist yet (Champions League league
phase, FA Cup rounds) appear automatically once the draws are made.

Scores and match status come from ESPN's public API (no key required).
Run on a schedule; calendar clients re-poll the published URL.
"""

import datetime as dt
import json
import sys
import urllib.request

TEAM_ID = "363"          # Chelsea (ESPN global soccer team id)
TEAM_NAME = "Chelsea"

# Season window to scan (UTC). Covers preseason through the final.
SEASON_START = "20260701"
SEASON_END = "20270630"

OUT = "chelsea.ics"

SCOREBOARD = (
    "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}"
    "/scoreboard?dates={start}-{end}&limit=1000"
)

# Competitions to scan every run. Ones with no Chelsea fixtures yet simply
# return nothing and cost one cheap request.
COMPETITIONS = {
    "eng.1":           "PL",
    "eng.fa":          "FA Cup",
    "eng.league_cup":  "EFL Cup",
    "eng.charity":     "Community Shield",
    "uefa.champions":  "UCL",
    "uefa.europa":     "UEL",
    "uefa.europa.conf": "UECL",
    "uefa.super_cup":  "Super Cup",
    "fifa.cwc":        "Club World Cup",
    "club.friendly":   "Friendly",
}

# ESPN abbreviates some US network names.
NETWORK_NAMES = {
    "Tele": "Telemundo",
    "Uni": "Universo",
    "USA Net": "USA Network",
}

# ESPN's feed carries US broadcasters only. UK/Canada rights are per
# competition and stable across a season, so they're configured here.
# EDIT THESE if rights change -- they are not fetched from any API.
UK_TV = {
    "PL": "Sky Sports / TNT Sports",
    "FA Cup": "BBC / ITV",
    "EFL Cup": "Sky Sports",
    "Community Shield": "TNT Sports",
    "UCL": "TNT Sports",
    "UEL": "TNT Sports",
    "UECL": "TNT Sports",
    "Super Cup": "TNT Sports",
    "Club World Cup": "Channel 5 / DAZN",
}
CA_TV = {
    "PL": "Fubo Canada",
    "FA Cup": "Sportsnet / Fubo Canada",
    "EFL Cup": "Fubo Canada",
    "UCL": "DAZN Canada",
    "UEL": "DAZN Canada",
    "UECL": "DAZN Canada",
    "Club World Cup": "DAZN Canada",
}


def get(url):
    """ESPN 403s browser-like and custom User-Agents on these endpoints;
    urllib's default UA is accepted. Do not add a User-Agent header."""
    with urllib.request.urlopen(urllib.request.Request(url), timeout=30) as r:
        return json.load(r)


def networks(competition):
    """US TV + streaming networks for a match, in order, deduped."""
    seen, out = [], []
    for b in competition.get("geoBroadcasts", []):
        if b.get("region") != "us":
            continue
        name = (b.get("media") or {}).get("shortName")
        if not name:
            continue
        name = NETWORK_NAMES.get(name, name)
        if name not in seen:
            seen.append(name)
            out.append(name)
    return out


def parse_match(event, comp_label):
    comp = event["competitions"][0]
    status = comp["status"]["type"]
    state = status["state"]              # pre | in | post
    detail = status.get("shortDetail", "")

    home = away = None
    for c in comp["competitors"]:
        if c.get("homeAway") == "home":
            home = c
        else:
            away = c
    if home is None or away is None:
        away, home = comp["competitors"][0], comp["competitors"][1]

    def nm(c):
        return c["team"]["displayName"]

    def sc(c):
        s = c.get("score")
        return int(s) if str(s).isdigit() else 0

    is_home = home["team"]["id"] == TEAM_ID
    chelsea, opponent = (home, away) if is_home else (away, home)

    # Football convention: home team first.
    if state == "pre":
        summary = f"\U0001F535 {nm(home)} v {nm(away)} · {comp_label}"
    else:
        line = f"{nm(home)} {sc(home)}-{sc(away)} {nm(away)}"
        if state == "in":
            icon = "\U0001F534"
        else:
            ours, theirs = sc(chelsea), sc(opponent)
            icon = "✅" if ours > theirs else ("❌" if ours < theirs else "\U0001F91D")
        summary = f"{icon} {line} · {detail} · {comp_label}"

    venue = comp.get("venue", {})
    addr = venue.get("address", {})
    location = ", ".join(
        x for x in [venue.get("fullName"), addr.get("city"), addr.get("country")] if x
    )

    nets = networks(comp)
    lines = [
        f"{comp_label} · {'Home' if is_home else 'Away'} v {nm(opponent)}",
        "\U0001F4FA US: " + (" / ".join(nets) if nets else "TBD"),
    ]
    if comp_label in UK_TV:
        lines.append("\U0001F4FA UK: " + UK_TV[comp_label])
    if comp_label in CA_TV:
        lines.append("\U0001F4FA CA: " + CA_TV[comp_label])
    lines.append(f"Status: {detail or status.get('description', '')}")
    if state != "pre":
        lines.append(f"Score: {nm(home)} {sc(home)} - {sc(away)} {nm(away)}")
    lines.append("Auto-updated from ESPN. Last refresh: " + now_utc_str())

    return {
        "uid": f"chelsea-{event['id']}@espn",
        "start": event["date"],
        "summary": summary,
        "location": location,
        "description": "\n".join(lines),
    }


def now_utc_str():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_ics_dt(iso_z):
    d = dt.datetime.fromisoformat(iso_z.replace("Z", "+00:00"))
    return d.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def esc(text):
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def fold(line):
    """RFC 5545 folding at 75 octets, never splitting a UTF-8 character."""
    if len(line.encode("utf-8")) <= 75:
        return line
    out, cur, budget = [], "", 75
    for ch in line:
        if len(cur.encode("utf-8")) + len(ch.encode("utf-8")) > budget:
            out.append(cur)
            cur, budget = ch, 74   # continuation lines reserve 1 octet for the space
        else:
            cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def build(matches):
    stamp = now_utc_str().replace("-", "").replace(":", "")
    out = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//chelsea-calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{TEAM_NAME} FC",
        "X-WR-CALDESC:Fixtures\\, TV listings and live-updating scores",
        "REFRESH-INTERVAL;VALUE=DURATION:PT15M",
        "X-PUBLISHED-TTL:PT15M",
    ]
    for m in matches:
        start = to_ics_dt(m["start"])
        end = (dt.datetime.strptime(start, "%Y%m%dT%H%M%SZ")
               + dt.timedelta(hours=2)).strftime("%Y%m%dT%H%M%SZ")
        out += [
            "BEGIN:VEVENT",
            f"UID:{m['uid']}",
            f"DTSTAMP:{stamp}",
            f"LAST-MODIFIED:{stamp}",
            f"DTSTART:{start}",
            f"DTEND:{end}",
            fold(f"SUMMARY:{esc(m['summary'])}"),
            fold(f"LOCATION:{esc(m['location'])}"),
            fold(f"DESCRIPTION:{esc(m['description'])}"),
            "END:VEVENT",
        ]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def main():
    matches, seen = [], set()
    for league, label in COMPETITIONS.items():
        url = SCOREBOARD.format(league=league, start=SEASON_START, end=SEASON_END)
        try:
            data = get(url)
        except Exception as e:
            # A competition that 404s or hiccups shouldn't kill the whole run.
            print(f"warn: {league} fetch failed: {e}", file=sys.stderr)
            continue
        found = 0
        for event in data.get("events", []):
            # ESPN intermittently returns malformed events (missing
            # "competitions", "competitors" or "team"). One bad event must not
            # take down the whole run, so everything here is defensive.
            try:
                comps = event.get("competitions") or []
                if not comps:
                    continue
                competitors = comps[0].get("competitors") or []
                if not any(
                    (c.get("team") or {}).get("id") == TEAM_ID for c in competitors
                ):
                    continue
                if event.get("id") in seen:
                    continue
                seen.add(event["id"])
                matches.append(parse_match(event, label))
                found += 1
            except Exception as e:
                print(f"warn: event {event.get('id')} skipped: {e}", file=sys.stderr)
        print(f"{label:16s} {found:3d} fixtures")

    # Never publish an empty calendar: subscribers' clients would treat it as
    # "all fixtures deleted" and wipe the events from their calendar. If a bad
    # upstream response yields nothing, fail loudly and leave the last good
    # file in place.
    if not matches:
        sys.exit("error: no fixtures parsed - refusing to overwrite "
                 f"{OUT} with an empty calendar")

    matches.sort(key=lambda m: m["start"])
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(build(matches))
    print(f"\nwrote {OUT} with {len(matches)} fixtures")


if __name__ == "__main__":
    main()
