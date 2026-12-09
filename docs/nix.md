# Nix & Packages

Operational notes for Nix flakes, Homebrew, Fish plugins, and per-project environments.

## Weekly Dependency Updates

- [`.github/workflows/flake-update.yml`](../.github/workflows/flake-update.yml) runs on Mondays at 04:23 UTC (13:23 JST). Each direct input is locked to the revision that was the branch tip at least 7 days earlier, and changes are opened as a PR on `automation/flake-update` for manual merge.
- [`.github/workflows/flake-lock-cooldown.yml`](../.github/workflows/flake-lock-cooldown.yml) verifies that every changed input in a PR is an unchanged direct GitHub input whose new revision became the branch tip at least 7 days ago.

Manual update from a local checkout:

```bash
GH_TOKEN=$(gh auth token) nix run .#update
```

Before merging an update PR, check out the branch on an Apple Silicon Mac, run `nix flake check` and `darwin-rebuild build --flake ".#$(scutil --get LocalHostName)"`, and inspect the `flake.lock` diff and build result.

### GitHub App Setup (for the Update Workflow)

PRs opened with `GITHUB_TOKEN` do not trigger required checks, so the workflow uses a private GitHub App:

1. Register a private GitHub App with webhooks disabled and repository permissions **Contents: Read and write**, **Pull requests: Read and write**, and **Metadata: Read-only**.
2. Install it only on `mRshly/dotfiles` and generate a private key.
3. In **Settings → Secrets and variables → Actions**, set variable `FLAKE_UPDATE_APP_CLIENT_ID` and secret `FLAKE_UPDATE_APP_PRIVATE_KEY` (full PEM).
4. Trigger manually via **Actions → Flake update → Run workflow** on the default branch.

## Pinned Overlays

`nix/overlays/pnpm.nix` pins `pnpm-pinned` ahead of `nixpkgs`. Because `flake.lock` does not cover it, pick a release that is at least 7 days old when bumping.

On `flake.lock` updates, check whether `nixpkgs` has caught up:

```bash
nix eval --raw .#darwinConfigurations.ShadowComet.pkgs.pnpm_12.version
```

Once it catches up, remove the overlay and switch back to `pkgs.pnpm`.

## Homebrew

Managed declaratively in `nix/darwin/homebrew.nix` with `onActivation.cleanup = "uninstall"`. Anything installed manually via `brew install` is removed on the next `darwin-rebuild switch`, so declare persistent formulae, casks, taps, and Mac App Store apps there. Keep packages in nixpkgs whenever possible.

## Fish Plugins (Manual)

Fish and its config live in `nix/home/programs/fish.nix`, while [fisher](https://github.com/jorgebucaran/fisher) plugins are still installed manually on a new machine:

```bash
curl -sL https://raw.githubusercontent.com/jorgebucaran/fisher/main/functions/fisher.fish | source && fisher install jorgebucaran/fisher
fisher install jethrokuan/z patrickf1/fzf.fish edc/bass
```

## Per-project Environments

Global tools live in `nix/home/packages.nix` (no `mise` or other global version managers). Pin project toolchains with either:

- **Nix flake** (`flake.nix` with `devShells`): enter with `nix develop`.
- **devbox** (`devbox.json`): enter with `devbox shell` or `devbox run <script>` (`devbox global` is not used).
