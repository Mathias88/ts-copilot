# Project Rules

## MANDATORY: Git operations must go through the /git skill

**You MUST ALWAYS use `/git` for every git operation — no exceptions.**

This applies to: `git commit`, `git push`, `git pull`, `git add`, `git status`, `git log`,
`git diff`, `git branch`, `git merge`, `git rebase`, `git stash`, `git reset`, and ALL other git commands.

**Do NOT run git commands directly via Bash.** A hook will block them anyway.

**Correct usage:**
```
/git commit the staged changes with a descriptive message
/git push to origin
/git show me the last 5 commits
```

> If the ~/.claude_git_skill_active flag file gets stuck (e.g. after a crash), delete it manually:
> `rm -f ~/.claude_git_skill_active`
