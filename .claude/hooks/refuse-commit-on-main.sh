#!/usr/bin/env bash
# PreToolUse hook for Bash: blocks `git commit` while the checkout it targets is on main.
set -euo pipefail

input=$(cat)
command=$(jq -r '.tool_input.command' <<<"$input")
dir=$(jq -r '.cwd' <<<"$input")

commit='(^|[;&|[:space:]])git([[:space:]]+-C[[:space:]]+([^[:space:]]+))?[[:space:]]+commit($|[[:space:]])'
[[ $command =~ $commit ]] || exit 0
git_c_dir=${BASH_REMATCH[3]}

# The commit lands in the directory the command moves to, which may be a worktree.
leading_cd='^[[:space:]]*cd[[:space:]]+([^[:space:];&|]+)'
target=$git_c_dir
if [[ -z $target && $command =~ $leading_cd ]]; then
  target=${BASH_REMATCH[1]}
fi
target=${target//[\"\']/}
target=${target/#\~/$HOME}
if [[ -n $target ]]; then
  [[ $target == /* ]] && dir=$target || dir=$dir/$target
fi

branch=$(git -C "$dir" branch --show-current 2>/dev/null) || exit 0
if [[ $branch == main ]]; then
  echo "Refusing to commit on main in $dir; create a feature branch first" >&2
  exit 2
fi
