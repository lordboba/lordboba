#!/usr/bin/env python3
"""Picks the card that matches my recent GitHub activity. Standard library only.

    python3 boba/mood.py --user lordboba          # reads the contribution graph
    python3 boba/mood.py --mood thrilled          # or choose one

  napping      nothing for four days or more
  daydreaming  nothing for two or three days
  curious      a light day
  focused      a normal day, at least the median of the last year
  thrilled     a day in the top 10% of the last year

The moods and how they are read from the graph come from Mochi, https://github.com/sohamd22/mochi-github
(MIT, Copyright (c) 2026 Soham Daga; see MOCHI-LICENSE).
"""
import argparse, datetime as dt, json, os, re, shutil, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
MOODS = ("napping", "daydreaming", "curious", "focused", "thrilled")


def get(url, body=None, **headers):
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "lord-boba", **headers})
    return urllib.request.urlopen(req, timeout=30).read().decode()


def from_api(user, token):
    query = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar"
             "{weeks{contributionDays{date contributionCount}}}}}}")
    found = json.loads(get("https://api.github.com/graphql", json.dumps({"query": query, "variables": {"u": user}}).encode(),
                           Authorization="bearer " + token))
    weeks = found["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def from_page(user):
    page = get("https://github.com/users/%s/contributions" % user)
    dates = {i: d for d, i in re.findall(r'data-date="(\d{4}-\d\d-\d\d)" id="(contribution-day-component-[\d-]+)"', page)}
    days = {}
    for i, text in re.findall(r'<tool-tip[^>]*for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)</tool-tip>', page):
        if i in dates:
            m = re.match(r"\s*(\d[\d,]*)", text)
            days[dates[i]] = int(m.group(1).replace(",", "")) if m else 0
    return days


def load(user):
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        try:
            return from_api(user, token)
        except Exception as e:
            print("the API did not answer (%s); reading the profile page" % e, file=sys.stderr)
    return from_page(user)


def read(days):
    """The mood for a year of {"2026-12-19": 4, ...}."""
    counts = [days[d] for d in sorted(days)][::-1]                 # today first
    gap = next((i for i, c in enumerate(counts) if c), len(counts))
    if gap >= 4:
        return "napping"
    if gap >= 2:
        return "daydreaming"
    active = sorted(c for c in counts if c)
    share = lambda s: active[min(len(active) - 1, int(len(active) * s))]
    if counts[gap] >= max(share(0.9), 2):
        return "thrilled"
    return "focused" if counts[gap] >= share(0.5) else "curious"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--user", default=os.environ.get("GITHUB_REPOSITORY_OWNER"))
    p.add_argument("--mood", choices=MOODS)
    a = p.parse_args()
    if not (a.mood or a.user):
        p.error("say whose graph to read: --user you")
    mood = a.mood
    if not mood:
        days = load(a.user)
        if len(days) < 300:
            sys.exit("only %d days of contributions came back; leaving the card as it is" % len(days))
        mood = read(days)
    for theme in ("light", "dark"):
        shutil.copyfile(os.path.join(HERE, "cards", "%s-%s.svg" % (mood, theme)), os.path.join(HERE, "now-%s.svg" % theme))
    print("Lord Boba is", mood)


if __name__ == "__main__":
    main()
