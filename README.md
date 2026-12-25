# WhyChanged Scoop bucket

The official Scoop bucket for [WhyChanged](https://github.com/TigerWorksOSS/whychanged)
packages stable releases for Windows x64.

## Install

With [Scoop](https://scoop.sh/) and Git available in PowerShell, run:

```powershell
scoop bucket add tigerworksoss https://github.com/TigerWorksOSS/scoop-bucket
scoop install tigerworksoss/whychanged
whychanged --version
```

## Update

```powershell
scoop update
scoop update whychanged
whychanged --version
```

## Uninstall

```powershell
scoop uninstall whychanged
```

WhyChanged keeps its history in `%APPDATA%\WhyChanged` by default, or in the
location set by `WHICHANGED_DATA_DIR`. Scoop upgrades and uninstalls leave that
history in place. Run `scoop bucket rm tigerworksoss` to remove the bucket if
you no longer use it.

## Release maintenance

The [update workflow](.github/workflows/update.yml) checks GitHub's latest stable
release daily at 06:23 UTC and supports manual runs from the Actions tab.
It downloads the Windows x64 ZIP, verifies it against the published SHA-256,
checks the executable architecture, and opens a manifest update PR for review
when the release is newer. It uses the job's short-lived GitHub token.

GitHub requires **Allow GitHub Actions to create and approve pull requests**
at both the organization and repository levels for this token to open PRs.
A maintainer may also need to select **Approve workflows to run** on
automation-created PRs so that the required checks can start. Merge requires a
separate approving review and passing schema and Windows checks.
