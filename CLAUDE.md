# Samsung Frame Art Gallery - Development Guide

## Project Overview

Web application for managing artwork on Samsung Frame TVs, used mainly from a phone. Features local image browsing, public domain artwork from three museums (The Met, Cleveland, Wikimedia Commons), and image processing (crop, matte, re-framing). FastAPI backend + Vue 3 frontend, deployed via Docker.

## File Naming Convention

**IMPORTANT:** When creating new files in `_tasks/` directory, use `XX-[FILE_NAME].md` format (e.g. `01-TASK.md`) for easy sorting. Increment XX only for NEW tasks.

**When working on an existing task** (e.g., `15-task.md`), keep the same `XX-` number for all related content (plans, designs, updates). Do NOT increment the number - all task-related documentation stays under the same prefix.

Tasks, plans, and design documents are ALL stored in the `_tasks/` folder. Do NOT create `docs/`, `plans/`, or similar directories. **In plan mode, save the plan file to `_tasks/` instead of `.claude/plans/`.**

## UI Changes: Mockup First

**If the user will see the change, draw it in the mockup file of the panel and get approval before the plan and the code.** Use the `mockup` skill ([SKILL.md](.claude/skills/mockup-skill/SKILL.md)).

1. Brainstorm the change.
2. Draw it in [mockups/](mockups/README.md), marked "Proposal (task NN)". Publish the canvas. Get the approval of the user.
3. Add a `## Design` section to the task file in `_tasks/` that links the approved frames. Then write the plan.
4. Write the code.
5. After the merge, remove the proposal mark, and make the frames match the code.

Before you say that a UI task is done:
- Run `bash scripts/mockup-drift.sh`. It lists the commits that changed a screen after its mockup file. If a listed commit changed what the user sees, update the mockup. If not, say so.
- Run `grep -n "Proposal (task NN)" mockups/*.html` with the task number. After the merge it must find nothing.

The HTML files are the source. The private claude.ai canvas is generated from them by `scripts/mockups-to-canvas.mjs`: never edit it directly. Its link is only in the gitignored `.claude/settings.local.json` (env `FRAME_GALLERY_MOCKUPS_ARTIFACT`), because this repo is public. Never rename the `data-board` of a frame.

## Project Structure

```
/
├── src/
│   ├── main.py                 # FastAPI app entry point, lifespan management
│   ├── backfill_uploads.py     # Command: finds the source of older pictures on the TV
│   ├── api/
│   │   ├── images.py           # /api/images/* endpoints
│   │   ├── tv.py               # /api/tv/* endpoints
│   │   ├── museums.py          # /api/museums/{source}/* endpoints, also at the old address /api/met
│   │   └── collections.py      # /api/collections/* endpoints
│   ├── services/
│   │   ├── tv_client.py        # Samsung TV WebSocket client (singleton)
│   │   ├── tv_discovery.py     # TV search: multicast, and each address of the home network
│   │   ├── tv_settings.py      # Persistent TV selection (JSON in /app/data)
│   │   ├── tv_uploads.py       # Names of the uploads, and the last known list of each TV
│   │   ├── data_store.py       # DATA_DIR and atomic file writes
│   │   ├── local_images.py     # Paths of /images and of the folder "From phone"
│   │   ├── collections.py      # Persistent collections (JSON in /app/data)
│   │   ├── tv_thumbnail_cache.py
│   │   ├── museums/            # One class for each museum, common code in base.py, MUSEUMS by id
│   │   ├── image_processor.py  # Crop, matte, reframe processing
│   │   ├── preview_cache.py    # Preview generation caching
│   │   └── thumbnails.py       # Local image thumbnail generation
│   └── frontend/               # Vue 3 SPA
│       ├── public/             # Web app manifest and icons
│       ├── src/
│       │   ├── App.vue         # Root component
│       │   ├── components/     # Reusable UI components
│       │   ├── composables/    # Shared state: Back, screen, selection, processing, TV marks, install, stored choices
│       │   ├── stores/         # Upload queue
│       │   ├── utils/          # Pure logic with unit tests (*.test.mjs)
│       │   └── views/          # Page-level components (LocalPanel, MuseumsPanel, CollectionsPanel, TVPanel)
│       └── package.json
├── docker/
│   └── Dockerfile              # Multi-stage build
├── .github/workflows/build.yml # Tests, image build and publish
├── docker-compose.yml
├── requirements.txt
├── mockups/                    # UI mockups: one HTML file per panel, and the registry
├── screenshots/                # Pictures of README.md: PC 1400x900, phone 390x844 at 2x (phone-*.jpg), JPEG
├── scripts/                    # Mockup canvas generator and drift check
├── tests/                      # Backend tests
└── _tasks/                     # Design docs, plans, implementation notes
```

## Tech Stack

- **Backend:** FastAPI 0.109+, Python 3.11, Pillow, uvicorn
- **Frontend:** Vue 3.4, Vite 5
- **TV API:** samsung-tv-ws-api (WebSocket-based), PyPI package and module `samsungframetv`, with a fixed version in `requirements.txt`
- **External APIs:** Met Museum Collection API, Cleveland Museum of Art Open Access API, Wikimedia Commons
- **Container:** Docker with multi-stage build

## Key APIs

| Endpoint | Purpose |
|----------|---------|
| `GET /api/images` | List local images |
| `GET /api/images/folders` | List folders |
| `POST /api/images/phone` | Store photos from the phone (multipart field `files`) |
| `GET /api/images/{path}/thumbnail` | Get thumbnail (supports `?size=` param) |
| `GET /api/tv/discover` | Search for TVs |
| `GET /api/tv/status` | TV connection status |
| `GET /api/tv/artwork` | List TV artwork |
| `POST /api/tv/upload` | Upload to TV (with crop/matte/reframe) |
| `POST /api/tv/preview` | Generate preview images |
| `GET /api/museums/{source}/search` | Search a museum: `met`, `cleveland` or `commons`. Without `q`: its start page |
| `GET /api/museums/{source}/departments` | Departments for the filter (only The Met) |
| `POST /api/museums/{source}/preview` | Generate preview images |
| `POST /api/museums/{source}/upload` | Download from the museum and upload to TV |
| `GET, POST /api/tv/slideshow` | Read or change the slideshow |
| `/api/collections/*` | Collections and their items |
| `GET /api/health` | Health check, without a call to the TV |

## Development Commands

```bash
# Docker (production-like)
docker-compose up --build

# Backend only (with hot reload)
pip install -r requirements.txt
uvicorn src.main:app --reload --host 0.0.0.0 --port 8080

# Frontend only (dev server with HMR)
cd src/frontend
npm install
npm run dev

# Backend tests (from the repo root)
python -m unittest discover tests

# Frontend unit tests (Node 21 or newer)
cd src/frontend
npm test

# Frontend build (production)
cd src/frontend
npm run build
```

## CI and Image Tags

`.github/workflows/build.yml` runs the two test suites, builds the image and checks that it starts. Then it pushes the image that passed the check to `ghcr.io/mcsdodo/samsung-frame-art-gallery`. It does not deploy.

- Push to `master`: `:main` and `:main-<short sha>`
- Tag `v*`: `:<tag>` and `:latest`
- Pull request: tests and build only

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `TV_IP` | - | Default TV. A saved choice wins |
| `IMAGES_DIR` | `/images` | Path to mounted images |
| `THUMBNAILS_DIR` | `/thumbnails` | Thumbnail cache directory |
| `DATA_DIR` | `/app/data` | Writable data folder. Set it in tests |
| `DEFAULT_CROP_PERCENT` | `5` | Default edge crop percentage |
| `DEFAULT_MATTE_PERCENT` | `10` | Default matte size percentage |

## Important Implementation Details

1. **TVClient is a singleton** - Access via `get_tv_client()` in `tv_client.py`
2. **Museums are singletons** - Access via `MUSEUMS[id]` in `src/services/museums/`. Collections and upload records store the id: never change it. Two museums can use the same object id, so the frontend uses `artworkKey()` (`met:123`) as the key of a picture. Take the museum of a picture from the picture, never from the list in `MuseumsPanel.vue`: a queue or a collection can have pictures of all museums
3. **TV API calls use thread pool** - Wrapped in `asyncio.to_thread()` to avoid blocking
4. **Thumbnail caching** - MD5 hash-based filenames, supports variable sizes
5. **Preview caching** - Cache key includes crop/matte/reframe params
6. **API version detection** - Auto-detects TV v3.x vs v4.x+ for thumbnail fetching
7. **Data folder** - `/app/data` holds `tv_settings.json`, `tv_token_<ip>` (secret), `tv_uploads.json`, `collections.json` and `From phone/`. Write JSON with `write_json()` in `data_store.py`. If `collections.json` is damaged, the app keeps the good collections, and a copy in `collections.damaged.json`
8. **Frontend API calls** - Use `requestJson()` in `src/frontend/src/utils/api.js`: a plain `fetch` does not fail on an HTTP error. The upload endpoints answer 200 with one result per image: `sendJob()` in `stores/uploadQueue.js` checks it
9. **Messages** - `App.vue` provides `showToast`, `setTvConnected` and `refreshTvStatus`. Get them with `inject()`
10. **TV library results** - `upload()` returns the content id as text, or `None` if the TV did not confirm. The slideshow status has the minutes in `value` and the type `slideshow` or `shuffleslideshow`. Read the library source before an upgrade: the module had another name before 4.x
11. **Met API** - Search uses `/v1.1/search` with `limit` and `offset` (maximum 10,000 together). The museum retired the `/v1/search` address in October 2026. It answers 403 after many object requests, and its objects have no image size
12. **Cleveland API** - It answers 500 for an unknown name in `fields`. Never load `images.full` (a TIFF of up to 500 MB)
13. **Wikimedia Commons API** - The search often answers 200 with the error `cirrussearch-too-busy-error`, so the start page uses `commons_start.json` and not the search. The server renders only some widths (960, 3840). Texts contain HTML with hidden parts
14. **EXIF orientation** - Open each image with `exif_transpose`. If you change the content of a cached thumbnail or preview, change `CACHE_VERSION` in `thumbnails.py` and the prefix in `preview_cache.py`
15. **MasonryWall must stay mounted** - Hide `ImageGrid` and its grid with `v-show`, not `v-if`. The library throws if it unmounts while it redraws. Do not set `min-columns`: a panel that loads while hidden then puts all cards in the first column
16. **Phone layout** - Use `isPhone` from `useScreen.js`, and the same width in CSS: `@media (max-width: 767.98px)`. Each panel has one mounted instance, so a turn of the phone keeps its state. Do not make a second copy of a panel for the phone
17. **Back button** - Give each new dialog, sheet or preview a `useBackLayer(close)` from `useBack.js`. Change the URL only with `goTo()` or `setUrlParams()`. Never call `history.pushState`, `history.replaceState` or `location.reload` in a component
18. **Selection** - Each place registers its selection with `useSelection()`. The header and the action bar of the phone use it
19. **Preview geometry** - `utils/geometry.js` (phone preview) and `_crop_image`, `_add_matte`, `_reframe_image` in `image_processor.py` must give the same result. Change them together
20. **Local paths** - Resolve each local path with `local_images.py`. It checks that the path stays in an image folder. "From phone" is a reserved first folder name
21. **Names and "On TV" marks** - `tv_uploads.py` stores them for each TV IP address. `on_tv` uses the last known list and never calls the TV. After a change on the TV, call `tvChanged()`
22. **Pairing** - Newer TVs need a token, which the TV gives after "Allow". Start the secure port without a token only in `TVClient.pair()`: each other call would show the question on the TV. `POST /api/tv/settings` pairs and checks a new client first, and makes it the current one with `TVClient.use()` only after that
23. **TV search in Docker** - Multicast does not leave a bridge network. `discover_tvs(hints)` also asks each address of the /24 networks of the saved TV and of the browser on port 8001
24. **Installation** - No service worker. Android gives `beforeinstallprompt` only on HTTPS (or localhost). iPhone never gives it, so the sheet shows the steps
25. **Upload queue** - Each panel gives its images to `uploadQueue.enqueue()` in `src/frontend/src/stores/uploadQueue.js`, with one image for each request. `UploadDock.vue` shows the progress. `App.vue` sets `--dock-space`: a new list that scrolls must add it to its bottom padding, as `ImageGrid.vue` does. The queue tries again by itself only if the result has `retry: true`. The server sets it only if a new try cannot put the picture on the TV twice (`UploadError` in `tv_client.py`). Never set it for an upload that the TV did not confirm. `queueStorage.js` keeps the queue of each page in `localStorage` (`uploadQueue:<page id>`), and `App.vue` calls `uploadQueue.restore()` after the pairing. A page holds a Web Lock with the name of its key. Only a page that gets this lock can read or remove the key. Without HTTPS there are no locks, so the pages ask each other with a `BroadcastChannel`. Call `save()` after each change, and before a request goes out: an image with the status `uploading` comes back as failed, and never goes out again by itself
26. **Display after an upload** - The queue does not send `display` with an upload. After the last image of a batch, it calls `POST /api/tv/artwork/current` for the last image that arrived. So an error of the display never sends a picture again
27. **Stored choices** - Use `useStored(key, choices)` for a choice that the browser remembers. The first choice is the default. The sort orders are in `utils/sort.js`
28. **Slow image folder** - Never read the image folder in an `async` handler: one slow file stops all requests, also the health check. Use a handler without `async`, or `asyncio.to_thread()`
29. **Place in a list** - `ImageGrid.vue` keeps the scroll position if a new list has the same objects in the same order (`isSameList`). Keep the object of each picture when you load a list again, as `TVPanel.vue` does

## Screenshots of the README

This repo is public. Never take the pictures from the live app: it shows the real TV and private photos. Start a second container with its own `DATA_DIR`, public domain images, and a simulated TV (replace the methods of `TVClient` that call the TV, and use an address such as `192.0.2.10`). Install a colour emoji font, or the TV icon is black. Set `install-offer-answered` in `localStorage`, or the installation sheet covers the phone pictures. The museum answers 403 after some searches, so take its pictures first. If a screen changes, take its picture again.

## Common Tasks

### Adding a new API endpoint
1. Add route in appropriate file under `src/api/`
2. Router is already mounted in `main.py`

### Adding a new Vue component
1. Create in `src/frontend/src/components/`
2. Import and use in parent component
3. Add the file to exactly one row of the registry in `mockups/README.md`

### Adding a museum
1. Make a class in `src/services/museums/` and add it to `MUSEUMS`
2. Add its name and its start filters to `MUSEUMS` in `src/frontend/src/utils/museums.js`. If it has a new filter, add the control to `MuseumsPanel.vue`
3. Record an answer for `tests/fixtures/museums.json`. The tests must not use the network

### Modifying TV communication
1. All TV logic in `src/services/tv_client.py`
2. Uses `samsung-tv-ws-api` library

### Modifying image processing
1. Core logic in `src/services/image_processor.py`
2. Functions: `process_for_tv()`, `generate_preview()`, `_crop_image()`, `_add_matte()`, `_reframe_image()`
3. Make the same change in `src/frontend/src/utils/geometry.js`

## Docker Volumes

- `/images` - Mount your image collection (read-only)
- `/thumbnails` - Thumbnail cache
- `/app/data` - Settings, TV token, upload names, collections, photos from the phone. Keep it

## Notes

- Network-local only, no authentication (trusted network assumption)
- TV must be powered on (not deep standby) for discovery
- Supports JPEG, PNG image formats
- Museum images are public domain or CC0. The server does not show others
- Tested with Samsung Frame TVs (Art Mode required)
