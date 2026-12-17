# Skill pruning plan, November 27, 2026

Status: **Phase 2 applied in source; Phase 1 waits on the owner's claude.ai
account settings.** The owner's decisions are recorded at the end.

## Why

Recent research suggests that a few short, focused skills help, while large or
overlapping sets can make results worse:

- Curated skills raised average pass rates from 33.9% to 50.5% in SkillsBench,
  but the gain in software engineering was only about 4.5 points. Focused
  skills beat exhaustive ones, and self-written skills did not help
  ([arXiv 2602.12670](https://arxiv.org/abs/2602.12670)).
- Agents often pick a similar but wrong skill ("skill shadowing"), and skill
  descriptions change behavior even when the skill is never invoked
  ([OpenReview](https://openreview.net/pdf/d0442bc35b36808ccd4a60602430b40597dff620.pdf),
  [arXiv 2607.22520](https://arxiv.org/pdf/2607.22520)).
- In Vercel's evals, agents often skipped available skills; an always-visible
  8 KB index in AGENTS.md did better
  ([Vercel](https://vercel.com/blog/agents-md-outperforms-skills-in-our-agent-evals)).
- Recent Claude models follow instructions closely enough that emphatic wording
  written for older models causes overuse
  ([Anthropic prompting guide](https://platform.claude.com/docs/build-with-claude/prompt-engineering/claude-prompting-best-practices)).

Most of these results come from single benchmarks or preprints. This plan
therefore removes the clear duplicates first and measures the rest before
demoting it.

## What is installed now

Checked on Kvant on 2026-11-27.

**Patstack (Subsets).** Core has 27 owners, and the same 27 are linked for
Claude Code (`~/.claude/skills`) and Codex (`~/.codex/skills`). Their `SKILL.md`
bodies are 13 to 80 lines and load their procedures on demand. The other 223
library skills are not listed in sessions; `find-and-load-skills` reaches them
when needed. Task stacks add owners only when Subsets selects them. This part
is already lean.

**Synced claude.ai plugins (Claude Code only).** These come from the claude.ai
account through `~/.claude/plugins/synced/`. Patstack does not own them, and
Codex does not see them.

| Plugin | Skills | Notes |
|---|---|---|
| `social-media-skills` | 106 | Only relevant to SUBCULT posting work |
| `superpowers` | 15 | Also a SessionStart hook that says to invoke a skill on "even a 1% chance" |
| `design-superpowers` | 11 | Overlaps `style-web-ui` and `create-subcult-branding` |
| `mattpocock-skills` | 5 in the current cache (the session list showed about 12) | Overlaps debugging, TDD, review and research |
| `modern-web-guidance` | 2 | Overlaps `react-and-nextjs` and `style-web-ui` |
| `cowork-plugin-management` | 2 | Not used in this fleet's work |
| `frontend-design` | 1 | Overlaps `style-web-ui` |
| `caveman` | 1 | Output style, not a procedure |

Anthropic's own skills (`docx`, `pdf`, `pptx`, `xlsx`, `docs`, `deep-research`
and others) and Claude Code's built-in skills also appear. They are tied to
Claude features, so this plan keeps them.

Together that is roughly 200 descriptions in every Claude Code session, against
27 in Codex.

**No measurements.** `evaluations/acceptance.json` says "no independent model
behavior runs performed". The fleet has never measured whether any skill helps.

## Rule for keeping a skill

Keep a skill in core when it carries at least one of:

1. facts about this fleet that a model cannot infer (hosts, identities, deploy
   and PR rules);
2. scripts that run;
3. limits on what the agent may do;
4. a fix for a mistake the model has been seen to make.

Otherwise, move it out of core into a task stack, where it stays reachable
through Subsets and `find-and-load-skills`. Nothing is deleted.

## Phase 1: turn off overlapping synced plugins in Claude Code

This is the largest cut, and it needs no evaluation, because each plugin either
duplicates a core owner or does not apply to everyday work.

1. In `~/.claude/settings.json`, set these to `false` under `enabledPlugins`,
   the same way the file already turns off `figma@synced` and others:
   `superpowers@synced`, `mattpocock-skills@synced`,
   `design-superpowers@synced`, `modern-web-guidance@synced`,
   `frontend-design@synced`, `cowork-plugin-management@synced`,
   `caveman@synced`, `social-media-skills@synced`.
   Check the exact plugin keys with `/plugin` first; the names above come from
   each plugin's `plugin.json`.
2. Turn `social-media-skills` back on only where posting work happens, through
   that project's `.claude/settings.json`. Untested: whether a project setting
   can enable a synced plugin that the user setting turns off. Test this before
   relying on it.
3. Check: start a fresh Claude Code session and confirm that the skill list no
   longer shows those plugins, that the superpowers SessionStart text is gone,
   and that the 27 Subsets skills are still listed.
4. Rollback: set the same keys back to `true`.

Before step 1, check that no scheduled job depends on these plugins. A search
of `~/.local/share/posting-dashboard/current` and `~/Work/Subcult` on
2026-11-27 found no references to `social-media-skills`, `superpowers` or
`mattpocock`; the timer prompts themselves were not reviewed.

Effect: roughly 140 fewer descriptions and one fewer forced-invocation hook in
Claude Code. Codex is unaffected.

## Phase 2: measure the general-purpose core skills

These core owners hold general engineering advice, with no fleet facts and no
scripts, according to a 2026-11-27 search of their trees:

- `golang`, `python-projects`, `typescript`, `react-and-nextjs`
- `build-apis`, `build-and-fix-auth`, `postgres`, `improve-performance`
- `plan-and-implement-changes`, `define-requirements`

For each one:

1. Choose three real tasks from fleet repositories where the skill should
   apply, and one nearby task where it should not.
2. Run each task in a fresh worktree twice: with the current core, and with
   core minus that skill. Use Claude Code and Codex, at the model and effort
   used for daily work.
3. Record whether the task passes its tests, the time and tokens used, and
   whether the agent loaded the wrong skill.
4. If removing the skill causes no loss, move it from `profiles/core.txt` to the
   task stack that fits (most go to `build-and-ship`), and record the result in
   `catalog/qualification.json`.

Budget: 10 skills × 4 tasks × 2 conditions × 2 clients = 160 runs. To halve
that, test only Claude Code first, or test the four language skills first,
since SkillsBench suggests that is where gains are smallest.

These core owners stay without testing because they meet the rule above:
`write-plainly` (required by the documentation policy), `manage-git-and-prs`,
`manage-roadmaps-and-issues`, `build-and-fix-ci`, `manage-deployment-secrets`,
`create-subcult-branding`, `verify-implementation`, `review-code-changes`,
`fix-bugs`, `bash-scripts`, `style-web-ui`, `handoff-and-recall-work`,
`find-and-load-skills`, `research-with-sources`, `investigate-code` and
`hillclimb` (run only on explicit request).

If every candidate fails to help, core drops from 27 owners to 17.

## Phase 3: reword emphatic instructions

Search the core owners and the global instructions for ALL-CAPS rules and
unexplained "must" or "never" wording, and replace each with a statement of
when the rule applies and why. A 2026-11-27 count found two such lines in core
`SKILL.md` files (both in `golang`), so this pass is small. Leave authorization
and secret-handling rules as firm as they are.

## Phase 4 (optional): test an always-visible index

Vercel's result suggests that a short route index in the global instructions
may work better than relying on `find-and-load-skills`. Add a compressed index
of the task stacks to the generated global file as a third condition in the
Phase 2 runs. Adopt it only if it beats the current setup on those tasks.

## Decisions (2026-11-27)

1. **Phase 1:** turn the plugins off in claude.ai account settings, so every
   device follows. `social-media-skills` is off too, with no project exception.
   This needs the owner's claude.ai login; the local `~/.claude/settings.json`
   is not changed.
2. **Phase 2:** move the candidates out of core now, without measuring first,
   and bring back any skill that turns out to be missed. Nine moved to
   `build-and-ship`: `golang`, `python-projects`, `typescript`,
   `react-and-nextjs`, `build-apis`, `build-and-fix-auth`, `postgres`,
   `improve-performance` and `plan-and-implement-changes`. Core is now 18.
   `define-requirements` stays in core, because the global instructions send
   `grill-me` and `grill-with-docs` requests to it.
3. **Runs:** none. With the move already decided, an A/B run no longer gates
   anything, and everyday use is a better test of what is missed than a few
   synthetic tasks. To bring a skill back, add it to `profiles/core.txt`,
   regenerate with `scripts/stack-catalog.py`, update the core count in the
   tests, and redeploy. For one task only, `subsets apply --build-and-ship` or
   `find-and-load-skills` reaches it without a change.
4. Phases 3 and 4 are not started.
5. Phase 1 done by the owner on 2026-11-27, except that the owner wanted
   `improve-codebase-architecture` kept. Patstack already carries it as the
   module-deepener mode of `design-architecture` (merged on 2026-11-03), so
   `design-architecture` joins core instead of re-enabling the plugin. Core
   is now 19.
6. On 2026-11-27 the owner approved a further cut to 11 core skills: the
   ones carrying fleet rules (`manage-git-and-prs`,
   `manage-roadmaps-and-issues`, `build-and-fix-ci`,
   `manage-deployment-secrets`), `write-plainly`, `define-requirements`,
   `design-architecture`, `handoff-and-recall-work`, `find-and-load-skills`,
   and, at the owner's request, `style-web-ui` and `create-subcult-branding`.
   `bash-scripts`, `fix-bugs`, `investigate-code`, `research-with-sources`,
   `review-code-changes`, `verify-implementation`,
   `write-and-revise-nonfiction` and `hillclimb` leave core; the ones not
   already in `build-and-ship` join it. The global instructions now carry a
   generated index of every skill outside core by task set (Phase 4, adopted
   without the comparison run).
7. On 2026-11-27 the owner removed 35 skills with little or no recorded use
   (counted from Kvant's Codex sessions since 2026-09-01 and Claude Code
   sessions from October and November). They are archived under
   `archive/removed-skills-2026-11-27/` with retired-name records and can be
   restored from there. Kept at the owner's request: `describe-artist-sound`,
   `diagnose-song-lyrics`, `backtest-trading-strategies` and
   `manage-super-productivity`. Removed: `docx-files`, `pdf-files`,
   `spreadsheet-files`, `slide-decks`, `summarize-commits`,
   `analyze-code-ownership`, `analyze-technology-impact`,
   `diagnose-reasoning`, `claude-code-git-safety`, `build-with-cursor-sdk`,
   `ralph-workflow`, `improve-seo`, `plan-ad-campaigns`,
   `create-sales-materials`, `manage-sales-pipeline`,
   `research-market-positioning`, `improve-conversion-rates`,
   `model-startup-finances`, `plan-content-strategy`,
   `present-data-findings`, `build-userscripts`, `build-vscode-extensions`,
   `build-web-games`, `improve-game-design`, `create-videos`,
   `analyze-ram-dumps`, `secure-web-code`, `integrate-stripe-payments`,
   `pci-dss-compliance`, `use-obsidian-cli`, `karakeep-bookmarks`,
   `check-and-tune-systems`, `configure-opencode`, `build-opentui-apps` and
   `tradingview-lightweight-charts`. Selectable skills drop from 105 to 70.
8. On 2026-12-17 the owner made Sputnik's lineup the default core on every
   host. They had applied `build-and-ship` and `operate-homelab` there by hand
   on 2026-12-14, so core is now the union of those two sets and the previous
   11: 42 skills. This reverses decisions 2 and 6 for those skills. The 35
   archived skills stay archived.
