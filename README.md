# Chelsea FC — auto-updating iCal feed

A subscribable `.ics` calendar of every Chelsea fixture across every
competition, with kickoff times, TV listings, and **scores that fill in
automatically after matches end**.

Data comes from ESPN's public API (no key required). A GitHub Actions cron
regenerates the feed every ~15 minutes and publishes it to GitHub Pages.

## How it works

```
chelsea.py  ──scan 10 competitions──►  chelsea.ics
     ▲                                      │
GitHub Actions cron (*/15)                  ▼
                                    GitHub Pages ──webcal://──► your calendar
```

Event titles carry the result at a glance, from Chelsea's perspective:

| | |
|---|---|
| 🔵 | `Chelsea v Brighton & Hove Albion · PL` |
| 🔴 | `Chelsea 1-0 Brighton · 62' · PL` |
| ✅ | `Chelsea 3-0 AC Milan · FT · Friendly` |
| ❌ | `Chelsea 0-1 Juventus · FT · Friendly` |
| 🤝 | `Johor Darul Ta'zim 3-3 Chelsea · FT · Friendly` |

Home team is listed first (football convention); the description says whether
Chelsea are home or away, plus venue and TV.

## Fixtures appear as draws happen

Every run re-scans **all ten competitions** — Premier League, FA Cup, EFL Cup,
Community Shield, Champions League, Europa, Conference, Super Cup, Club World
Cup, and friendlies. Competitions with no Chelsea fixtures yet simply return
nothing and cost one cheap request.

That matters: at the start of a season the Champions League league phase and the
FA Cup rounds **don't exist yet**. They show up in your calendar automatically
once the draws are made — no edits needed.

## TV listings

```
📺 US: USA Network / Universo    ← per-match, live from ESPN
📺 UK: Sky Sports / TNT Sports   ← per-competition config
📺 CA: Fubo Canada               ← per-competition config
```

Only the **US** line is per-match — ESPN's free feed carries US broadcasters
only. UK and Canada are per-competition rights holders set in the `UK_TV` and
`CA_TV` dicts in `chelsea.py`; edit them there if rights change. US shows `TBD`
until ESPN assigns a broadcaster, usually a few weeks out.

## One-time setup

1. Push this folder to a GitHub repo:
   ```bash
   git init -b main && git add . && git commit -m "Chelsea calendar"
   gh repo create chelsea-calendar --public --source=. --push
   ```
2. **Settings → Pages → Build and deployment → Source = GitHub Actions**.
3. **Actions** tab → run **Refresh Chelsea calendar** once (or wait for cron).
4. Feed: `https://<you>.github.io/chelsea-calendar/chelsea.ics`

## Subscribe

- **Apple/iPhone:** Calendar → File → New Calendar Subscription → paste the URL.
- **Google Calendar:** Other calendars → From URL → paste the URL.
- **Outlook:** Add calendar → Subscribe from web → paste the URL.

> The feed updates every 15 min, but *subscribed* calendars choose their own
> re-poll interval (Apple a few times/day, Google up to ~24h). That's a client
> limitation, not the feed.

## Run locally

```bash
python3 chelsea.py   # writes chelsea.ics — stdlib only, no dependencies
```

## Gotcha worth knowing

ESPN's API **rejects browser-like and custom `User-Agent` headers** with a 403
on these endpoints; urllib's default UA is accepted. `get()` deliberately sends
no `User-Agent` header — don't add one.

## Customize

- **Different club:** change `TEAM_ID` / `TEAM_NAME`. Find an id with:
  ```bash
  curl -s "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams" | grep -o '"id":"[0-9]*","uid[^}]*displayName":"[^"]*"'
  ```
- **Season window:** `SEASON_START` / `SEASON_END`.
- **Refresh cadence:** the cron in `.github/workflows/refresh.yml`.
