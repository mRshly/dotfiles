#!/usr/bin/env bash
# Claude Code status line command
# Displays: cwd | git branch | model | context usage | 5h / 7d rate limits

input=$(cat)

# Current directory (show ~ for home)
cwd=$(echo "$input" | jq -r '.workspace.current_dir // .cwd // ""')
home="$HOME"
cwd="${cwd/#$home/\~}"

# Git branch (skip optional lock to avoid race conditions)
git_branch=""
if git -C "${cwd/#\~/$HOME}" --no-optional-locks branch --show-current 2>/dev/null | read -r branch; then
  [ -n "$branch" ] && git_branch=" $branch"
fi

# Model display name
model=$(echo "$input" | jq -r '.model.display_name // ""')

# Usage segments (context, 5h and weekly rate limits)
# Colored by usage: green < 50%, yellow < 80%, red otherwise
usage_part() {
  local label=$1 pct=$2 color
  color=32
  if awk -v p="$pct" 'BEGIN { exit !(p >= 80) }'; then
    color=31
  elif awk -v p="$pct" 'BEGIN { exit !(p >= 50) }'; then
    color=33
  fi
  printf " \033[%sm| %s:%.0f%%\033[0m" "$color" "$label" "$pct"
}

used_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty')
if [ -n "$used_pct" ]; then
  ctx_str=$(usage_part ctx "$used_pct")
else
  ctx_str=$(printf " \033[32m| ctx:--\033[0m")
fi

# Rate limits appear only when reported
five_pct=$(echo "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
week_pct=$(echo "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')
rate_str=""
[ -n "$five_pct" ] && rate_str+=$(usage_part 5h "$five_pct")
[ -n "$week_pct" ] && rate_str+=$(usage_part 7d "$week_pct")

# Build status line with ANSI colors suited for solarized_osaka_dark
# Using dimmed-friendly colors: cyan for path, yellow for branch, blue for model; usage segments colored by level
printf "\033[36m%s\033[0m" "$cwd"
[ -n "$git_branch" ] && printf " \033[33m%s\033[0m" "$git_branch"
[ -n "$model" ] && printf " \033[34m| %s\033[0m" "$model"
printf "%s" "$ctx_str"
[ -n "$rate_str" ] && printf "%s" "$rate_str"
