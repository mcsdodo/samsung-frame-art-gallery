# Mockup-first workflow for UI changes

**Date:** 2027-01-01
**Status:** Done

## Goal

Each change that the user will see goes into a mockup first. The user approves the mockup.
Then the plan and the code follow. The process comes from the `kniha-jazd` repo.

## Decisions

| Question | Answer | Who |
|---|---|---|
| Where the mockups live | `mockups/` at the repo root. `CLAUDE.md` does not allow a `docs/` folder. | User |
| Pages | One HTML file for each panel: Local, Met, Collections, TV. Each file also draws its dialogs and its phone layout. | Claude, proposed to the user |
| Source and view | The HTML files are the source. A private claude.ai Design canvas is a generated view. | As in `kniha-jazd` |
| Canvas link | In the gitignored `.claude/settings.local.json` (env `FRAME_GALLERY_MOCKUPS_ARTIFACT`). The repo is public. Git tracked that file, so this task untracks it. | Claude |
| Browser for the generator | Headless Chrome through its command line. No `webdriverio`, no root `package.json`. | Claude |
| Proposal mark | An orange dashed box with the tag "Proposal (task NN)". | Claude |
| Skills that do not exist here | `/task-plan`, `/plan-review`, `/verify` and `/move-to-done` are not ported. `CLAUDE.md` holds their mockup steps. | Claude |
| CI check | None, as in `kniha-jazd`. The skill, the hook and the drift script carry the rule. | As in `kniha-jazd` |

## Plan

- [x] Port `scripts/mockups-to-canvas.mjs` and its tests. Change the folder, the title and the browser.
- [x] Port `scripts/mockup-drift.sh`. Change the registry path.
- [x] Draw the current state: `mockups/local.html`, `met.html`, `collections.html`, `tv.html`, and `index.html`.
- [x] Write the registry `mockups/README.md`.
- [x] Write the `mockup` skill, the commit reminder hook and `.claude/settings.json`.
- [x] Add the rule to `CLAUDE.md`.
- [x] Commit, then run the drift script. It must print nothing.

## Checks

- `node --test scripts/mockups-to-canvas.test.mjs` passes.
- Each page generates, and an artboard looks the same as its source frame.
- The hook exits with 2 after a commit that changes only a `.vue` file, and with 0 if the commit also changes a mockup.
