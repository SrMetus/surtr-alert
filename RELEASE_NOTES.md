# Surtr Alert v3.0.0

Surtr Alert brings asynchronous IRC notifications and per-server friend
presence to WeeChat on Linux, in a single Python file.

## Highlights

- Improved IRC parsing for mentions, private messages and notices.
- Asynchronous delivery, custom event sounds, X11 focus suppression and anti-spam.
- Independent friend lists with MONITOR and ISON presence tracking.
- Timed DND, message privacy, consistent configuration and English commands.
- `/alert doctor`, platform guidance and automated Python 3.9–3.14 testing.

## Install or upgrade

Copy [surtr_alert.py](https://github.com/SrMetus/surtr-alert/blob/main/surtr_alert.py) from this repository into your WeeChat data directory's
`python/` folder, then run `/python load surtr_alert.py` and `/alert doctor`.
For an existing installation, replace the file and run
`/python reload surtr_alert`. See the [installation guide](https://github.com/SrMetus/surtr-alert/blob/main/docs/installation.md)
for dependencies, directory discovery and autoload.

Before upgrading from 2.1:

- Replace `/alert amigo` with `/alert friend`.
- Manually copy intended friends from inactive `friends.list` into each server
  using `/alert friend add <nick> -server <server>`. Existing server lists remain.
- Replace shell-based `sound.cmd` settings with direct player invocations.
- Review the [migration details](https://github.com/SrMetus/surtr-alert/blob/main/CHANGELOG.md#breaking-changes-and-migration),
  including `notify.private` migration, obsolete keyword removal and the
  presence/urgency changes. Current settings otherwise remain preserved.

## Verified final local results

The maintainer validated the final Surtr Alert 3.0.0 release candidate:

| Python | Result | Duration |
| --- | --- | --- |
| 3.9 | 350 passed | 1.19s |
| 3.10 | 350 passed | 1.31s |
| 3.11 | 350 passed | 1.12s |
| 3.12 | 350 passed | 0.93s |
| 3.13 | 350 passed | 0.91s |
| 3.14 | 350 passed | 0.96s |

**Total: 2100 successful local test executions.** Previous GitHub Actions runs
also recorded 2100 successful executions; **final release CI is still pending**.

The maintainer successfully loaded **Surtr Alert 3.0.0 in WeeChat 4.10.5 on
CachyOS** and verified the startup banner and `/alert doctor`. Earlier integration
checks verified notifications, sound and X11 focus suppression on **CachyOS,
XFCE/X11, Kitty, WeeChat 4.10.5 and Python 3.14.10**.

See the [local testing commands](https://github.com/SrMetus/surtr-alert/blob/main/README.md#local-testing) to reproduce the suite.
Mocked tests do not certify desktop, audio or live IRC integration.

## Known limitations

Additional platform integration remains pending in
[issue #18](https://github.com/SrMetus/surtr-alert/issues/18), including other
Linux environments, WSL/WSLg, Wayland and headless sessions. WeeChat 4.1.1 is a
targeted minimum, not a validated integration minimum. Native Wayland and Windows
Terminal focus suppression are unsupported; unknown focus permits notifications.
Desktop/audio behavior depends on the host services, and X11 title matching is
heuristic. See [compatibility](https://github.com/SrMetus/surtr-alert/blob/main/docs/compatibility.md) and
[troubleshooting](https://github.com/SrMetus/surtr-alert/blob/main/docs/troubleshooting.md).

## Upstream submission status

No acceptance into the official WeeChat script repository is claimed.
The existing MIT license is unchanged. The script header now uses the recorded
copyright holder and SPDX identifiers; an author email is still missing.
Before a future submission, the maintainer must supply that email, confirm name
uniqueness across languages and pending scripts, check for duplicate functionality,
and run the required upstream script linter with a 100/100 result. Submission
format and manual upstream review also remain pending. See the
[official contribution guidelines](https://github.com/weechat/scripts/blob/main/CONTRIBUTING.md).
