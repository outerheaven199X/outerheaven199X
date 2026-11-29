"""Publish aggregate counts using the owner's existing local GitHub CLI login.

Only counts and a timestamp are sent to the profile workflow. Private repository
metadata is discarded by the CLI and is never written to the public profile.
"""

import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess

LOGIN = 'outerheaven199X'
REPOSITORY = LOGIN + '/' + LOGIN


def gh_json(arguments, payload=None):
    gh = shutil.which('gh')
    if gh is None and os.name == 'nt':
        candidate = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'GitHub CLI/gh.exe'
        if candidate.is_file():
            gh = str(candidate)
    if gh is None:
        raise RuntimeError('GitHub CLI was not found.')
    result = subprocess.run([gh, *arguments], input=json.dumps(payload) if payload is not None else None,
                            capture_output=True, text=True, encoding='utf-8', timeout=60,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode:
        raise RuntimeError('GitHub request failed; check the local GitHub CLI login and access. No update sent.')
    return json.loads(result.stdout) if result.stdout.strip() else None


def search_count(endpoint, query):
    # --jq discards the returned item before it reaches Python or local logs.
    result = gh_json(['api', '--method', 'GET', 'search/' + endpoint,
                      '-f', 'q=' + query, '-f', 'per_page=1', '--jq',
                      '{count: .total_count, incomplete: .incomplete_results}'])
    if result.get('incomplete') is not False or type(result.get('count')) is not int or result['count'] < 0:
        raise RuntimeError('Incomplete or invalid search count; no update sent.')
    return result['count']


def collect():
    identity = gh_json(['api', 'user', '--jq', '{login: .login}'])
    if identity['login'].lower() != LOGIN.lower():
        raise RuntimeError('The active GitHub login is not the profile owner; no update sent.')
    commits = search_count('commits', 'author:' + LOGIN)
    pull_requests = search_count('issues', 'is:pr author:' + LOGIN)
    private_commits = search_count('commits', 'author:' + LOGIN + ' is:private')
    private_prs = search_count('issues', 'is:pr author:' + LOGIN + ' is:private')
    if min(private_commits, private_prs) <= 0 or private_commits > commits or private_prs > pull_requests:
        raise RuntimeError('Private activity access is missing or inconsistent; no update sent.')
    return {'schema_version': 1, 'total_commits': commits, 'total_pull_requests': pull_requests,
            'includes_private_activity': True,
            'updated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'source': 'Authenticated GitHub Search API; owner-attributed activity across accessible repositories'}


def reject_regression(current, previous):
    for key in ('total_commits', 'total_pull_requests'):
        if current[key] < previous[key]:
            raise RuntimeError('An aggregate count decreased. Check access or history before replacing the published snapshot.')


def publish(data):
    previous_file = gh_json(['api', f'repos/{REPOSITORY}/contents/data/activity-totals.json'])
    previous = json.loads(base64.b64decode(previous_file['content']))
    reject_regression(data, previous)
    gh_json(['api', '--method', 'POST', f'repos/{REPOSITORY}/actions/workflows/telemetry.yml/dispatches', '--input', '-'],
            {'ref': 'main', 'inputs': {'total_commits': str(data['total_commits']),
             'total_pull_requests': str(data['total_pull_requests']), 'activity_updated_at': data['updated_at']}})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--collect-only', type=Path, help='Write an aggregate snapshot without dispatching a workflow')
    parser.add_argument('--log', type=Path, help='Local status log; never includes private repository details')
    args = parser.parse_args()
    try:
        data = collect()
        if args.collect_only:
            args.collect_only.parent.mkdir(parents=True, exist_ok=True)
            args.collect_only.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
        else:
            publish(data)
        message = json.dumps({'status': 'collected' if args.collect_only else 'dispatched', **data})
    except Exception as error:
        message = json.dumps({'status': 'failed', 'updated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                              'error': str(error)})
        if args.log:
            args.log.parent.mkdir(parents=True, exist_ok=True)
            args.log.write_text(message + '\n', encoding='utf-8')
        raise
    if args.log:
        args.log.parent.mkdir(parents=True, exist_ok=True)
        args.log.write_text(message + '\n', encoding='utf-8')
    if __import__('sys').stdout is not None:
        print(message)


if __name__ == '__main__':
    main()
