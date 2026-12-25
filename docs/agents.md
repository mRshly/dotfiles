# Agent Tools & Integrations

Operational notes for `apm`, `herdr`, partial configs, and RunCat Neo.

## Agent Skills (`apm`)

User-scope skills for Claude Code (`~/.claude/skills`) and Codex (`~/.agents/skills`) are declared in `apm/apm.yml` (symlinked from `~/.apm/apm.yml`) and synced by `chezmoi apply`.

Add and pin a third-party skill:

```bash
cd ~ && apm install -g owner/repo/path
# Copy resolved_commit from ~/.apm/apm.lock.yaml and append #<sha> in apm/apm.yml, then:
chezmoi apply
```

Update the private `mRshly/skills` bundle on an existing machine:

```bash
apm update -g mRshly/skills
```

Caveats:
- Always pass `-g`. Without it, `apm` treats the current directory as a project and writes repo-local files.
- Do not place unmanaged skills with the same name directly in `~/.claude/skills` or `~/.agents/skills`; `apm` refuses to overwrite them.

## Reviewing Pull Requests

`.claude/skills/dotfiles-review` is a project skill, so Claude Code finds it in any checkout of this repository. Run it from the default branch, not from the branch under review:

```text
/dotfiles-review <pr-number>
```

It collects its material with `nix run .#review-material -- <pr-number> <new-directory>`, which reads the public GitHub API: the PR diff, the upstream diff and provenance (rewritten history, commits outside the tracked branch, unverified signatures, first-time authors) of each changed input, and the definition diff and release notes of each package in `nix/home/packages.nix` whose version changed. It also lists characters in that material that a reader cannot see, such as zero-width, bidirectional and tag characters, in `hidden-characters.json`. This does not detect instructions written in visible text. Set `GH_TOKEN` if the API rate limit is reached.

The review does not post to GitHub or merge.

## `herdr` Upgrades

Do not run `herdr integration install` against `$HOME`—it does not recognize the `$HOME` form of the hook command and creates duplicate entries.

After upgrading `herdr`, regenerate the hook scripts into a scratch directory, copy them into the repo, and bump the skill commit pin in `apm/apm.yml`:

```bash
d=$(mktemp -d); mkdir "$d/claude" "$d/codex"
CLAUDE_CONFIG_DIR="$d/claude" herdr integration install claude
CODEX_HOME="$d/codex" herdr integration install codex
cp "$d/claude/hooks/herdr-agent-state.sh" dot_claude/hooks/executable_herdr-agent-state.sh
cp "$d/codex/herdr-agent-state.sh" private_dot_codex/executable_herdr-agent-state.sh
```

Then restart Codex, open `/hooks`, and trust the updated `SessionStart` hook.

## Partial Configs (`modify_` templates)

- `~/.codex/config.toml` (`private_dot_codex/modify_private_config.toml`) and `~/.gemini/antigravity-cli/settings.json` (`dot_gemini/antigravity-cli/modify_private_settings.json`) contain runtime state managed by each CLI. Add shared keys in the templates; **never run `chezmoi re-add`** on these files.
- When changing Claude Code deny/ask rules in `dot_claude/private_settings.json.tmpl`, keep `private_dot_codex/rules/claude-parity.rules` and `tests/test_codex_rules.py` in sync.

## RunCat Neo Setup

After `chezmoi apply`, complete these one-time macOS sandbox steps:

- **Codex**: Restart Codex, open `/hooks`, and trust the user-level `Stop` hook. Once a completed turn creates `~/.codex/runcat-usage.json`, add it in RunCat Neo settings as a Custom Metrics source named `Codex`.
- **Antigravity CLI**: Once the status line creates `~/.gemini/antigravity-cli/runcat-usage.json`, add it in RunCat Neo settings as a Custom Metrics source named `Antigravity`.
