# 20 - Phone first

Status: Done

The app is used mainly from a phone. The user approved all changes below, with one rule: do not change the design only to change it. The colours, the button names and the PC layout stay. A prototype of the phone screens was approved by the user.

"Phone" below means the layout for a narrow window (today: below 768 px).

## Changes

1. **Installation offer.** Web app manifest (`display: standalone`, icons 192 and 512 px, one maskable, an Apple touch icon, `theme-color`). Name "Samsung Frame Art Gallery", short name "Frame Art". On the first visit on a phone, a sheet offers the installation once.
   - Android: show it only after `beforeinstallprompt`. "Install" calls `prompt()`. "Not now" hides it.
   - iPhone: show the three steps (Share, "Add to Home Screen", "Add") and "OK".
   - Never show it while the TV dialog is open, in an installed app, or on a PC. `localStorage` keeps the answer. The TV dialog gets an "Install app" entry, so the user can find it again.
   - No service worker. Other browsers without `beforeinstallprompt` show nothing.
2. **Back.** The Back button of the phone closes the top dialog, sheet, full image or preview first. Then it clears a selection, then it goes to the place before. Use the History API in one small composable. The URL parameters of today (`tab`, Met filters, collection) must still work after a reload.
3. **One row of places (phone).** A bottom navigation: Local, The Met, Collections, TV. It replaces the title, and the two rows of tabs. A compact header shows the name of the place and the TV button. Respect `env(safe-area-inset-*)` and use `100dvh`.
4. **Two columns (phone).** Two columns at a width of 360 to 430 px. The PC grid does not change.
5. **Buttons with a selection (phone).** With no selection, no action bar. With a selection, the action bar replaces the bottom navigation: "Preview", "Upload (n)", "Upload & Display" (TV: "Delete (n)", "Display"). The header changes to: deselect, "n selected", "Select All", "+ Collection". The crop row moves into the preview. All controls are 44 px high.
6. **Sliders on the preview (phone).** The preview is a full screen with Matte, Crop and "Re-framing", and the result changes at once. Draw it in the browser from a large thumbnail with the same geometry as `image_processor.py`. With several pictures, "Next" and the count show. Each picture keeps its own re-framing position as today. Upload from here. The PC preview dialog stays.
7. **Names and "On TV" mark.** The server remembers each upload that it made: content id, name, source, source key, time. The TV page shows the name in place of `MY_F0021`, and keeps the id for other pictures. Source pictures that are on the TV show "On TV". Entries of pictures that are no longer on the TV are ignored, and removed when the app deletes them.
8. **Turn the phone.** The layout changes without a loss of selection, search, scroll data or an open preview. Keep one mounted instance of each panel.
9. **Museum search without hidden filters.** When the user submits a new search text, the default filters ("Paintings", "Highlights") do not apply, and the controls show that. A filter that the user sets after or with the search applies. The start page with highlights stays as it is.
10. **Photos from the phone.** "+ From phone" on the Local page (phone) opens the file picker (`accept="image/jpeg,image/png"`, several files). The photos go to the folder "From phone" in the writable data folder, because `/images` is read-only. They behave like each other local image: list, folder filter, thumbnail, preview, upload, collections.

Also, for the deployment:

11. **CI.** `.github/workflows/build.yml`: on a push to `master` and on a pull request, run the backend tests, the frontend tests, and the image build with a start check. On a push to `master`, push `ghcr.io/mcsdodo/samsung-frame-art-gallery:main` and `:main-<short sha>`. On a tag `v*`, push `:<tag>` and `:latest`. Push the image that passed the check.
12. **`TV_IP` and pairing.** Done in two own commits on `master` (`git log --grep="(tv)"`). `TV_IP` is the default TV, and a saved choice wins. Newer TVs accept only a client with a token: the app asks for "Allow" on the TV when it opens (`pairTv` in `App.vue`, `TVClient.pair()`). Keep this behaviour. The installation offer waits until the pairing is done. Document both in the README.
13. **Health.** `GET /api/health` answers 200 without a call to the TV. The image has a `HEALTHCHECK` on it.

14. **TV search.** Done: `discover_tvs(hints)` in `tv_discovery.py` also asks each address of the home network on port 8001, because the multicast search does not leave a Docker bridge. Keep it, and document it.

15. **PNG files.** Done: the image folder shows PNG files too, as the README says.

16. **Pull requests #4 and #5.** Their useful commits are on `master` with their authors (#4 in full, four commits of #5). Our changes go on top. What stays from them, in the current look of the app:
   - **Upload queue** (`stores/uploadQueue.js`, `UploadDock.vue`): each upload from Local, The Met and Collections goes into one queue, and the user continues to browse. One image for each request, progress, two automatic retries, "Retry", "Retry failed (n)", remove, cancel the rest. It works on the phone too. No automatic retry if the TV did not confirm an image: it can be on the TV, and a retry would send it twice. "Upload & Display" shows the last image that arrived, also if a later one failed. The browser stores the queue for 24 hours, and a page that opens later continues it. The image that was in transfer shows as failed.
   - **Sort** Local images by newest, oldest or name, and TV artwork by newest or oldest. The browser remembers the choice.
   - **"Hide on TV (n)"** on Local.
   - **`src/backfill_uploads.py`**: finds the source of older pictures on the TV.
   - The tests of #4, for our `MetClient`.
   - The TV library from PyPI.
   Not taken: the new theme, labels, art scripts, "Re-framing" as the default, dimmed pictures.

## API contract

- `GET /api/images`: each item gets `on_tv: bool` and `mtime`. The folder `From phone` also shows in `/api/images/folders`.
- `POST /api/images/phone`, multipart field `files` (several): `{"images": [<item as in the list>], "failed": [{"name", "error"}]}`. JPEG and PNG, at most 50 MB for each file. Stored as JPEG with the EXIF orientation applied. A name that exists gets a number. Path tricks in a name are not possible.
- `GET /api/met/search`, `/api/met/highlights`: each object gets `on_tv: bool`. Collection items get it too.
- `GET /api/tv/artwork`: each item gets `name: string | null` (null: not sent from this app).
- `on_tv` uses the last known list of the TV. It never makes the source lists wait for the TV.
- `POST /api/tv/upload`, `/api/met/upload`: a result that failed can have `retry: bool`. It is true only if a new try cannot put the picture on the TV twice.
- `GET /api/health`: `{"status": "ok"}`.

## Design

The approved prototype, drawn as frames in [mockups/](../mockups/README.md). The frames show the code of this task, so they have no proposal mark.

| Change | Frames |
|---|---|
| 1 Installation | `tv-install` |
| 2 Back, 3 places | `tv-phone`, and the notes of `tv-header-toast` |
| 4 Two columns | `local-phone`, `met-phone`, `collections-phone`, `tv-phone` |
| 5 Selection | `local-phone-selection`, `met-phone`, `collections-phone-settings`, `tv-phone` |
| 6 Preview | `local-phone-preview`, `collections-phone-settings` |
| 7 Names and "On TV" | `local-split-view`, `met-browse`, `tv-artwork` |
| 8 Turn the phone | The notes of `local-phone` |
| 9 Museum search | `met-search`, `met-phone` |
| 10 Photos | `local-phone-photos` |
| 12 Pairing | `tv-connect`, `tv-header-toast` |
| 16 Upload queue | `local-upload-queue` |
| 16 Sort and "Hide on TV" | `local-sort-hide`, `local-phone`, `tv-artwork`, `tv-phone` |

Files: [local.html](../mockups/local.html), [met.html](../mockups/met.html), [collections.html](../mockups/collections.html), [tv.html](../mockups/tv.html).

`collections-phone-settings` keeps its name, but the settings sheet is gone: its controls are in the selection header and in the preview.
