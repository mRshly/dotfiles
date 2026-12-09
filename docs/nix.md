# Nix & Packages

Operational notes for Nix flakes, Homebrew, Fish plugins, and per-project environments.

## Weekly Dependency Updates

See [docs/flake-update.md](flake-update.md) for how the 7-day cooldown updater (`nix run .#update`), PR check (`nix run .#check-update`), and GitHub App workflow work.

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
