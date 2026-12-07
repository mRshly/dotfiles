# Dotfiles

## How to manage my dotfiles

Managed by chezmoi, Nix flakes, nix-darwin, Home Manager, and Homebrew.

## First step

Clone this repository and run the initial script once. It sets up the
repository-local settings that a clone does not carry, such as the commit
hooks. It is safe to run again.

```bash
./scripts/init.sh
```

Then follow the [Nix workflow](#nix-workflow) below to install packages via nix-darwin/Home Manager.

## Supported Platforms

- [x] MacOS
- [ ] Linux
- [ ] Windows

## Apply config

```bash
chezmoi apply
```

## RunCat Neo: Codex usage

Apply the Codex hook and converter with `chezmoi apply`. Restart Codex, open
`/hooks`, and trust the new user-level `Stop` hook when prompted.

After the first completed Codex turn creates `~/.codex/runcat-usage.json`, open
RunCat Neo settings and add that file as a Custom Metrics source named `Codex`.
This file-selection step grants RunCat Neo the required macOS sandbox access.

## herdr: Claude Code and Codex

[herdr](https://herdr.dev) is installed from nixpkgs (`nix/home/packages.nix`).
Its Claude Code and Codex integrations are checked in here instead of being
written by `herdr integration install`:

- `dot_claude/hooks/executable_herdr-agent-state.sh` and the `SessionStart`
  hook in `dot_claude/private_settings.json.tmpl`
- `private_dot_codex/executable_herdr-agent-state.sh` and the `SessionStart`
  hook in `private_dot_codex/hooks.json`

The herdr skill comes from upstream (`herdrdev/herdr/skills/herdr` in
`apm/apm.yml`, pinned to a commit) and is deployed by [apm](#agent-skills-apm).

Do not run `herdr integration install` on the target: it does not recognise
the `$HOME` form of the hook command and adds a second entry, which the next
`chezmoi apply` then reverts. After upgrading herdr, regenerate the hook
scripts in a scratch directory and copy them in, then move the skill's pin in
`apm/apm.yml` to the commit of the new release:

```bash
d=$(mktemp -d); mkdir "$d/claude" "$d/codex"
CLAUDE_CONFIG_DIR="$d/claude" herdr integration install claude
CODEX_HOME="$d/codex" herdr integration install codex
cp "$d/claude/hooks/herdr-agent-state.sh" dot_claude/hooks/executable_herdr-agent-state.sh
cp "$d/codex/herdr-agent-state.sh" private_dot_codex/executable_herdr-agent-state.sh
```

Restart Codex, open `/hooks`, and trust the new `SessionStart` hook.

Claude Code's `worktree.baseRef` is `head`: a worktree made with
`EnterWorktree` starts from the local HEAD instead of `origin/<default>`.
With the default (`fresh`), unpushed local commits are missing from the
worktree, and a session can start from the wrong base without noticing.

## Agent skills: apm

Skills for Claude Code and Codex are managed by
[apm](https://github.com/microsoft/apm) (`apm-cli` from nixpkgs) at user scope.

- `apm/apm.yml` is the manifest. `~/.apm/apm.yml` is a chezmoi symlink to it,
  so `apm install -g <pkg>` edits the file in this repository.
- `apm/skills/<name>/` is where skills written in this repository go (there
  are none at the moment). The `apm/` directory is in `.chezmoiignore`; apm
  copies each skill to `~/.claude/skills/<name>` (Claude Code) and
  `~/.agents/skills/<name>` (Codex).
- `run_onchange_after_apm-install.sh.tmpl` runs `apm install -g` on
  `chezmoi apply` whenever the manifest or a skill changes. A skill removed
  from the manifest is removed from both targets.

`~/.apm/apm.lock.yaml` is not tracked: apm replaces it with a regular file
(atomic rename), which would break a symlink. Third-party packages are pinned
in the manifest to a commit SHA (`owner/repo/path#<sha>`) so both hosts resolve
the same content.

The private `mRshly/skills` bundle tracks `main` over SSH and installs only
the skills named in its `skills:` list; a skill added to the bundle is not
deployed until it is added there. To fetch new skills or changes from that repository on
an existing machine, run `apm update -g mRshly/skills`. APM records the
resolved commit in the local lockfile.

To add a third-party skill, install it at user scope from `~`, then pin it:

```bash
cd ~ && apm install -g owner/repo/path
# Take resolved_commit for the package from ~/.apm/apm.lock.yaml, append it
# to the new line in apm/apm.yml as `#<sha>`, then:
chezmoi apply
```

Always pass `-g`. Without it, apm treats the current directory as a project:
inside this repository it writes `apm.yml`, `apm.lock.yaml`, `.claude/skills/`
and a `.gitignore` entry here, and it probes the remote owner's
`.github-private` / `.github` repositories for an org policy (the
`Policy repo ... not found` warning).

Do not put skills directly in `~/.claude/skills` or `~/.agents/skills` with the
same name as an apm skill: apm refuses to overwrite unmanaged files.

## Codex config.toml

Codex writes runtime state (project trust, `hooks.state` hashes, marketplace
revisions, desktop appearance) back into `~/.codex/config.toml`, so the file is
not managed as a whole. `private_dot_codex/modify_private_config.toml` is a
chezmoi modify template that only ensures the keys it lists and returns the
live file byte-for-byte when they are already set. When any of them differs,
it rewrites the whole file with `toToml`: keys it does not manage keep their
values, but their order and indentation change. Add shared settings to that
template; never `chezmoi re-add ~/.codex/config.toml`.

The default permission profile, `workspace-herdr`, is the workspace sandbox
plus access to the herdr socket. The template removes the old `herdr-worker`
profile from the Herdr chief-worker setup.

Tests run with a Python that has `tomllib` (the system `python3` is 3.9):

```bash
uv run --no-project python -m unittest tests/test_codex_config_modify.py tests/test_codex_rules.py
```

When the Claude Code deny/ask lists change, update
`private_dot_codex/rules/claude-parity.rules` and
`tests/test_codex_rules.py` too. Codex's own "always allow" choices keep going
to the unmanaged `~/.codex/rules/default.rules`.

## Nix workflow

Two Apple Silicon hosts share the packages and Home Manager modules under `nix/darwin` and `nix/home`. Machine-specific settings stay under `nix/hosts`.

- `ShadowComet`: M1 MacBook Air (`shadowcomet`)
- `ShadowMercury`: M4 Mac mini (`shadowmercury`)

First-time nix-darwin install on ShadowMercury:

```bash
nix flake check
nix build .#darwinConfigurations.ShadowMercury.system
# Run the nix-darwin revision pinned in flake.lock, not the latest master,
# because this runs as root.
sudo nix run "github:nix-darwin/nix-darwin/$(jq -r '.nodes["nix-darwin"].locked.rev' flake.lock)#darwin-rebuild" -- switch --flake .#ShadowMercury
```

Daily build without activating:

```bash
nix flake check
darwin-rebuild build --flake ".#$(scutil --get LocalHostName)"
```

Activate after reviewing the build. System activation must run as root, so
`sudo` is required for `switch`:

```bash
sudo darwin-rebuild switch --flake ".#$(scutil --get LocalHostName)"
```


### Weekly dependency updates

The [Renovate workflow](.github/workflows/renovate.yml) runs on Mondays at
04:23 UTC (13:23 JST). When Nix inputs change, it opens one PR refreshing
`flake.lock`. All PRs require a manual merge.

The [flake lock cooldown check](.github/workflows/flake-lock-cooldown.yml)
compares the base and PR lockfiles. Changed inputs must have a `lastModified`
timestamp at least seven days old. A failed check reports when the candidate
becomes eligible. Rerun the failed job on the same PR commit after that time.

1. [Register a private GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app)
   dedicated to Renovate, with webhooks disabled. Set these repository permissions:
   - **Contents** and **Pull requests** to **Read and write** for update branches and PRs.
   - **Issues** to **Read-only** for Renovate's repository initialization query.
   - **Metadata** to **Read-only** (granted automatically).
   Check the Actions logs for configuration and lock-file update errors.
2. Install the App on **Only select repositories** and select only
   `mRshly/dotfiles`. Generate a private key. In the repository's **Settings →
   Secrets and variables → Actions**, set `RENOVATE_APP_CLIENT_ID` as a
   variable using the App's Client ID and `RENOVATE_APP_PRIVATE_KEY` as a
   secret using the full PEM contents.
3. Once the workflow and configuration are on the default branch, select
   **Actions → Renovate → Run workflow** on that branch. Leave **Preview
   updates without writing to GitHub** enabled for the first run. Check the
   logs for a single Nix lock-file maintenance candidate and
   any artifact errors. An up-to-date lockfile can produce no diff. To open
   update PRs immediately, dispatch again with the preview option off.

Before merging a Nix update PR, check out its branch on an Apple Silicon Mac
and run the two commands under **Daily build without activating** above.
Review the `flake.lock` diff and the build result before merging.

### Fish plugins (not yet in Nix)

Fish itself and its config are managed by Home Manager (`nix/home/programs/fish.nix`), but the [fisher](https://github.com/jorgebucaran/fisher) plugin manager and its plugins are not yet migrated and must still be installed manually:

```bash
curl -sL https://raw.githubusercontent.com/jorgebucaran/fisher/main/functions/fisher.fish | source && fisher install jorgebucaran/fisher
fisher install jethrokuan/z patrickf1/fzf.fish edc/bass
```

### Fish completions

`nix/home/programs/fish-completions.nix` declares where completions for Nix and
Homebrew tools come from. Nix packages ship their own and need no entry. The
module adds Homebrew's `vendor_completions.d` to `fish_complete_path`. A tool
that ships none, such as `op`, gets a `completions/<cmd>.fish` that runs its
generator the first time fish completes it. Do not `source` completions in
`config.fish`: Home Manager resets `fish_complete_path` at its end, which
drops completions that are already loaded.

## Homebrew

Homebrew is managed declaratively by the nix-darwin `homebrew` module in
`nix/darwin/homebrew.nix`, with `onActivation.cleanup = "uninstall"`.

Anything not declared there is uninstalled on every `darwin-rebuild switch`.
This covers formulae, casks, taps, and Mac App Store apps. A manual
`brew install` only survives until the next switch, so add it to
`nix/darwin/homebrew.nix` to keep it.

Packages live in Homebrew only when they cannot move to nixpkgs. The reason for
each one is recorded as a comment above the `brews` list.

## Per-project development environments

Global tools live in `nix/home/packages.nix`. Project-specific toolchains are
pinned inside each project with one of the following two options (mise and
other version managers are not used):

- **Nix flake** (`flake.nix` with a `devShells` output): enter with
  `nix develop`. Use this when the project already uses Nix or needs full
  control over the environment.
- **devbox** (`devbox.json`): enter with `devbox shell`, or run a command with
  `devbox run <script>`. Use this for a lighter setup or when non-Nix users
  and CI need the same environment. `devbox global` is not used.

## Security maintenance

Nix pins the toolchain (node, pnpm, yarn, uv, ...) with hashes and signed
binary caches. It does **not** protect the packages those tools download from
npm / PyPI, Homebrew, or code fetched at run time. Supply chain attacks
(malicious releases, compromised maintainer accounts, install-script worms)
mostly come in through those gaps.

### Daily

- **Build before switch, and review what changed.**

  ```bash
  darwin-rebuild build --flake ".#$(scutil --get LocalHostName)"
  nix store diff-closures /run/current-system ./result
  sudo darwin-rebuild switch --flake ".#$(scutil --get LocalHostName)"
  ```

  Unexpected new packages or version jumps are the signal to stop.
- **Review lockfile diffs before committing or installing.** This covers
  `flake.lock`, `devbox.lock`, `pnpm-lock.yaml`, `package-lock.json`,
  `yarn.lock` and `uv.lock`. Check that the sources are the expected
  repositories and registries, not forks or tarball URLs.
- **Install from the lockfile only:** `pnpm install --frozen-lockfile`,
  `npm ci`, `yarn install --immutable`, `uv sync --locked`. Add or upgrade a
  dependency as a separate, intentional step.
- **Do not run unpinned remote code.** Avoid `npx <pkg>`, `pnpm dlx`, `uvx`,
  `nix run github:owner/repo` and `curl ... | sh` without a pinned version or
  revision. Pin it (`npx pkg@1.2.3`, `github:owner/repo/<rev>`) when you need it.
- **Read before entering a cloned project.** `nix develop` runs `shellHook`;
  `devbox shell` runs `init_hook` and plugins. Read them first in repositories
  you do not own. Answer **no** when a flake asks to accept its `nixConfig`
  (extra substituters or trusted keys).

### Weekly

- Review Renovate's `flake.lock` PR once `flake-lock-cooldown` passes. For a
  manual update, run `nix run .#update` from the checkout with a current lockfile.
  It generates the candidate outside the checkout and replaces `flake.lock` only
  when the same seven-day check passes. Then build, run `diff-closures` and
  switch as above.
  Keep `flake.lock` in a separate commit so a bad update is easy to revert
  (`sudo darwin-rebuild --rollback` also works).
- Update each active project: `nix flake update` or `devbox update`, review and
  commit the lockfile. Old nixpkgs revisions keep unpatched CVEs.
- Homebrew is not pinned: run `brew outdated` and upgrade on purpose.
  Casks also update themselves.
- Check advisories for the projects you work on (`pnpm audit`, `npm audit`,
  GitHub Dependabot alerts).

### Vulnerability scan

A launchd agent (`nix/home/services/vulnix-scan.nix`) runs
[vulnix](https://github.com/nix-community/vulnix) every day at 10:00 against
the runtime closure of `/run/current-system`. It sends a macOS notification
only for advisories it has not reported before, or when the scan fails. A new
advisory is recorded as reported only after the notification is sent, so a
failed notification is retried on the next scan. A scan fails when vulnix does
not print a report, or when its exit status or a traceback shows that it failed
after printing one.

- Log: `~/Library/Logs/vulnix-scan.log`
- Last full report: `~/.local/state/vulnix-scan/report.json`. It also lists
  the packages whose advisories are all in the whitelist (`whitelisted`), so an
  empty `affected_by` can be told apart from a suppressed one.
- Run it by hand: `vulnix-scan`

vulnix matches package names and versions against NVD, so it misses some
issues and reports others that a backported patch already fixed. Check each
new advisory against the [Nixpkgs security tracker](https://tracker.security.nixos.org/)
and the package's patches. When it does not affect this Mac, add it to
`nix/home/services/vulnix-whitelist.toml` with a `comment` and an `until` date.

### Emergency security patches

Patch the package in place when a fix has not reached the pinned nixpkgs. This
leaves `flake.lock` and its seven-day cooldown untouched.

1. Find the upstream fix commit and add one file per package,
   `nix/security-patches/entries/<attr>.nix`, named after the top-level nixpkgs
   attribute. Pin each patch with `fetchpatch` and its `hash`, and name it after
   the CVEs it fixes: vulnix extracts CVE IDs from patch names and treats them
   as fixed. `advisories` takes CVE IDs only, for the same reason.

   ```nix
   { fetchpatch }:
   {
     version = "1.2.3"; # the nixpkgs version the patches apply to
     # The first fixed release of each upstream release series, for example
     # [ "3.0.18" "3.5.4" ] when both series are maintained.
     fixedIn = [ "1.2.4" ];
     # Optional, false by default. Set it to true only after checking that
     # upstream maintains a single release line, so that every later release
     # (1.3.0 and 2.0.0 too) contains the fix. fixedIn must then hold exactly
     # one version.
     # singleReleaseLine = true;
     advisories = [ "CVE-2026-0001" ];
     patches = [
       (fetchpatch {
         name = "CVE-2026-0001.patch";
         url = "https://github.com/upstream/foo/commit/<sha>.patch";
         hash = "sha256-...";
       })
     ];
   }
   ```

2. Stage the file with `git add nix/security-patches/entries/<attr>.nix`: the
   flake sees only files that Git tracks, so an unstaged entry is silently
   skipped. Then run `nix flake check`. The ledger
   (`nix/security-patches/default.nix`) rejects an entry when:
   - a field is missing or unknown;
   - `fixedIn` is not a non-empty list of numeric versions, or holds two
     versions of one release series (the whole entry is removed at once, so
     list the first release that fixes every advisory of the entry);
   - `singleReleaseLine` is not a boolean, or is true while `fixedIn` holds
     other than exactly one version;
   - `advisories` is empty or holds something other than a CVE ID;
   - `patches` is empty, or an advisory has no patch whose name contains
     exactly that ID;
   - `version` is already fixed.

   The overlay (`nix/overlays/security-patches.nix`) rejects it unless the
   nixpkgs version is still `version`, and when the package would ignore the
   patches: a wrapper built only from `buildCommand` (such as `nodejs`, which
   links `nodejs-slim`), `dontPatch`, `phases` without `patchPhase`, or its
   own `patchPhase`. Patch the
   attribute that builds from source instead. The check also builds every
   patched package.
3. Build, review with `nix store diff-closures`, and switch on both hosts as
   above. Patching a library rebuilds everything that depends on it, because
   the result is no longer in the binary cache. Restart affected processes.
4. After checking out a `flake.lock` update, run
   `nix run .#prune-security-patches` before building. It removes, in one
   commit on the current branch, every entry that the pinned nixpkgs fixes: the
   nixpkgs version is only digits and dots, matches one of `fixedIn` in every
   component but the last (the release series), and is not older than it. With
   `singleReleaseLine = true` the series need not match. `--dry-run` only lists
   them. Run it from a clean checkout without `--override-input` or
   `--reference-lock-file`; it refuses when the evaluated tree is not `HEAD` or
   the evaluated nixpkgs is not the one in `HEAD:flake.lock`. The commit is
   built with Git plumbing and moves the branch only if it still points at the
   evaluated commit, so this repository's pre-commit hook does not run: build
   it as in step 3, then push it to the same branch. If updating the working
   tree fails, it moves the branch back. If a file cannot be deleted (for
   example in a read-only directory), Git only warns: the commit stays on the
   branch, the index no longer tracks the file, and the file is left untracked.
   The script then exits with status 1 and lists the paths; the commit is
   complete, so fix the permissions and delete those files by hand. Do not run
   other Git commands in the
   same checkout while it runs: Git cannot lock HEAD, the index and the branch
   together, so a concurrent `git switch` can leave the removal staged on
   another branch.
5. It exits with status 1 when an entry needs a person: the version changed
   without matching the rule above (a pre-release, another release series, or a
   version still below the fix), or nixpkgs no longer has a readable version for
   the attribute. nixpkgs may have fixed it another way. A backported patch
   keeps the version, and then the build in `nix flake check` fails because the
   patch no longer applies. Delete the entry if nixpkgs contains the fix;
   otherwise update `version` and the patches.

Use an exception to the cooldown only when the fix is in nix-darwin or Home
Manager themselves, or cannot be backported as a patch.

### Rules to keep

- **Nix daemon:** keep `trusted-users = root`, `require-sigs = true` and only
  `cache.nixos.org` as substituter. Adding yourself to `trusted-users` is
  equivalent to root, because it lets any flake add caches and keys. Check
  `/etc/nix/nix.conf` on both hosts (ShadowMercury is managed by Determinate).
- **Package manager quarantine:** `nix/home/programs/package-managers.nix`
  makes the user configs skip releases younger than 7 days and keeps
  dependency install scripts disabled. Do not edit the generated files by hand.
  Build-time assertions reject values below this floor, and `nix flake check`
  fails when the table below differs from the Home Manager settings.

  <!-- BEGIN generated: package-manager-policy -->
  | Tool | File | Setting |
  | ---- | ---- | ------- |
  | npm | `~/.npmrc` | `ignore-scripts=true`, `min-release-age=7` |
  | pnpm | `~/.config/pnpm/config.yaml` | `enableGlobalVirtualStore: false`, `minimumReleaseAge: 10080`, `strictDepBuilds: true` |
  | yarn | `~/.yarnrc.yml` | `enableScripts: false`, `npmMinimalAgeGate: 10080` |
  | uv | `~/.config/uv/uv.toml` | `exclude-newer = "7 days"` |
  | bun | `~/.config/.bunfig.toml` | `install.minimumReleaseAge = 604800` |
  <!-- END generated: package-manager-policy -->

  When an urgent security fix cannot wait, override it per project or per
  command (for example `pnpm-workspace.yaml` `minimumReleaseAgeExclude`,
  `npm install --min-release-age=0`, `uv lock --exclude-newer-package`).
  Allow a dependency's build script per project only after reading it
  (`pnpm approve-builds`, `dependenciesMeta` in yarn).

- **Homebrew taps** are arbitrary Ruby from GitHub. Add a third-party tap only
  when nixpkgs cannot provide the tool, and record why in
  `nix/darwin/homebrew.nix`.
- **Secrets:** run `./scripts/init.sh` after cloning so the gitleaks
  pre-commit hook is active. Keep tokens in 1Password / dotenvx, never in this repository.
- **Fisher** is installed by `curl | source` from `main`. Read the script
  first, or pin it to a release tag.

## Keyboardio Atreus

Keymaps and flashing scripts for my
[Keyboardio Atreus](https://shop.keyboard.io/products/keyboardio-atreus) live in
a separate repository: [mRshly/atreus-config](https://github.com/mRshly/atreus-config).

`nix/home/programs/fish.nix` exports `KALEIDOSCOPE_DIR`, which those scripts use
to locate [Kaleidoscope](https://github.com/keyboardio/Kaleidoscope).
