# Samsung Frame Art Gallery

A self-hosted web application for managing artwork on Samsung Frame TVs. Browse your local image collection or discover public domain masterpieces from The Metropolitan Museum of Art, the Cleveland Museum of Art and Wikimedia Commons, then upload them to your TV and choose the part that fills the 16:9 screen.

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Vue](https://img.shields.io/badge/vue-3.4+-green.svg)

## Features

### Image Sources
- **Local Images** - Browse your personal image collection with folder navigation and smart thumbnails
- **Museums** - Discover and upload public domain artwork from The Metropolitan Museum of Art (400,000+ works), the Cleveland Museum of Art and Wikimedia Commons
- **Collections** - Put local images and museum works together in named collections, and upload them as one group

### TV Integration
- **Auto TV Discovery** - Automatically finds Samsung Frame TVs on your network, also from a Docker bridge network
- **Upload Queue** - Send many images and continue to browse. The queue shows the progress, and it has a "Retry" for each image that failed
- **Art Management** - View, display, and delete artwork on your TV
- **Slideshow** - Start the slideshow of the TV, and set its interval and the shuffle mode
- **Names and Marks** - The TV list shows the name of each picture that the app sent, and the source pictures show "On TV"
- **Sort and Hide** - Sort the local images and the TV artwork, and hide the local images that are already on the TV

### Editor
- **Live** - The editor shows the picture as the TV will show it. Each move shows at once
- **Move and Zoom** - Drag and pinch on a phone, or use the mouse, the wheel and the keys
- **Three Buttons** - "Fill screen", "Whole picture" and "With border", for one picture or for all
- **Memory** - The browser remembers the part of each picture
- **4K** - The TV gets a JPEG with up to 3840 x 2160 pixels, and the app never enlarges a picture

### User Experience
- **Responsive Design** - Split-panel desktop layout, and a phone layout with a bottom navigation
- **Installable on a Phone** - Home screen icon, full screen, and the Back button
- **Photos from the Phone** - Add photos from the phone and send them to the TV
- **Infinite Scroll** - Seamless browsing through large collections
- **Masonry Layout** - Beautiful variable-height image grid
- **Docker-Ready** - Simple one-command deployment

## Screenshots

The screenshots show public domain works from The Metropolitan Museum of Art on a simulated TV.

### Phone

| Local images | Selection | Editor |
|:---:|:---:|:---:|
| <img src="screenshots/phone-01-local.jpg" width="260" alt="Local images on a phone, with the navigation at the bottom"> | <img src="screenshots/phone-02-selection.jpg" width="260" alt="Two selected images on a phone, with the upload buttons at the bottom"> | <img src="screenshots/phone-03-editor.jpg" width="260" alt="Editor on a phone: the picture in the frame of the TV, three buttons and the zoom"> |

| Museums | Collections | TV artwork |
|:---:|:---:|:---:|
| <img src="screenshots/phone-04-met.jpg" width="260" alt="Paintings of a museum on a phone"> | <img src="screenshots/phone-05-collections.jpg" width="260" alt="List of the collections on a phone"> | <img src="screenshots/phone-06-tv.jpg" width="260" alt="Artwork on the TV, with the slideshow controls, on a phone"> |

### Local Images and TV Artwork
Browse your images next to the artwork on the TV. "On TV" marks the images that are already there.

![Local images and TV artwork](screenshots/01-local-images.jpg)

### Museum Search
Search and browse public domain artwork from three museums. The picture shows The Metropolitan Museum of Art.

![Museum search](screenshots/02-met-museum.jpg)

### Collections
Keep local images and museum works together.

![Collections](screenshots/05-collections.jpg)

### Upload Queue
Continue to browse while the app uploads. An image that failed shows its reason and a "Retry" button.

![Upload queue](screenshots/06-upload-queue.jpg)

### Editor
The blue frame is the TV. A portrait starts with a white border, and a landscape fills the screen.

![Editor with a portrait and its white border](screenshots/03-editor.jpg)

Move and zoom the picture to choose the visible part.

![Editor with a moved picture that fills the screen](screenshots/04-editor-move.jpg)

## Quick Start

### Prerequisites

- Docker and Docker Compose
- Samsung Frame TV (or any Samsung TV with Art Mode) on the same network
- A folder of images (optional - you can also use the museums)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/mcsdodo/samsung-frame-art-gallery.git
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
| `DEFAULT_MATTE_PERCENT` | `10` | White border of "With border", in percent of the longer side (at most 30) |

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
      - DEFAULT_MATTE_PERCENT=${DEFAULT_MATTE_PERCENT:-10}
    restart: unless-stopped
```

## Usage

### Local Images Tab

1. Browse your image collection using folder navigation
2. Select one or more images: click the checkbox, or hold your finger on the image. After that, a click on other images selects them too. If nothing is selected, a click opens the image
3. Click "Edit" if you want to choose the visible part (see below)
4. Click "Upload" or "Upload & Display"

"Hide on TV" hides the images that are already on the TV. The list next to it sorts by the newest file, the oldest file, or the name. The browser remembers both.

On a phone, tap "+ From phone" to add JPEG or PNG photos (at most 50 MB for each photo). They go to the folder "From phone".

### Editor

"Edit" opens the editor for the selected pictures, in all three tabs. The blue frame is the TV.

- Drag to move the picture. Pinch, turn the mouse wheel, or use the slider to zoom. A double tap changes between "Fill screen" and "Whole picture".
- "Fill screen" has no white. "Whole picture" shows all of the picture. "With border" adds a white border.
- With more than one picture, "Next" goes to the next one. The long button uses "Fill screen", "Whole picture" or "With border" for all of them.
- On a PC, the arrow keys move the picture, and + and - zoom.
- "Done" closes the editor and keeps the result. The browser remembers it for 500 pictures, and a small blue mark shows these pictures in the list.
- Without an edit, a landscape or square picture fills the screen, and a portrait gets a white border.
- "Low resolution" shows if the visible part has fewer than 1920 pixels in width. You can still upload it. The Met gives no size, so its pictures show this only in the upload queue.

### Upload Queue

All uploads go into one queue, one image at a time. The progress shows at the bottom of the TV panel, or above the navigation on a phone.

- If the server is sure that the picture is not on the TV, the app tries again by itself, up to two times.
- If the TV did not confirm an image, the app does not try again by itself. The image can be on the TV. Refresh the TV list before you click "Retry".
- "Cancel queued" removes the images that wait. The image in progress continues.
- "Upload & Display" shows the last image that arrived.
- The browser stores the queue for 24 hours. If the page closes or reloads, open the app again in the same browser: the images that wait continue.
- The app does not send the image that was in transfer at that time again by itself, because it can be on the TV. It shows as failed, with "Retry".
- If the app is open in two tabs, only one of them sends a queue. This is safest with HTTPS or on `localhost`, where the browser has locks. With plain HTTP, the tabs ask each other, so a stored queue starts after about one second.

### Museums Tab

1. Select the museum in the first list. The browser remembers it.

   | Museum | Start page | Filters |
   |--------|------------|---------|
   | The Met | Highlighted paintings | Medium, department, highlights |
   | Cleveland | Highlighted paintings | Type, highlights |
   | Wikimedia Commons | Famous paintings | - |

2. Use search to find specific artworks. A search starts without the "Highlights" filter, and with all media or types. If you change the museum, the app keeps the search text and clears the selection.
3. Select works, then edit and upload them like local images
4. All images are in the public domain or have the CC0 license - free to use

### Collections Tab

1. Select images on the Local Images tab or the Museums tab, then click "+ Collection"
2. Select a collection, or create a new one
3. Open the Collections tab to edit the images and to upload them to the TV

You can rename or delete a collection, and remove images from it. This does not delete the image files or the pictures on the TV.

On a phone, tap the name of the collection to change to another collection. To rename or delete a collection, tap "..." in that list.

### TV Panel

1. View all artwork currently stored on your TV
2. Select one picture and click "Display" to show it
3. Delete artwork you no longer want
4. Sort the artwork by "Newest first" or "Oldest first"
5. Select "Slideshow" to start the slideshow of the TV. Then set the interval (5 to 60 minutes) and "Shuffle"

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

<img src="screenshots/phone-07-install.jpg" width="260" alt="The installation steps on an iPhone">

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
│   │   ├── museums.py          # Museum endpoints
│   │   └── collections.py      # Collection endpoints
│   ├── services/
│   │   ├── tv_client.py        # Samsung TV WebSocket client
│   │   ├── tv_discovery.py     # TV search: multicast, and each address of the home network
│   │   ├── tv_settings.py      # Persistent TV selection
│   │   ├── tv_thumbnail_cache.py # Thumbnails of the TV artwork
│   │   ├── tv_uploads.py       # Names and "On TV" marks of the uploaded pictures
│   │   ├── data_store.py       # The writable data folder
│   │   ├── local_images.py     # Image folder, and the photos from the phone
│   │   ├── collections.py      # Persistent collections
│   │   ├── museums/            # The Met, Cleveland and Wikimedia Commons
│   │   ├── image_processor.py  # The 16:9 cutout of a picture, as a JPEG for the TV
│   │   └── thumbnails.py       # Local image thumbnails
│   └── frontend/               # Vue 3 + Vite SPA
│       ├── public/             # Web app manifest and icons
│       ├── src/
│       │   ├── composables/    # Back button, screen size, selection, installation
│       │   ├── stores/         # Upload queue, and the cutouts of the pictures
│       │   ├── utils/          # Pure logic with unit tests
│       │   ├── views/
│       │   │   ├── LocalPanel.vue
│       │   │   ├── MuseumsPanel.vue
│       │   │   ├── CollectionsPanel.vue
│       │   │   └── TVPanel.vue
│       │   └── components/
│       └── package.json
├── docker/
│   └── Dockerfile              # Multi-stage build
├── .github/workflows/build.yml # Tests, image build and publish
├── mockups/                    # UI mockups: one HTML file per panel
├── screenshots/                # Pictures of this README
├── scripts/                    # Mockup tools
├── tests/                      # Backend tests
├── docker-compose.yml
└── requirements.txt
```

### Tech Stack

- **Backend:** FastAPI, Python 3.11+, Pillow
- **Frontend:** Vue 3.4, Vite 5
- **TV Communication:** [samsungframetv](https://pypi.org/project/samsungframetv/), the PyPI package of [samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api)
- **External APIs:** [Met Museum Collection API](https://metmuseum.github.io/), [Cleveland Museum of Art Open Access API](https://openaccess-api.clevelandart.org/), [Wikimedia Commons API](https://commons.wikimedia.org/w/api.php)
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

### Museums

`{source}` is `met`, `cleveland` or `commons`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/museums/{source}/departments` | List departments (only The Met) |
| GET | `/api/museums/{source}/search` | Search artworks (`q`, `page`, `page_size`). The Met: `department_id`, `medium`, `highlights`. Cleveland: `type`, `highlights` |
| POST | `/api/museums/{source}/upload` | Upload artwork to TV |

### TV Control

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/tv/discover` | Scan for Samsung TVs |
| GET | `/api/tv/status` | Get TV connection status |
| GET | `/api/tv/settings` | Get saved TV selection |
| POST | `/api/tv/settings` | Save TV selection |
| GET | `/api/tv/artwork` | List artwork on TV |
| GET | `/api/tv/artwork/{id}/thumbnail` | Get the thumbnail of an artwork on the TV |
| GET | `/api/tv/artwork/current` | Get currently displayed artwork |
| POST | `/api/tv/artwork/current` | Display specific artwork |
| DELETE | `/api/tv/artwork/{id}` | Delete artwork from TV |
| POST | `/api/tv/upload` | Upload local images to TV |
| GET, POST | `/api/tv/slideshow` | Read or change the slideshow |
| GET | `/api/tv/config` | Default border |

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

### Museum images not loading

- A museum can limit the number of requests for some minutes. Wait, then click "Try again", or use another museum
- The search of Wikimedia Commons is often too busy. Its start page does not use the search
- Some artworks don't have high-resolution images available
- The server needs access to `collectionapi.metmuseum.org`, `openaccess-api.clevelandart.org` and `commons.wikimedia.org`. The server and the browser also need access to the image servers of the museums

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
- [The Metropolitan Museum of Art](https://metmuseum.github.io/), the [Cleveland Museum of Art](https://www.clevelandart.org/open-access) and [Wikimedia Commons](https://commons.wikimedia.org/) - Public domain artwork access
- Samsung for creating the Frame TV with Art Mode
