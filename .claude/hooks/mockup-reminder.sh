#!/usr/bin/env bash
# PostToolUse hook for Bash: after a git commit that changes a screen but no mockup file, remind
# Claude of the mockup-first rule (.claude/skills/mockup-skill/SKILL.md). It only reminds: a
# change that the user cannot see needs no mockup.
input=$(cat)
echo "$input" | grep -qE '"command"[^}]*git( -C [^ ]+)? commit' || exit 0

files=$(git -C "${CLAUDE_PROJECT_DIR:-.}" diff-tree --root --no-commit-id --name-only -r HEAD 2>/dev/null)
ui=$(echo "$files" | grep -E '^src/frontend/src/.*\.(vue|css)$' | head -5)
[ -z "$ui" ] && exit 0
echo "$files" | grep -qE '^mockups/.*\.html$' && exit 0

# Exit code 2 shows stderr to Claude.
echo "REMINDER: this commit changed a screen ($(echo "$ui" | xargs)). If the user can see the change, update the mockup file of the panel in mockups/ and publish it (mockup skill)." >&2
exit 2
