# Telemetry

The panel combines GitHub's public contribution calendar with authenticated commit and pull-request counts. Public and private work are combined; no private organization names, repository names, commit messages, PR titles, identifiers, or links are published.

| METRIC | DEFINITION |
|:--|:--|
| Total contributions | Sum of daily GitHub contribution counts from account creation through the current date. Includes anonymized private contributions when the account's **Private contributions** setting is enabled. |
| Total commits | GitHub Search API `total_count` for `author:outerheaven199X`, using the owner's authenticated account. Covers indexed commits on the default branches of accessible public and private repositories. Includes merge commits. |
| Pull requests | GitHub Search API `total_count` for `is:pr author:outerheaven199X`, using the owner's authenticated account. Includes open, merged, and closed PRs across accessible public and private repositories. |
| This year | Sum of daily contribution counts from January 1 through the current date. |
| Current streak | Consecutive days with at least one contribution. A zero-count current day does not break yesterday's streak until that day ends. |
| Longest streak | Longest consecutive run of days with contributions since account creation. |
| Calendar | Active days across the trailing 365 dates. Blue means at least one contribution; the SVG cell title and source data preserve the count. |

The current date uses `America/New_York`. Daily attribution comes from GitHub. The script queries each calendar year separately, removes grid-padding dates, and checks each year's sum against GitHub's reported total.

Commit and PR counts are search-result totals, not a traversal of every Git branch or an independent SHA deduplication audit. Deleted, inaccessible, and unindexed activity is outside their coverage. Search indexing may lag. The contribution calendar uses different eligibility rules, so these metrics should not be added together or expected to reconcile exactly.

## Sources and privacy

- [Contribution calendar data](../data/telemetry.json): daily totals, yearly totals, and the aggregate activity snapshot.
- [Commit and PR snapshot](../data/activity-totals.json): two combined counts, collection timestamp, source label, and confirmation that private activity was included. No breakdown by private repository.
- [GitHub's contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference)
- [GitHub commit search rules](https://docs.github.com/en/search-github/searching-on-github/searching-commits)
- [GitHub Search API limits and incomplete results](https://docs.github.com/en/rest/search/search)
- [Private contribution visibility](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/manage-visibility-settings-for-private-contributions-and-achievements)

The account's **Private contributions** setting exposes daily aggregate counts, not private repository details. Detailed private commit and PR counts require authenticated access. Those are collected by [the local publisher](../scripts/publish_activity_totals.py), using the owner's existing GitHub CLI login. The publisher checks the account identity, verifies that private activity is accessible, rejects incomplete search results, and refuses an unexpected decrease in either total. Private query counts are used only for validation and are not published.

Only the two combined counts and timestamp are sent to the profile workflow. The local credential is never copied into GitHub Actions or a third-party service. The public workflow's automatic `GITHUB_TOKEN` remains limited to this profile repository.

## Refresh behavior

The `Update profile telemetry` workflow runs daily and on manual dispatch. It refreshes the calendar and streaks with the automatic repository token. It retains the last authenticated commit/PR snapshot unless the local publisher supplies a newer one. It never substitutes public-only counts for the authenticated totals.

The local publisher runs on the owner's Windows PC at **05:15 America/New_York** and at sign-in. If the PC is unavailable, the commit/PR totals keep their previous values and timestamp. The public calendar workflow can continue independently. The panel prints separate timestamps for these two sources.

Failed requests, incomplete search results, invalid inputs, regressing counters, and calendar-total mismatches stop the affected update. The previous successful panel remains visible. A real history rewrite or deletion can reduce counts; that needs inspection and a deliberate snapshot correction. GitHub may cache images or delay scheduled workflows. Scheduled Actions can also be disabled after prolonged repository inactivity.

## Reproduce

Collect a fresh aggregate snapshot locally, using the owner's authenticated GitHub CLI:

```sh
python scripts/publish_activity_totals.py --collect-only data/activity-totals.json
python scripts/update_telemetry.py
```

Collect and send a refresh request to the profile workflow:

```sh
python scripts/publish_activity_totals.py
```

The Windows installation is a standalone copy of the publisher; it does not depend on a development checkout. Updates to that script must also be installed locally. The scheduled task is named `ANTIMEME-GitHub-Profile-Telemetry` and can be disabled or removed in Windows Task Scheduler.
