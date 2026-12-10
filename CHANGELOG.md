# Changelog

This changelog records notable changes to Surtr Alert. No release date is assigned during release preparation.

## 3.0.1

### Changed

- Standardized public author metadata as SrMetus.
- Added the public maintainer contact email.
- Updated copyright attribution while retaining the MIT license.

### Validation

- 350 automated tests passed locally.
- Official WeeChat script lint score: 100/100.
- No functional changes.

## 3.0.0

### Improvements

- IRC event parsing handles tagged messages, server context, channel mentions,
  private messages and notices through native WeeChat parsing and signal APIs.
- Notification delivery and audio use asynchronous WeeChat process hooks,
  bounded timeouts, literal arguments and controlled fallback handling.
- X11 focus detection suppresses alerts for the configured active window title;
  per-server, sender and event cooldowns limit repeated notifications.
- Friend presence is independent per server, with MONITOR support, ISON
  reconciliation/fallback, silent initial observations and duplicate suppression.
- Custom per-event sounds, persistent timed or indefinite DND, and message-body
  privacy apply across delivery methods.
- Configuration initialization preserves current settings, migrates the legacy
  private-message switch and removes only specific obsolete keyword options.
- English-only commands, grouped help, compact status/configuration views and
  friend presence indicators improve the WeeChat interface.
- Platform detection and `/alert doctor` distinguish available resources from
  missing, unsupported or unverified capabilities using asynchronous probes.
- Automated testing covers Python 3.9–3.14 with the same pytest version locally
  and in the GitHub Actions matrix.
- Installation, compatibility and troubleshooting guides document dependencies,
  platform evidence, diagnostics and manual integration checks.
- Script registration uses semantic version `3.0.0`; the header identifies the
  existing MIT license and copyright holder using SPDX identifiers.

### Breaking changes and migration

- **Friend command:** `/alert amigo` is removed. Use `/alert friend` with
  `add`, `del`, `list` or `status`, optionally followed by `-server <server>`.
- **Global friend lists:** `friends.list` remains stored but is inactive and
  never inherited. Startup warns when it is nonempty. Inspect the old value,
  then add each intended friend with `/alert friend add <nick> -server <server>`.
  Verify `/alert friend list -server <server>` for every intended server before
  optionally unsetting the old key. Existing `friends.list.<server>` values,
  including empty lists, are preserved. Direct `/set` replaces a server list,
  so include existing friends if using that method.
- **Presence semantics:** `notify.join` and `notify.quit` retain their values but
  control known offline/online transitions, not channel JOIN/PART activity.
  Initial observations after load, reconnect or a tracking reset are silent.
- **Private-message setting:** valid legacy `notify.private` values migrate to
  `notify.pv` only if the destination is absent. Existing destinations, even
  empty ones, are never overwritten. The valid obsolete key is then removed.
  Unrecognized legacy values remain for manual review; a missing destination
  receives its normal `on` default.
- **Obsolete keyword settings:** only `notify.keyword`, `keywords.list` and
  `sound.keyword` are removed. Keyword notifications are unsupported; other
  unknown keys remain untouched.
- **Custom sound commands:** `sound.cmd` accepts an executable and literal
  arguments. Shell substitutions, pipelines, redirections and environment
  assignments are no longer interpreted; direct shell invocations are rejected.
  Replace shell-based settings with a direct audio player invocation or
  `sound.file`. Custom paths still support `~` expansion.
- **Urgency and expiration:** private messages and mentions use normal urgency.
  `notification.timeout` defaults to 5000 milliseconds; the desktop service
  ultimately decides whether expiration is honored.

Other current settings are retained and missing defaults are added on load.
Normal WeeChat configuration saving applies. Replace the script and run
`/python reload surtr_alert`, followed by `/alert doctor`.

### Verification and limitations

The maintainer validated the final 3.0.0 release candidate locally: 350 tests
passed on each Python version from 3.9 through 3.14, totaling 2100 successful
test executions. Previous CI runs recorded another 2100 successful executions;
final release CI remains pending. See the [per-version results](docs/compatibility.md#verified-maintainer-results).

The maintainer also successfully loaded 3.0.0 in WeeChat 4.10.5 on CachyOS and
verified the startup banner and `/alert doctor`. Earlier integration checks
verified notifications, sound and X11 focus suppression on CachyOS, XFCE/X11,
Kitty, WeeChat 4.10.5 and Python 3.14.10.

Additional platform integration remains pending in
[issue #18](https://github.com/SrMetus/surtr-alert/issues/18). Native Wayland and
Windows Terminal focus suppression are unsupported. See
[compatibility](docs/compatibility.md) for evidence and remaining limitations.
