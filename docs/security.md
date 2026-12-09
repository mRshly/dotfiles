# Security Maintenance

Supply-chain routines and package-manager quarantine policy for tools outside `flake.lock` (npm, PyPI, Homebrew, runtime fetchers).

## Daily

- **Review before activating:** run `darwin-rebuild build`, inspect `nix store diff-closures /run/current-system ./result`, and stop on unexpected packages or version jumps before running `switch`.
- **Review lockfile diffs** (`flake.lock`, `devbox.lock`, `pnpm-lock.yaml`, `package-lock.json`, `yarn.lock`, `uv.lock`) for unexpected registries, forks, or tarball URLs.
- **Install from lockfiles only:** `pnpm install --frozen-lockfile`, `npm ci`, `yarn install --immutable`, `uv sync --locked`.
- **Pin remote execution:** avoid unpinned `npx`, `pnpm dlx`, `uvx`, `nix run github:owner/repo`, or `curl ... | sh`; specify an exact version or commit rev.
- **Inspect untrusted repos before entering:** read `shellHook` (`nix develop`) and `init_hook`/plugins (`devbox shell`) first, and decline untrusted `nixConfig` prompts.

## Weekly

- Review the automated flake update PR (or run `GH_TOKEN=$(gh auth token) nix run .#update`), then build, diff closures, and switch. Keep `flake.lock` in its own commit for easy rollback (`sudo darwin-rebuild --rollback` also works).
- Update active projects (`nix flake update` / `devbox update`) and commit reviewed lockfiles.
- Check `brew outdated` and upgrade intentionally (casks also self-update).
- Review advisories (`pnpm audit`, `npm audit`, Dependabot alerts).

## Rules

- **Nix daemon:** keep `trusted-users = root`, `require-sigs = true`, and only `cache.nixos.org` as substituter in `/etc/nix/nix.conf` on both hosts (`ShadowMercury` is managed by Determinate).
- **Package manager quarantine:** `nix/home/programs/package-managers.nix` enforces a 7-day minimum release age and disables dependency install scripts. Do not edit generated configs by hand. `nix flake check` verifies build-time lower bounds and keeps the table below in sync:

  <!-- BEGIN generated: package-manager-policy -->
  | Tool | File | Setting |
  | ---- | ---- | ------- |
  | npm | `~/.npmrc` | `ignore-scripts=true`, `min-release-age=7` |
  | pnpm | `~/.config/pnpm/config.yaml` | `minimumReleaseAge: 10080`, `strictDepBuilds: true` |
  | yarn | `~/.yarnrc.yml` | `enableScripts: false`, `npmMinimalAgeGate: 10080` |
  | uv | `~/.config/uv/uv.toml` | `exclude-newer = "7 days"` |
  | bun | `~/.config/.bunfig.toml` | `install.minimumReleaseAge = 604800` |
  <!-- END generated: package-manager-policy -->

  Override per project or per command only for urgent fixes (e.g. `pnpm-workspace.yaml` `minimumReleaseAgeExclude`, `npm install --min-release-age=0`, `uv lock --exclude-newer-package`), and approve build scripts per project only after reading them (`pnpm approve-builds`, `dependenciesMeta` in yarn).
- **Homebrew taps:** add third-party taps only when nixpkgs cannot provide the tool, and document why in `nix/darwin/homebrew.nix`.
- **Secrets:** run `./scripts/init.sh` to enable the `gitleaks` pre-commit hook; store secrets in 1Password / dotenvx.
- **Fisher:** inspect the upstream install script (or pin to a tag) before piping to `source`.
