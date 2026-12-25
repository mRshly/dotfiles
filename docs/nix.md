# Nix & Packages

Operational notes for Nix flakes, Homebrew, Fish plugins, and per-project environments.

## Weekly Dependency Updates

See [docs/flake-update.md](flake-update.md) for how the 7-day cooldown updater (`nix run .#update`), PR check (`nix run .#check-update`), and GitHub App workflow work.

## Homebrew

Managed declaratively in `nix/darwin/homebrew.nix` with `onActivation.cleanup = "uninstall"`. Anything installed manually via `brew install` is removed on the next `darwin-rebuild switch`, so declare persistent formulae, casks, taps, and Mac App Store apps there. Keep packages in nixpkgs whenever possible.

## Fish Plugins (Manual)

Fish and its config live in `nix/home/programs/fish.nix`, while [fisher](https://github.com/jorgebucaran/fisher) plugins are still installed manually on a new machine:

```bash
curl -sL https://raw.githubusercontent.com/jorgebucaran/fisher/main/functions/fisher.fish | source && fisher install jorgebucaran/fisher
fisher install jethrokuan/z patrickf1/fzf.fish edc/bass
```

## Neovim Plugins (`nvim-minimal`)

`nix/home/programs/nvim-minimal.nix` builds the plugins from flake inputs and links them into Neovim's native package directory, so there is no plugin manager. Each plugin is its own input so that Dependabot detects its updates and the PR shows its revision. Their settings stay in `private_dot_config/nvim-minimal/lua/plugins/`. To add one, declare it in `flake.nix` as `<name>-nvim` with its branch and `flake = false`, then list it in that file. The name puts it in Dependabot's `nvim-plugins` group. After adding or removing a plugin, run `darwin-rebuild switch` before `chezmoi apply`. Plugins that need compiling can come from `pkgs.vimPlugins` instead; those only move with `nixpkgs`.

The regular `nvim` config still uses LazyVim and `lazy-lock.json`.

## Per-project Environments

Global tools live in `nix/home/packages.nix` (no `mise` or other global version managers). Pin project toolchains with either:

- **Nix flake** (`flake.nix` with `devShells`): enter with `nix develop`.
- **devbox** (`devbox.json`): enter with `devbox shell` or `devbox run <script>` (`devbox global` is not used).
