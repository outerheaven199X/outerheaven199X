# Telemetry

The profile panel uses GitHub's contribution calendar, including anonymized private contributions when the account's **Private contributions** setting is enabled. It does not need credentials for any private organization repository.

| METRIC | DEFINITION |
|:--|:--|
| Total contributions | Sum of the daily GitHub contribution counts from account creation through the current date. |
| This year | Sum of daily counts from January 1 through the current date. |
| Current streak | Consecutive days with at least one contribution. A zero-count current day does not break yesterday's streak until that day ends. |
| Longest streak | Longest consecutive run of days with contributions since account creation. |
| Calendar | Active days across the trailing 365 dates, ending on the current date. Blue means at least one contribution; the SVG cell title and source data preserve the exact count. |

The current date is calculated in `America/New_York`. Daily attribution comes directly from GitHub; this script does not reassign timestamps. The panel prints its update timestamp and coverage. All-time here means the period from this account's creation, not activity on earlier accounts.

The source is GitHub's GraphQL `User.contributionsCollection.contributionCalendar`. The generator requests each calendar year separately and deduplicates days by date, so the overlapping dates in calendar grid padding are not double-counted. It verifies that each year's daily sum matches GitHub's `totalContributions` before writing output. [Source data](../data/telemetry.json) contains dates and aggregate counts only, with no private repository names, titles, code, or links.

## What is counted

GitHub counts qualifying commits, pull requests, reviews, issues, and other supported contribution events. A contribution is not necessarily a commit. Commits must be attributed to an email associated with the account and reach the repository's default branch or qualifying `gh-pages` branch. Fork, branch, attribution, and GitHub visibility rules still apply. Activity that GitHub omits is also omitted here.

Turning on private contribution visibility exposes daily totals, not repository details. The panel therefore includes eligible private organization work without publishing organization names or a breakdown by private repository. The public API does not reliably expose a complete private commit/PR breakdown, so those would be misleading metrics to display.

References:

- [GitHub profile contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference)
- [Private contribution visibility](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/manage-visibility-settings-for-private-contributions-and-achievements)
- [GitHub GraphQL ContributionsCollection](https://docs.github.com/en/graphql/reference/objects#contributionscollection)

## Updating

The `Update profile telemetry` workflow runs daily and can be dispatched manually from Actions. It uses the profile repository's automatic `GITHUB_TOKEN` to query public profile aggregates and commit the resulting SVG and JSON. No personal access token or private-repository credential is stored here.

Failed requests, GraphQL errors, mismatched totals, and unexpectedly incomplete daily data stop the update. The last successful panel remains visible with its timestamp. GitHub can cache README images and delay scheduled Actions, so the panel is a daily snapshot rather than a live counter. GitHub may disable scheduled workflows after prolonged repository inactivity; a manual run or repository activity can restore them.

To reproduce locally with an authenticated GitHub CLI:

```sh
python scripts/update_telemetry.py
```

Or set `GH_TOKEN` in the environment. The generator never writes or prints credentials.
