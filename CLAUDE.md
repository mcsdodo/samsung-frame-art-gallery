# Samsung Frame Art Gallery - Development Guide

## Project Overview

Web application for managing artwork on Samsung Frame TVs. Features local image browsing, Met Museum public domain artwork integration, and image processing (crop, matte, re-framing). FastAPI backend + Vue 3 frontend, deployed via Docker.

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
│   ├── api/
│   │   ├── images.py           # /api/images/* endpoints
│   │   ├── tv.py               # /api/tv/* endpoints
│   │   └── met.py              # /api/met/* endpoints (Met Museum)
│   ├── services/
│   │   ├── tv_client.py        # Samsung TV WebSocket client (singleton)
│   │   ├── tv_discovery.py     # SSDP-based TV discovery
│   │   ├── tv_settings.py      # Persistent TV selection (JSON in /app/data)
│   │   ├── tv_thumbnail_cache.py
│   │   ├── met_client.py       # Met Museum Collection API client
│   │   ├── image_processor.py  # Crop, matte, reframe processing
│   │   ├── preview_cache.py    # Preview generation caching
│   │   └── thumbnails.py       # Local image thumbnail generation
│   └── frontend/               # Vue 3 SPA
│       ├── src/
│       │   ├── App.vue         # Root component
│       │   ├── components/     # Reusable UI components
│       │   └── views/          # Page-level components (LocalPanel, MetPanel, TVPanel)
│       └── package.json
├── docker/
│   └── Dockerfile              # Multi-stage build
├── docker-compose.yml
├── requirements.txt
├── mockups/                    # UI mockups: one HTML file per panel, and the registry
├── scripts/                    # Mockup canvas generator and drift check
└── _tasks/                     # Design docs, plans, implementation notes
```

## Tech Stack

- **Backend:** FastAPI 0.109+, Python 3.11, Pillow, httpx, uvicorn
- **Frontend:** Vue 3.4, Vite 5
- **TV API:** samsung-tv-ws-api (WebSocket-based), module `samsungframetv`, pinned to a commit in `requirements.txt`
- **External API:** Met Museum Collection API
- **Container:** Docker with multi-stage build

## Key APIs

| Endpoint | Purpose |
|----------|---------|
| `GET /api/images` | List local images |
| `GET /api/images/folders` | List folders |
| `GET /api/images/{path}/thumbnail` | Get thumbnail (supports `?size=` param) |
| `GET /api/tv/discover` | SSDP scan for TVs |
| `GET /api/tv/status` | TV connection status |
| `GET /api/tv/artwork` | List TV artwork |
| `POST /api/tv/upload` | Upload to TV (with crop/matte/reframe) |
| `POST /api/tv/preview` | Generate preview images |
| `GET /api/met/highlights` | Get Met Museum highlights |
| `GET /api/met/search` | Search Met collection |
| `POST /api/met/upload` | Download from Met and upload to TV |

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

# Frontend unit tests
cd src/frontend
npm test

# Frontend build (production)
cd src/frontend
npm run build
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `TV_IP` | - | Pre-configured TV IP address |
| `IMAGES_DIR` | `/images` | Path to mounted images |
| `THUMBNAILS_DIR` | `/thumbnails` | Thumbnail cache directory |
| `DEFAULT_CROP_PERCENT` | `5` | Default edge crop percentage |
| `DEFAULT_MATTE_PERCENT` | `10` | Default matte size percentage |

## Important Implementation Details

1. **TVClient is a singleton** - Access via `get_tv_client()` in `tv_client.py`
2. **MetClient is a singleton** - Access via `get_met_client()` in `met_client.py`
3. **TV API calls use thread pool** - Wrapped in `asyncio.to_thread()` to avoid blocking
4. **Thumbnail caching** - MD5 hash-based filenames, supports variable sizes
5. **Preview caching** - Cache key includes crop/matte/reframe params
6. **API version detection** - Auto-detects TV v3.x vs v4.x+ for thumbnail fetching
7. **Settings persistence** - JSON file in `/app/data/tv_settings.json`
8. **Frontend API calls** - Use `requestJson()` in `src/frontend/src/utils/api.js`: a plain `fetch` does not fail on an HTTP error. The upload endpoints answer 200 with one result per image, so check them with `uploadOutcome()`
9. **Messages** - `App.vue` provides `showToast`, `setTvConnected` and `refreshTvStatus`. Get them with `inject()`
10. **TV library results** - `upload()` returns the content id as text, or `None` if the TV did not confirm. The slideshow status has the minutes in `value` and the type `slideshow` or `shuffleslideshow`. Read the library source before an upgrade: the module had another name before 4.x
11. **Met API** - Search uses `/v1.1/search` with `limit` and `offset` (maximum 10,000 together). The museum retired the `/v1/search` address in October 2026. It answers 403 after many object requests, and its objects have no image size
12. **EXIF orientation** - Open each image with `exif_transpose`. If you change the content of a cached thumbnail or preview, change `CACHE_VERSION` in `thumbnails.py` and the prefix in `preview_cache.py`
13. **MasonryWall must stay mounted** - Hide `ImageGrid` and its grid with `v-show`, not `v-if`. The library throws if it unmounts while it redraws

## Common Tasks

### Adding a new API endpoint
1. Add route in appropriate file under `src/api/`
2. Router is already mounted in `main.py`

### Adding a new Vue component
1. Create in `src/frontend/src/components/`
2. Import and use in parent component

### Modifying TV communication
1. All TV logic in `src/services/tv_client.py`
2. Uses `samsung-tv-ws-api` library

### Modifying image processing
1. Core logic in `src/services/image_processor.py`
2. Functions: `process_for_tv()`, `generate_preview()`, `_crop_image()`, `_add_matte()`, `_reframe_image()`

## Docker Volumes

- `/images` - Mount your image collection (read-only)
- `/thumbnails` - Thumbnail cache
- `/app/data` - TV settings persistence

## Notes

- Network-local only, no authentication (trusted network assumption)
- TV must be powered on (not deep standby) for discovery
- Supports JPEG, PNG image formats
- Met Museum images are public domain (CC0)
- Tested with Samsung Frame TVs (Art Mode required)
