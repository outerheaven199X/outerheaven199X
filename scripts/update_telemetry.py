"""Render public GitHub aggregates, including opted-in private contribution counts."""

import argparse
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
import subprocess
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
LOGIN = 'outerheaven199X'
PALETTE = dict(ground='#0b0b0d', panel='#16161a', ink='#ffffff', dim='#9a9aa3',
               field='#faf905', structure='#6584f8', rule='#6a6a72')


def query_graphql(query):
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        request = urllib.request.Request(
            'https://api.github.com/graphql',
            data=json.dumps({'query': query}).encode(),
            headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                     'User-Agent': 'varien-profile-telemetry'})
        with urllib.request.urlopen(request, timeout=40) as response:
            payload = json.load(response)
    else:
        result = subprocess.run(['gh', 'api', 'graphql', '--input', '-'],
                                input=json.dumps({'query': query}), capture_output=True,
                                text=True, encoding='utf-8', check=True)
        payload = json.loads(result.stdout)
    if payload.get('errors') or not payload.get('data'):
        raise RuntimeError('GitHub returned an error or missing data; keeping the previous panel.')
    return payload['data']


def fetch_data(today):
    created = query_graphql('query { user(login: "' + LOGIN + '") { createdAt } }')['user']['createdAt']
    first = date.fromisoformat(created[:10])
    years, days = [], {}
    for year in range(first.year, today.year + 1):
        start = max(first, date(year, 1, 1))
        end = min(today, date(year, 12, 31))
        query = '''query { user(login: "%s") { contributionsCollection(
          from: "%sT00:00:00Z", to: "%sT23:59:59Z") {
          restrictedContributionsCount
          contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
        } } }''' % (LOGIN, start, end)
        collection = query_graphql(query)['user']['contributionsCollection']
        calendar = collection['contributionCalendar']
        current = {d['date']: d['contributionCount'] for w in calendar['weeks']
                   for d in w['contributionDays'] if start.isoformat() <= d['date'] <= end.isoformat()}
        if len(current) != (end - start).days + 1 or any(not isinstance(v, int) or v < 0 for v in current.values()):
            raise RuntimeError('Incomplete or invalid contribution calendar; keeping the previous panel.')
        total = sum(current.values())
        if total != calendar['totalContributions']:
            raise RuntimeError('Calendar total mismatch; keeping the previous panel.')
        years.append({'year': year, 'total_contributions': total,
                      'anonymized_private_contributions': collection['restrictedContributionsCount']})
        days.update(current)
    return {'username': LOGIN, 'source': 'GitHub GraphQL contributionCalendar',
            'updated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'date_timezone': 'America/New_York', 'coverage_start': first.isoformat(),
            'coverage_end': today.isoformat(), 'years': years,
            'days': [{'date': key, 'count': value} for key, value in sorted(days.items())]}


def metrics(data):
    days = {date.fromisoformat(d['date']): d['count'] for d in data['days']}
    today = date.fromisoformat(data['coverage_end'])
    longest = run = 0
    previous = None
    for day, count in sorted(days.items()):
        if count > 0:
            run = run + 1 if previous and day == previous + timedelta(days=1) else 1
            longest = max(longest, run)
        else:
            run = 0
        previous = day
    current = 0
    cursor = today if days.get(today, 0) > 0 else today - timedelta(days=1)
    while days.get(cursor, 0) > 0:
        current += 1
        cursor -= timedelta(days=1)
    return sum(days.values()), sum(v for d, v in days.items() if d.year == today.year), current, longest


def activity_totals():
    path = ROOT / 'data/activity-totals.json'
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    supplied = [os.environ.get(name, '') for name in
                ('ACTIVITY_TOTAL_COMMITS', 'ACTIVITY_TOTAL_PRS', 'ACTIVITY_UPDATED_AT')]
    if any(supplied):
        if not all(supplied) or any(not value.isdecimal() or len(value) > 12 for value in supplied[:2]):
            raise ValueError('All aggregate inputs must be provided; counts must be nonnegative integers.')
        data = {'schema_version': 1, 'total_commits': int(supplied[0]), 'total_pull_requests': int(supplied[1]),
                'includes_private_activity': True, 'updated_at': supplied[2],
                'source': 'Authenticated GitHub Search API; owner-attributed activity across accessible repositories'}
    else:
        data = previous
    if data is None:
        raise ValueError('No authenticated aggregate snapshot is available.')
    allowed = {'schema_version', 'total_commits', 'total_pull_requests', 'includes_private_activity', 'updated_at', 'source'}
    if set(data) != allowed or data['schema_version'] != 1 or data['includes_private_activity'] is not True:
        raise ValueError('Invalid aggregate snapshot schema.')
    for key in ('total_commits', 'total_pull_requests'):
        if type(data[key]) is not int or data[key] < 0:
            raise ValueError('Invalid aggregate count.')
        if previous and data[key] < previous[key]:
            raise ValueError('Aggregate count decreased; inspect access or history before replacing it.')
    updated = datetime.fromisoformat(data['updated_at'])
    if updated.utcoffset() is None or updated > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError('Invalid aggregate update timestamp.')
    if previous and updated < datetime.fromisoformat(previous['updated_at']):
        raise ValueError('An older aggregate snapshot cannot replace a newer one.')
    return data


def render(data, mobile=False):
    p = PALETTE
    width, height = (600, 860) if mobile else (1200, 682)
    activity = data['activity_totals']
    all_time, this_year, current, longest = metrics(data)
    values = (all_time, activity['total_commits'], activity['total_pull_requests'], this_year, current, longest)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
           '<title id="title">VARIEN // GitHub telemetry</title>',
           '<desc id="desc">Public and private work shown only as aggregate counts. ' + escape(str(dict(zip(['total_contributions', 'total_commits', 'pull_requests', 'this_year', 'current_streak', 'longest_streak'], values)))) + '</desc>',
           f'<rect width="{width}" height="{height}" fill="' + p['ground'] + '"/>']

    def rect(x, y, w, h, fill, stroke=None):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"' + (f' stroke="{stroke}"' if stroke else '') + '/>')

    def text(x, y, value, size=17, fill=None, weight=500, family="'JetBrains Mono','Courier New',monospace"):
        svg.append(f'<text x="{x}" y="{y}" fill="{fill or p["ink"]}" font-family="{family}" font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>')

    text(28, 39, 'CONTRIBUTION REGISTER', 18, p['field'], 700)
    text(28 if mobile else 805, 65 if mobile else 39, 'PUBLIC + ANONYMIZED PRIVATE', 16, p['dim'])
    labels = ['TOTAL CONTRIBUTIONS', 'TOTAL COMMITS', 'PULL REQUESTS',
              data['coverage_end'][:4] + ' CONTRIBUTIONS', 'CURRENT STREAK', 'LONGEST STREAK']
    notes = ['SINCE ' + data['coverage_start'], 'DEFAULT-BRANCH INDEX', 'OPEN + MERGED + CLOSED',
             'JAN 01 TO ' + data['coverage_end'][5:], 'CONSECUTIVE DAYS', 'CONSECUTIVE DAYS']
    for index, (label, value, note) in enumerate(zip(labels, values, notes)):
        x = 28 + (index % 2) * 280 if mobile else 28 + (index % 3) * 386
        y = 86 + (index // 2) * 158 if mobile else 66 + (index // 3) * 158
        fill = p['field'] if index == 0 else p['panel']
        ink = p['ground'] if index == 0 else p['ink']
        rect(x, y, 264 if mobile else 372, 142, fill, p['field'] if index == 0 else p['rule'])
        text(x + 18, y + 31, label, 16, ink, 700)
        text(x + 18, y + 90, f'{value:,}', 49, ink, 800, 'Arial,Helvetica,sans-serif')
        text(x + 18, y + 121, note, 14, ink if index == 0 else p['dim'])

    today = date.fromisoformat(data['coverage_end'])
    first = today - timedelta(days=364)
    calendar_start = first - timedelta(days=(first.weekday() + 1) % 7)
    days = {date.fromisoformat(d['date']): d['count'] for d in data['days']}
    for offset in range(365):
        day = first + timedelta(days=offset)
        count = days.get(day, 0)
        col, row = divmod((day - calendar_start).days, 7)
        x, y = (28 + col * 10.2, 598 + row * 17) if mobile else (46 + col * 21, 420 + row * 17)
        color = p['structure'] if count > 0 else p['panel']
        svg.append(f'<rect x="{x}" y="{y}" width="{7 if mobile else 16}" height="13" fill="{color}"><title>{day}: {count} contributions</title></rect>')
        if day.day == 1:
            text(x, 583 if mobile else 405, day.strftime('%b').upper(), 11 if mobile else 13, p['dim'])
    text(28, 746 if mobile else 568, 'BLUE = ACTIVE DAY // TRAILING 365 DAYS', 15, p['dim'])
    rect(28, 764 if mobile else 586, width - 56, 1, p['rule'])
    text(28, 791 if mobile else 613, 'CALENDAR: ' + data['updated_at'][:16].replace('T', ' ') + ' UTC', 14, p['dim'])
    text(28, 815 if mobile else 637, 'COMMITS + PRS: ' + activity['updated_at'][:16].replace('T', ' ') + ' UTC', 14, p['dim'])
    text(28 if mobile else 768, 843 if mobile else 665, 'AM-GH-2026 // TELEMETRY', 16, p['structure'])
    svg.append('</svg>')
    return '\n'.join(svg) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--date', type=date.fromisoformat, help='Fixed coverage date for reproducible checks')
    args = parser.parse_args()
    today = args.date or datetime.now(ZoneInfo('America/New_York')).date()
    activity = activity_totals()
    data = fetch_data(today)
    data['activity_totals'] = activity
    svg = render(data)
    for relative, content in [('assets/telemetry.svg', svg), ('assets/telemetry-mobile.svg', render(data, mobile=True)),
                              ('data/telemetry.json', json.dumps(data, indent=2) + '\n'),
                              ('data/activity-totals.json', json.dumps(activity, indent=2) + '\n')]:
        path = ROOT / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    print(json.dumps({'coverage_end': data['coverage_end'], 'metrics': metrics(data), 'activity_totals': activity}))


if __name__ == '__main__':
    main()
