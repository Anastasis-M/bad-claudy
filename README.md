# bad-claudy

> I read somewhere that an unnamed tool tends to do naughty things without telling you.  
> So I tried to make a walled playground for this bad boy. You can configure it as you like.  
> Yes, maybe switch to Linux too.  
> If it doesn't work, not my fault.

AppArmor 4.0 confinement and desktop alert helper for Claude Code CLI and Claude Desktop on Linux.  
Generates profiles from `~/.config/bad-claudy/config.jsonc` and streams kernel denial alerts to desktop notifications. Zero third-party dependencies (Python 3.9+ stdlib).

## Requirements

- Linux with AppArmor 4.x (`apparmor_parser`)
- Python 3.9+
- `sudo` for loading/unloading profiles in `/etc/apparmor.d/`
- `systemd-journal` (or `adm`) group membership for non-root logs and notifications

## Install

```bash
git clone https://github.com/Anastasis-M/bad-claudy.git bad-claudy
cd bad-claudy
./install.sh
```

`install.sh` installs `~/.local/bin/bad-claudy` and creates `~/.config/bad-claudy/config.jsonc` in `complain` mode. Nothing is loaded into AppArmor until you run `apply`.

## Quickstart

```bash
bad-claudy doctor       # check AppArmor, journalctl, and notifications
bad-claudy preview      # inspect generated AppArmor profile(s)
bad-claudy notify on    # enable desktop alerts
bad-claudy apply        # load in complain mode (logs only, blocks nothing)
```

After checking `bad-claudy logs` during normal use:

```bash
bad-claudy enforce      # start blocking
bad-claudy pause 30m    # temporarily switch live sessions to complain with auto-resume
bad-claudy resume       # re-enforce immediately
```

## Commands

| Command | Description |
| :--- | :--- |
| `init [--force]` | Create `~/.config/bad-claudy/config.jsonc` |
| `doctor` | Check AppArmor, journal access, notifications, and profile syntax |
| `explain` | Summarize active targets, policies, and deny groups |
| `preview [cli\|desktop]` | Print generated AppArmor profile(s) without applying |
| `apply [cli\|desktop]` | Validate and load profile(s) into AppArmor (`sudo`) |
| `complain [cli\|desktop]` | Set `mode: "complain"` in config and apply |
| `enforce [cli\|desktop]` | Set `mode: "enforce"` in config and apply |
| `pause [30m\|--until-resume]` | Switch live sessions to `complain` with optional auto-resume timer |
| `resume` | Cancel pause timer and re-enforce live sessions |
| `off` | Unload profiles from AppArmor |
| `status` | Show kernel modes, pause timer, notifier state, and recent events |
| `logs [--follow]` | Show AppArmor events for `bad-claudy` profiles |
| `allow <path> [--apply]` | Add path to `allowPaths` (preserves comments) |
| `deny <path> [--apply]` | Add path to `extraDenyPaths` (preserves comments) |
| `edit` | Open `config.jsonc` in `$EDITOR` |
| `notify on\|off\|status\|test` | Control desktop notifications |
| `uninstall` | Unload profiles, restore diversions, and stop notifier |

## How It Works

All paths in `~/.config/bad-claudy/config.jsonc` are validated against unsafe AppArmor syntax and checked with `apparmor_parser --preprocess` before loading.

1. **System runtime paths** (`/usr/**`, `/lib/**`, `/etc/**`, `/sys/**`, `/tmp/**`, `/run/user/[0-9]*/**`) are allowed for standard system libraries and tools.
2. **Home directory (`homePolicy`):**
   - `"allow"` *(default)*: Allows `~/**` so workspaces, dotfiles, and dev tools work out of the box, while enabled `denyGroups` and `extraDenyPaths` override it.
   - `"allowlist"`: Allows only `allowPaths` and `devToolCaches` (plus `~/.config/Claude/**` for Desktop) inside `~`; everything else under `~` is denied.
3. **`audit deny` overrides:** Enabled `denyGroups` and `extraDenyPaths` emit `audit deny` rules, which override allow rules and log every attempt to the kernel journal.

### Modes & Pausing

AppArmor reloads apply in place to already-running sessions without restarting them.

- `complain` — logs hits as `ALLOWED` without blocking.
- `enforce` — blocks unauthorized access and logs `DENIED`.
- `pause [duration]` — loads `complain` mode without editing `config.jsonc` and schedules a transient `systemd` timer (`bad-claudy-resume.timer`) to re-enforce automatically. Pass `--until-resume` to omit the timer.
- `off` — unloads profiles with `apparmor_parser -R` (processes started while unloaded run unconfined until restarted).

### Child Process Policy (`childPolicy`)

- `inherit` (`ix`, *default*) — spawned commands (`bash`, `git`, `node`, `pnpm`, `python3`, etc.) inherit the same AppArmor profile.
- `unconfined` (`PUx`) — only the Claude binary itself is confined; spawned commands run unconfined.

## Deny Groups

All preset groups live in `config.jsonc` under `denyGroups` with `"enabled": false` by default (nothing is denied or explicitly allowlisted out of the box). Flip any group to `"enabled": true` or edit its `paths`:

- **`hardwareFingerprinting`** (`/etc/machine-id`, `/var/lib/dbus/machine-id`, `/sys/devices/virtual/dmi/**`, `/sys/class/dmi/**`, `/sys/firmware/**`): OS, BIOS, and motherboard IDs.
- **`processSnooping`** (`mode: "proc_self_only"`): Allows `owner @{PROC}/@{pid}/**` (self-inspection) while denying reads of other processes' `/proc/[0-9]*/` (`cmdline`, `environ`, `maps`, `fd`, `status`).
- **`networkSocketEnumeration`** (`/proc/net/tcp*`, `/proc/net/udp*`, `/proc/net/unix`, `/proc/net/arp`): Host socket tables and ARP cache (keeps routing info).
- **`ssh`** (`~/.ssh/**`): SSH keys, `known_hosts`, and config.
- **`credentialsAndKeyrings`** (`~/.gnupg/**`, `~/.aws/**`, `~/.kube/**`, `~/.netrc`, `~/.docker/config.json`, keyrings, `kwalletd`, `1Password`, `Bitwarden`): Local credentials and secret stores.
- **`browsers`** (`BraveSoftware`, `google-chrome`, `chromium`, `mozilla`, `vivaldi`, `microsoft-edge`): Browser profiles, cookies, and sessions.
- **`messagingApps`** (`Signal`, `TelegramDesktop`, `discord`, `Element`): Local chat databases and tokens.
- **`personalFolders`** (`~/Documents/**`, `~/Downloads/**`, `~/Desktop/**`, `~/Pictures/**`): Personal folders outside coding workspaces.

## Claude Desktop APT Protection

The `claude-desktop` `.deb` package ships `/etc/apparmor.d/claude-desktop` with `flags=(unconfined)`. When `targets.desktop.enabled` and `protectAgainstAptReset` are `true`, `bad-claudy apply` diverts it via `dpkg-divert` to `/etc/apparmor.d/disable/claude-desktop.vendor-unconfined` so `apt upgrade` cannot reset confinement. `bad-claudy uninstall` restores it.

## Notifications & Logs

`bad-claudy notify on` runs a user systemd service (`~/.config/systemd/user/bad-claudy-notify.service`) that watches `journalctl -k -f` for `bad-claudy-*` events, deduplicates bursts (`notifications.dedupeWindowSeconds`), skips paths listed in `notifications.mutePaths` (still blocked and logged), and sends desktop notifications via `gdbus` (or `notify-send` fallback).

If `journalctl -k` returns permission denied, add your user to `systemd-journal` and re-login:

```bash
sudo usermod -aG systemd-journal "$USER"
```

## Files & Uninstall

- Config: `~/.config/bad-claudy/config.jsonc`
- Profiles: `/etc/apparmor.d/bad-claudy-cli`, `/etc/apparmor.d/bad-claudy-desktop`
- Notifier: `~/.config/systemd/user/bad-claudy-notify.service`

```bash
./uninstall.sh
```

Unloads profiles, removes `/etc/apparmor.d/bad-claudy-*`, restores any `dpkg-divert`, stops the pause timer and notifier service, and removes `~/.local/bin/bad-claudy`. `~/.config/bad-claudy/` is kept unless deleted manually.

## License

[MIT](LICENSE)
