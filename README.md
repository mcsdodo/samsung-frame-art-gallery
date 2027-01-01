# Samsung Frame Art Gallery

A self-hosted web application for managing artwork on Samsung Frame TVs. Browse your local image collection or discover public domain masterpieces from the Metropolitan Museum of Art, then upload them to your TV with customizable framing options.

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Vue](https://img.shields.io/badge/vue-3.4+-green.svg)

## Features

### Image Sources
- **Local Images** - Browse your personal image collection with folder navigation and smart thumbnails
- **Met Museum Collection** - Discover and upload public domain artwork from The Metropolitan Museum of Art's open collection (400,000+ works)

### TV Integration
- **Auto TV Discovery** - Automatically finds Samsung Frame TVs on your network, also from a Docker bridge network
- **Upload Queue** - Send many images and continue to browse. The queue shows the progress, and it has a "Retry" for each image that failed
- **Art Management** - View, display, and delete artwork on your TV
- **Names and Marks** - The TV list shows the name of each picture that the app sent, and the source pictures show "On TV"
- **Sort and Hide** - Sort the local images and the TV artwork, and hide the local images that are already on the TV
- **Live Preview** - See exactly how your images will look before uploading

### Image Processing
- **Smart Cropping** - Remove unwanted edges from images (0-50%)
- **Auto Matte** - Automatically add museum-style matting to fit the 16:9 frame
- **Re-framing Mode** - Fill the entire frame with adjustable positioning for single images

### User Experience
- **Responsive Design** - Split-panel desktop layout, and a phone layout with a bottom navigation
- **Installable on a Phone** - Home screen icon, full screen, and the Back button
- **Photos from the Phone** - Add photos from the phone and send them to the TV
- **Infinite Scroll** - Seamless browsing through large collections
- **Masonry Layout** - Beautiful variable-height image grid
- **Docker-Ready** - Simple one-command deployment

## Screenshots

### Local Images with Masonry Layout
Browse your image collection with a beautiful masonry grid and TV artwork panel.

![Local Images](screenshots/01-local-images.png)

### Met Museum Collection Search
Search and browse public domain artwork from The Metropolitan Museum of Art.

![Met Museum Search](screenshots/02-met-museum.png)

### Preview with Crop & Matte
See how your images will look with cropping and automatic matting before upload.

![Preview Modal](screenshots/03-preview-modal.png)

### Re-framing Mode
Fill the entire frame with draggable positioning for single images.

![Re-framing Preview](screenshots/04-reframe-preview.png)

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Samsung Frame TV (or any Samsung TV with Art Mode) on the same network
- A folder of images (optional - you can also use the Met Museum collection)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/samsung-frame-art-gallery.git
   cd samsung-frame-art-gallery
   ```

2. **Configure your images path** (optional)

   Create a `.env` file or edit `docker-compose.yml`:
   ```bash
   # Option A: Using .env file
   echo "IMAGES_DIR=/path/to/your/images" > .env

   # Option B: Edit docker-compose.yml volumes directly
   ```

3. **Start the application**
   ```bash
   docker-compose up -d
   ```

4. **Open the web UI**

   Navigate to `http://localhost:8080`

5. **Connect to your TV**

   Click the TV status indicator in the header to discover and select your Samsung TV.

   A newer TV shows a question at the first connection. Press "Allow" on the TV. The app then stores a token in the data folder.

### Container Image

GitHub Actions builds the image `ghcr.io/mcsdodo/samsung-frame-art-gallery` and runs the tests. To use it in `docker-compose.yml`, replace `build:` with `image:`.

| Tag | Content |
|-----|---------|
| `main` | The newest commit on `master` |
| `main-<short sha>` | One commit on `master` |
| `vX.Y.Z` | A release |
| `latest` | The newest release |

The image has a health check. It calls `GET /api/health`, which does not call the TV.

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `IMAGES_DIR` | `./images` | Path to your local image collection |
| `TV_IP` | - | Default TV. A TV that you select in the app replaces it. |
| `DEFAULT_CROP_PERCENT` | `5` | Default edge crop percentage |
| `DEFAULT_MATTE_PERCENT` | `10` | Default matte size percentage |

If you run the app without Docker, `DATA_DIR` sets the data folder (default `/app/data`), `IMAGES_DIR` the image folder (default `/images`), and `THUMBNAILS_DIR` the thumbnail cache (default `/thumbnails`).

### Data Folder

Mount `/app/data` on a folder that the container can write to, and keep this folder. It holds:

- `tv_settings.json` - the selected TV
- `tv_token_<ip>` - the key that the TV gives after "Allow". Keep it private.
- `tv_uploads.json` - the names of the uploaded pictures, and the last known list of the TV
- `collections.json` - your collections
- `From phone/` - the photos from the phone

Give the TV a fixed IP address. The token, the names and the marks belong to this address.

### Docker Compose

```yaml
services:
  app:
    build:
      context: .
      dockerfile: docker/Dockerfile
    ports:
      - "8080:8080"
    volumes:
      - /path/to/your/images:/images:ro    # Your image collection
      - ./data/thumbnails:/thumbnails      # Thumbnail cache
      - ./data:/app/data                   # Settings, collections, photos from the phone
    environment:
      - TV_IP=${TV_IP:-}
      - DEFAULT_CROP_PERCENT=${DEFAULT_CROP_PERCENT:-5}
      - DEFAULT_MATTE_PERCENT=${DEFAULT_MATTE_PERCENT:-10}
    restart: unless-stopped
```

## Usage

### Local Images Tab

1. Browse your image collection using folder navigation
2. Select one or more images by clicking on them
3. Adjust crop and matte percentages, or enable "Re-framing" mode
4. Click "Preview" to see how images will look on the TV
5. Click "Upload" or "Upload & Display"

"Hide on TV" hides the images that are already on the TV. The list next to it sorts by the newest file, the oldest file, or the name. The browser remembers both.

On a phone, tap "+ From phone" to add JPEG or PNG photos (at most 50 MB for each photo). They go to the folder "From phone". The crop, matte and "Re-framing" controls are in the preview.

### Upload Queue

All uploads go into one queue, one image at a time. The progress shows at the bottom of the TV panel, or above the navigation on a phone.

- If the server is sure that the picture is not on the TV, the app tries again by itself, up to two times.
- If the TV did not confirm an image, the app does not try again by itself. The image can be on the TV. Refresh the TV list before you click "Retry".
- "Cancel queued" removes the images that wait. The image in progress continues.
- "Upload & Display" shows the last image that arrived.
- The browser stores the queue for 24 hours. If the page closes or reloads, open the app again in the same browser: the images that wait continue.
- The app does not send the image that was in transfer at that time again by itself, because it can be on the TV. It shows as failed, with "Retry".
- If the app is open in two tabs, only one of them sends a queue. This is safest with HTTPS or on `localhost`, where the browser has locks. With plain HTTP, the tabs ask each other, so a stored queue starts after about one second.

### Met Museum Tab

1. Browse highlighted works or filter by medium (Paintings, Drawings, etc.)
2. Use search to find specific artworks. A search starts with all media and without the "Highlights" filter.
3. Select works and preview/upload just like local images
4. All Met Museum images are public domain - free to use

### TV Panel

1. View all artwork currently stored on your TV
2. Select one picture and click "Display" to show it
3. Delete artwork you no longer want
4. Sort the artwork by "Newest first" or "Oldest first"

### Names for Older Pictures

The app has no name and no "On TV" mark for pictures that an older version sent. A script compares the thumbnails of these pictures with your local images:

```bash
docker-compose exec app python -m src.backfill_uploads          # only shows the matches
docker-compose exec app python -m src.backfill_uploads --apply  # stores them
```

Do not upload pictures while it runs with `--apply`.

### Install on a Phone

- **Android:** tap "Install" in the offer on the first visit. Chrome offers the installation only on an HTTPS address, so put the app behind a reverse proxy with a certificate.
- **iPhone:** tap the Share button of the browser, then "Add to Home Screen", then "Add".

To see the offer again, tap the TV button in the header, then "Install app".

## Development

### Local Setup

**Backend:**
```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt

# Run with hot reload
uvicorn src.main:app --reload --host 0.0.0.0 --port 8080
```

**Frontend:**
```bash
cd src/frontend
npm install
npm run dev
```

**Tests:**
```bash
python -m unittest discover tests        # from the repo root
cd src/frontend && npm test              # needs Node 21 or newer
```

### Project Structure

```
samsung-frame-art-gallery/
├── src/
│   ├── main.py                 # FastAPI application entry point
│   ├── backfill_uploads.py     # Finds the source of older pictures on the TV
│   ├── api/
│   │   ├── images.py           # Local image endpoints
│   │   ├── tv.py               # TV control & upload endpoints
│   │   ├── met.py              # Met Museum API endpoints
│   │   └── collections.py      # Collection endpoints
│   ├── services/
│   │   ├── tv_client.py        # Samsung TV WebSocket client
│   │   ├── tv_discovery.py     # TV search: multicast, and each address of the home network
│   │   ├── tv_settings.py      # Persistent TV selection
│   │   ├── tv_uploads.py       # Names and "On TV" marks of the uploaded pictures
│   │   ├── data_store.py       # The writable data folder
│   │   ├── local_images.py     # Image folder, and the photos from the phone
│   │   ├── collections.py      # Persistent collections
│   │   ├── met_client.py       # Met Museum API client
│   │   ├── image_processor.py  # Crop, matte, reframe processing
│   │   ├── thumbnails.py       # Local image thumbnails
│   │   └── preview_cache.py    # Preview generation cache
│   └── frontend/               # Vue 3 + Vite SPA
│       ├── public/             # Web app manifest and icons
│       ├── src/
│       │   ├── composables/    # Back button, screen size, selection, installation
│       │   ├── stores/         # Upload queue
│       │   ├── utils/          # Pure logic with unit tests
│       │   ├── views/
│       │   │   ├── LocalPanel.vue
│       │   │   ├── MetPanel.vue
│       │   │   ├── CollectionsPanel.vue
│       │   │   └── TVPanel.vue
│       │   └── components/
│       └── package.json
├── docker/
│   └── Dockerfile              # Multi-stage build
├── .github/workflows/build.yml # Tests, image build and publish
├── docker-compose.yml
└── requirements.txt
```

### Tech Stack

- **Backend:** FastAPI, Python 3.11+, Pillow
- **Frontend:** Vue 3.4, Vite 5
- **TV Communication:** [samsungframetv](https://pypi.org/project/samsungframetv/), the PyPI package of [samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api)
- **External APIs:** [Met Museum Collection API](https://metmuseum.github.io/)
- **Infrastructure:** Docker, Docker Compose

## API Reference

### Local Images

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/images` | List images (optional `?folder=` filter) |
| GET | `/api/images/folders` | List available folders |
| POST | `/api/images/phone` | Add photos from the phone (multipart field `files`) |
| GET | `/api/images/{path}/thumbnail` | Get image thumbnail |
| GET | `/api/images/{path}/full` | Get full image |

### Met Museum

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/met/departments` | List museum departments |
| GET | `/api/met/highlights` | Get highlighted artworks |
| GET | `/api/met/search?q=` | Search artworks |
| GET | `/api/met/object/{id}` | Get artwork details |
| POST | `/api/met/preview` | Generate processed preview |
| POST | `/api/met/upload` | Upload artwork to TV |

### TV Control

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/tv/discover` | Scan for Samsung TVs |
| GET | `/api/tv/status` | Get TV connection status |
| GET | `/api/tv/settings` | Get saved TV selection |
| POST | `/api/tv/settings` | Save TV selection |
| GET | `/api/tv/artwork` | List artwork on TV |
| GET | `/api/tv/artwork/current` | Get currently displayed artwork |
| POST | `/api/tv/artwork/current` | Display specific artwork |
| DELETE | `/api/tv/artwork/{id}` | Delete artwork from TV |
| POST | `/api/tv/preview` | Generate upload preview |
| POST | `/api/tv/upload` | Upload local images to TV |

### Collections

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET, POST | `/api/collections` | List or create collections |
| GET, PATCH, DELETE | `/api/collections/{id}` | Read, rename or delete a collection |
| GET, POST, DELETE | `/api/collections/{id}/items` | List, add or remove items |
| PUT | `/api/collections/{id}/items/order` | Change the order of the items |

### Health

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | `{"status": "ok"}`, without a call to the TV |

## TV Compatibility

Tested with Samsung Frame TVs. Should work with any Samsung TV that supports Art Mode via WebSocket API.

**Supported TV API versions:**
- v3.x (older Frame models)
- v4.x+ (newer models with SSL)

## Troubleshooting

### TV not discovered

- Ensure your TV is on the same network/subnet as the host
- TV must be powered on (not in deep standby)
- Try manually entering the TV IP address in settings
- The app sends an SSDP multicast (UDP 1900), and it asks each address of the home network on TCP port 8001. Check that your network does not block both.
- Behind a reverse proxy, the app finds the home network from the `X-Forwarded-For` header

### TV refuses the connection

- Open the app, then press "Allow" on the TV within 60 seconds

### Upload fails

- Open the upload progress. Each image that failed shows its reason
- Verify the TV is in Art Mode (not regular TV mode)
- Check that image format is supported (JPEG, PNG)
- Ensure sufficient storage space on TV
- Large images may timeout - try with smaller files first

### Thumbnails not loading

- First load generates thumbnails - allow time for processing
- Check that images volume is mounted correctly
- Verify read permissions on the images directory

### Met Museum images not loading

- The Met API may be slow for large searches
- Some artworks don't have high-resolution images available
- Network connectivity to `collectionapi.metmuseum.org` required

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [ryankaz](https://github.com/ryankaz) - the move to the new Met Museum search, with its tests ([#4](https://github.com/mcsdodo/samsung-frame-art-gallery/pull/4))
- [siddharthjaswal](https://github.com/siddharthjaswal) - the upload queue, the sort order, "Hide on TV", the script for older pictures, and the TV library from PyPI ([#5](https://github.com/mcsdodo/samsung-frame-art-gallery/pull/5))
- [samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api) - Samsung TV WebSocket API library
- [The Metropolitan Museum of Art Collection API](https://metmuseum.github.io/) - Public domain artwork access
- Samsung for creating the Frame TV with Art Mode
