# UI mockups

Each panel of the app has a mockup: one HTML file in this folder that draws the screens of the
panel, one frame for each state, with notes under each frame. **The files are the source.**

A private claude.ai Design canvas shows all the frames as artboards: one canvas page for each
file, one artboard for each frame. [scripts/mockups-to-canvas.mjs](../scripts/mockups-to-canvas.mjs)
generates it from the files. The owner reviews the frames there and sends comments to Claude.
Nobody edits the canvas by hand. The canvas is private to the claude.ai account that publishes
it, and this repo is public. So its link is in the gitignored `.claude/settings.local.json`,
never in a tracked file.

A change that the user will see goes into the mockup file first, marked "Proposal (task NN)",
before the plan and the code. The steps are in the `mockup` skill
([SKILL.md](../.claude/skills/mockup-skill/SKILL.md)).

To view a mockup without the canvas, open [index.html](index.html) from a clone in a browser.

## Frame names

Each frame has a fixed name: `data-board="<page>-<slug>"` on its `section.frame`. The name is the
artboard file on the canvas, so a rename loses the comments and the position of the artboard.
Keep the name of an existing frame. Give a new frame a new name that is unique in the folder. The
generator stops on a missing or a repeated name.

```bash
node scripts/mockups-to-canvas.mjs --out <scratch dir> [--pages local,tv] [--live <canvas.json>]
node --test scripts/mockups-to-canvas.test.mjs
```

The generator needs Node and Chrome or Chromium (on the `PATH`, or in `CHROME_PATH`). It has no
npm dependencies.

## Registry

[scripts/mockup-drift.sh](../scripts/mockup-drift.sh) reads this table. For each row it lists the
commits that changed a source path after the last commit that changed the mockup file. The
generator reads the same table: each row is one canvas page. Keep one row on one line, and keep
the markers.

Each `.vue` and `.css` file is in exactly one row. A `.js` file is in a row if the notes of that page
describe it. The parts that more than one tab uses are in `local.html`.

<!-- registry:start -->
| Page | File | Source paths |
|---|---|---|
| Local and shared parts | [local.html](local.html) | `src/frontend/src/style.css src/frontend/src/views/LocalPanel.vue src/frontend/src/components/SourcePanel.vue src/frontend/src/components/ImageGrid.vue src/frontend/src/components/ImageCard.vue src/frontend/src/components/ActionBar.vue src/frontend/src/components/CropSettings.vue src/frontend/src/components/PreviewModal.vue src/frontend/src/components/ImagePreview.vue src/frontend/src/components/CollectionPicker.vue src/frontend/src/components/SelectionActions.vue src/frontend/src/components/PhonePreview.vue src/frontend/src/components/SortSelect.vue src/frontend/src/components/UploadDock.vue src/frontend/src/composables/useProcessing.js src/frontend/src/composables/useTvMarks.js src/frontend/src/composables/useStored.js src/frontend/src/stores/uploadQueue.js src/frontend/src/stores/queueStorage.js src/frontend/src/utils/api.js src/frontend/src/utils/sort.js` |
| Museums | [met.html](met.html) | `src/frontend/src/views/MuseumsPanel.vue src/frontend/src/components/ResolutionWarning.vue src/frontend/src/utils/museums.js` |
| Collections | [collections.html](collections.html) | `src/frontend/src/assets/collections.css src/frontend/src/views/CollectionsPanel.vue src/frontend/src/components/CollectionsSidebar.vue src/frontend/src/components/CollectionCard.vue src/frontend/src/components/CollectionBottomSheet.vue src/frontend/src/components/SelectionPreview.vue src/frontend/src/components/EmptyCollection.vue src/frontend/src/components/EmptyCollections.vue` |
| TV and header | [tv.html](tv.html) | `src/frontend/src/App.vue src/frontend/src/views/TVPanel.vue src/frontend/src/components/TvConnectionModal.vue src/frontend/src/components/BottomNav.vue src/frontend/src/components/InstallSheet.vue src/frontend/src/composables/useBack.js src/frontend/src/composables/useSelection.js src/frontend/src/composables/useInstall.js src/frontend/src/utils/install.js` |
<!-- registry:end -->
