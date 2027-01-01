---
name: mockup
description: Use when you brainstorm, propose, plan or code a change that adds or changes a screen, a dialog, a button or a UI state - draws the change in the panel's mockup file in mockups/ first, generates and publishes the claude.ai mockups canvas for review, gets the user's approval, and after the merge turns the proposal into the current state. Also use for "update the mockup", "draw it first", "show me how it would look", or when mockup-drift.sh lists commits.
---

# Mockup first

Each panel of the app has a mockup file in [mockups/](../../../mockups/README.md): static HTML
that draws the screens as frames, with notes under each frame. **The file is the source.** One
private claude.ai Design canvas shows the frames as artboards.
[scripts/mockups-to-canvas.mjs](../../../scripts/mockups-to-canvas.mjs) generates it. The user
reviews there and sends comments to Claude. The registry in
[mockups/README.md](../../../mockups/README.md) maps each panel to its file and source paths.

The repo is public and the canvas is private, so the canvas link is only in the gitignored
`.claude/settings.local.json` of the main checkout. This checkout:
!`jq -r '.env.FRAME_GALLERY_MOCKUPS_ARTIFACT // "NOT SET"' "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.claude/settings.local.json" 2>/dev/null || echo "NOT SET"`

A UI change goes into the mockup file first. The plan and the code follow after the user approves
it. Skip this skill for a change that the user cannot see (backend logic, tests, refactors).

## The one rule

**Change the file, then generate and publish the canvas.** Never edit an artboard on the canvas.
A canvas edit is not in git, and the next publish erases it.

Each frame has a fixed name, `data-board="<page>-<slug>"`. Never change the name of an existing
frame: the artboard would lose its comments and its position.

## Steps: draw a proposal

1. Find the panel in the registry.
2. Read the Vue files of the change, so that the frame starts from the real current state.
3. Change the mockup file:
   - Put each changed element or frame in `<div class="open"><span class="tag">Proposal (task NN)</span> ... </div>`.
   - For a new frame, put the tag in its `<h2>` too, and give it a new unique `data-board` name.
   - Add the notes for the change as `<li class="prop">`, with the new behaviour in `<b>`.
   - Keep the other frames as they are.
4. Generate and publish the page (see below). Give the user the canvas link, name the changed
   artboards, and list what changed. Ask for the review.
5. Read each comment that the user sends. Its anchor names an artboard, `project/<name>.dc.html`:
   find the frame with `grep -n 'data-board="<name>"' mockups/*.html`. Change the file, generate
   and publish again. Then reply to the comment and resolve it.
6. When the user approves, commit the mockup file with the task file `_tasks/NN-<name>.md`, and
   add this section to the task file:
   ```markdown
   ## Design

   Frames N and M of [mockups/<page>.html](../mockups/<page>.html), marked "Proposal (task NN)".
   ```

Each proposed frame must map to a step of the plan. The plan must not change a screen that no
frame shows.

## Steps: after the merge to `master`

1. Remove the `open` boxes and the "Proposal (task NN)" tags of the task. Change its `li.prop`
   notes to plain `<li>`.
2. Make the frames match the merged code. Remove an open point that the task fixed.
3. Commit the file, then generate and publish the page.
4. Run `bash scripts/mockup-drift.sh`. It must not list the page.

If the user drops the feature, restore the file from the commit before the proposal. Then generate
and publish the page.

## Publish

Use the Artifact tool of the session. Its name differs: it is either one `Artifact` tool, or a
set of `mcp__claude-artifacts__*` tools. The steps name the second set.

**Link set:**

1. Read `project/canvas.json` of the live canvas (`read_file` with `paths`) and save it.
2. Generate into an empty scratch folder. Use `--pages` for only the changed pages:
   ```bash
   node scripts/mockups-to-canvas.mjs --out <out> --live <saved canvas.json> [--pages local,tv]
   ```
   The script prints `files` (the artboards it wrote) and `removed` (artboards that are no longer
   in the source).
3. Publish once in patch mode (`publish_files`): each printed file plus `project/canvas.json`,
   with the same path as `as`. Put each `removed` path in `remove`. Give `base_version`.
4. If the publish is refused because the canvas changed, read the file that the refusal names. If
   somebody edited an artboard, show the change to the user. Copy it into the HTML file if the
   user wants it. Then generate and publish again.

**Link "NOT SET":**

1. Read `.claude/settings.local.json` of the main checkout yourself. Then look for an artifact
   with the title "Frame Art Gallery: UI mockups" in the artifact list. Follow `next_cursor`
   to the end: the first page can be empty although a later page has a match. Never make a second canvas
   for an owner who has one.
2. Create the canvas from the Design type (`guide` with `intent: "design"` gives its slug, then
   `create_from_type`), with the title "Frame Art Gallery: UI mockups".
3. Generate all pages without `--live`, and publish as in step 3 above.
4. Merge the link into the file. Do not overwrite it: it also holds the permissions.
   ```bash
   f="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.claude/settings.local.json"; [ -f "$f" ] || echo '{}' > "$f"
   jq --arg u "<canvas link>" '.env = ((.env // {}) + {"FRAME_GALLERY_MOCKUPS_ARTIFACT": $u})' "$f" > "$f.new" && mv "$f.new" "$f"
   ```

If the session has no Artifact tool, change the file anyway. Say that the canvas is not published.
The user can open the file in a browser.

## A new page

1. Copy an existing mockup file: the shared CSS, the page header and the nav.
2. Add a row to the registry, a link to the nav of the other files, and a card to `index.html`.
3. Start each `data-board` name with the file name.

## Drawing rules

- Draw the code, not the docs. Copy each label from the Vue template, and check it with `grep -F`.
- Use invented data only: "Living Room Frame", "harbour-at-dawn.jpg", "Living room spring". Never
  use a real TV name, IP address, folder or file name of the user: the repo is public.
- Write the notes in Simplified Technical English. Give the trigger, the result, the conditions
  and the API endpoint. One fact in each sentence.
- Give a value only if the screen shows it, or if its code is in a source path of the row. Then the
  drift script sees a change to it.
- Put a bug or a gap that you see into "Open points" with `file:line`. Do not fix it in the
  mockup task. Check each line number with `sed -n`.
- Close each element and quote each attribute. Do not use two opening braces together. The
  generator stops on them.
- Look at the result before you show it: take a screenshot of the file with headless Chrome.
