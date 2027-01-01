# 22 - One live editor

Status: Done

The user asked to re-think the complete editing: more usable and fast, full-screen pictures on the TV, a live 16:9 cutout that the user moves around the picture, in all places (Local, Museums, Collections), on phone and PC. It replaces Crop, Matte, "Re-framing", the phone preview and the PC preview dialog. The colours and the style of controls stay.

## Design

Frames 4, 5, 6 and 11 of [mockups/local.html](../mockups/local.html), frame 4 of [mockups/met.html](../mockups/met.html) and frame 7 of [mockups/collections.html](../mockups/collections.html). They show the built state. The user asked for the change, but did not see the frames before the code.

## The model: one cutout

`cutout = { x, y, w }`: the left and top edge and the width of the 16:9 TV frame, as a fraction of the upright picture. `x` and `w` are parts of the picture width, `y` of the picture height. The height of the cutout in pixels is `w * width * 9 / 16`. The cutout can be larger than the picture or go past its edge: the empty part is white.

- **Fill screen**: the largest cutout inside the picture, in the centre.
- **Whole picture**: the smallest cutout that holds the whole picture, in the centre.
- **With border**: the whole picture with a white border of `DEFAULT_MATTE_PERCENT` (10) of its longer side on each side, as today.
- **Start**: landscape and square pictures start with "Fill screen", portraits with "With border". The server uses the same rule if it gets no cutout.
- Smallest cutout: a quarter of the width of "Fill screen". Largest: a border of 30%. Both belong to the picture, so the server knows them only after the download. It then changes a wrong width to the limit, and keeps the centre. So a rounding difference never stops an upload.
- The numbers are exact fractions, without a rounding to pixels. `tests/fixtures/cutouts.json` has the correct results for many pictures. The backend and the frontend tests use it.
- No thin white lines: the browser can know the size of a picture only from its thumbnail, which has rounded sides. If the white part at an edge is not more than 0.5% of the frame (19 of 3840 pixels), the server stretches the picture to the edge. The editor draws it in the same way.

## The editor

- Opens with "Edit" (in place of "Preview") for the selected pictures. Full screen on the phone, a large dialog on a PC. Opens at once: with the picture that the grid already has, and then with a larger one. A museum picture stays the one of the grid (about 1000 px).
- Shows the whole picture with the 16:9 cutout on it. The part outside is dark, and inside it looks exactly like the TV, also the white border.
- **Move**: drag with a finger or the mouse, in all directions. **Zoom**: pinch, mouse wheel, and a slider. Zoom keeps the point under the fingers or the mouse. A direction that shows white keeps its balance in its place: a picture in the centre stays there. Arrow keys move, + and - zoom. Double tap or double click changes between "Fill screen" and "Whole picture".
- No white line by accident: in each direction the picture covers the frame, or all of it is in the frame. Past this limit the picture follows the finger only a little, and then it goes back. The centre snaps lightly in a drag, and the zoom snaps to the size of a button.
- The frame on the screen keeps its size and place, and the picture moves under it, like the crop tool of a phone. So the cutout is always as large as the screen allows.
- Three buttons: "Fill screen", "Whole picture", "With border". The active one shows.
- Several pictures: a strip with thumbnails, and a swipe-free "Next". Each picture has its own cutout. "Use for all" applies the chosen button (not the exact place) to all, and names it: `"Fill screen" for all 3`. It is off while the cutout is not the one of a button. Museum pictures without a size (The Met) must load first. In this time the button says `Loading the pictures...`, and the upload buttons are off. A picture that the user changes in this time keeps its own cutout. If no picture comes for 10 seconds, the wait stops, and a message says how many pictures did not get the button.
- A hint "Low resolution" shows if the cutout has fewer than 1920 pixels in width (the TV must enlarge it more than two times). It never blocks the upload. The blocking dialog "Low Resolution Warning" goes away.
- "Upload (n)" and "Upload & Display" are in the editor. Two taps without the editor still work, with the start cutout.
- The browser remembers the cutout of each picture (key: source and path or id, at most 500 entries; until the page closes there is no limit). So the next edit, and an upload without the editor, use it. A small mark on the picture in the grid shows an own cutout.
- The crop and matte fields leave the action bars.

## Touch on the phone (most important: the user works mainly on a phone)

- One finger moves, two fingers zoom and move together. A change from two fingers to one does not make the picture jump.
- The browser must not take the gesture: no page zoom, no scroll, no pull-to-refresh, no text or image selection, no long-press menu. This needs `touch-action: none`, and on an iPhone also a stop of the `gesturestart` and `touchmove` defaults of Safari.
- A drag that starts near the left or right edge can be the Back gesture of the phone. Keep a margin there (24 px next to the frame), and a Back by accident must not lose the cutout.
- The finger must not hide the frame edge that matters: the picture is large, and the controls are below it, in reach of the thumb.
- Buttons and the slider are at least 44 px high, and the slider moves without a scroll of the page.
- A notification or a call in the middle of a gesture (`pointercancel`) leaves the picture where it is.
- Test all of this with real touch input through the DevTools protocol, with one and two fingers.

## Decisions of the frontend

The code: (`PictureEditor.vue`, `utils/cutout.js`, `stores/cutouts.js`).

- The server accepts more places than the editor: also a cutout that is only partly on the picture.
- The keys work also if no element of the editor has the focus, for example after a button goes off.
- The arrow keys move the picture, like the finger. Shift makes larger steps. Page Up and Page Down change the picture. Escape closes the editor.
- "Done", Back and Escape keep the cutout. There is no "Cancel": the button of the start cutout is one tap away. The start cutout is not an own cutout: the browser does not store it, and sends `null`. One exception: a small picture that is exactly square, from a museum that gives no size. The original can be a little higher than wide, and then the server starts with another button. So the editor stores and sends each cutout that it showed for such a picture. The grid then shows the mark.
- A museum that gives no size (The Met): the ratio comes from the small picture, and there is no hint "Low resolution" in the editor. The row of the upload shows `low_res` of the answer for all pictures.
- A large zoom of a museum picture looks soft in the editor. The TV gets the full picture.
- A phone in landscape and a PC have the controls at the right, so the frame is larger.
- The frame is on whole pixels, and its width is a multiple of 16. If not, the browser rounds the frame and the picture to different pixels. Then a white line shows that the TV does not have.

## Speed (each one is a test or a measurement)

- The editor answers a drag in the same frame: only CSS transforms, no server call, no layout in the loop.
- No server call for a preview. `/preview` endpoints, `preview_cache.py` and the dialog are removed.
- No loading of a full-size picture in the browser before an upload (today the Met upload does this to learn the size).
- The server makes one 4K JPEG: `resize` with `box`, `reducing_gap`, quality 95, no colour subsampling, and the reduced JPEG decode if the source is much larger. Measured on the home server with a 14 MP picture: PNG 13.2 s and 14.5 MB, JPEG 0.63 s and 3.2 MB. Goal: less than 1.5 s for a 36 MP JPEG.
- Checked on 2027-01-01 with the real server, a simulated TV and the built app: the JPEG of the TV has the same content and the same edges as the picture in the editor, for Local, Museums and Collections, with mouse and touch input. The largest shift was 3 of 1280 pixels, in a large zoom of a narrow picture.
- It never enlarges: a cutout of 2000 px gives an image of 2000 x 1125. The width is a multiple of 16, rounded down, so that the image is always exactly 16:9.
- At most two pictures are in work at the same time, for all devices together. The others wait, and the rest of the app continues to answer.
- Measured on the development computer (not on the TV server), with pictures with much detail and Pillow 12.3. Time and largest memory of the process, for "Fill screen":

| Picture | Before (PNG) | Now (JPEG) |
|---------|--------------|------------|
| 14 MP | 3.7 s, 127 MB, 18.6 MB file | 0.4 s, 144 MB, 5.3 MB file |
| 36 MP | 9.6 s, 303 MB, 47.8 MB file | 0.7 s, 258 MB, 6.3 MB file |
| 100 MP | 22.9 s, 824 MB, 119.4 MB file | 0.7 s, 225 MB, 7.1 MB file |

- A PNG has no reduced decode: 36 MP needs 1.7 s and 312 MB.
- The server refuses a picture with more than 178 million pixels, as before (the limit of Pillow).
- Colours: convert an embedded profile that is not sRGB to sRGB, also a grey profile in a grey picture with 16 bits or with transparency. Keep EXIF orientation and transparent PNG (white). The thumbnails get the same colours, so that the editor shows the colours of the TV. So the app makes all thumbnails again once after the update.
- A portrait of Wikimedia Commons keeps its 3840 pixels in width. The server does not make it smaller before the cutout.

## API contract

- `POST /api/tv/upload`: `{"items": [{"path": "...", "cutout": {"x","y","w"} | null}], "display": false}`.
- `POST /api/museums/{source}/upload`: `{"items": [{"object_id": 1, "cutout": {...} | null}], "display": false}`.
- The answer stays as it is, with `low_res: bool` for each item that worked.
- The old bodies (`paths`, `object_ids`, `crop_percent`, ...) still work for a stored queue of up to 24 hours: the start cutout applies, except `reframe_enabled` with its offsets, which becomes a "Fill screen" cutout at that place.
- Wrong numbers give 422: not a number, NaN, Infinity, `w` not in 0.001 to 200, `x` or `y` not in -100 to 100. The limits are wide because "With border" of a scroll of 1:10 already has `x` = -10.2. A body without `items` and without the old list, or with both, gives 422 too.
- A cutout that does not touch the picture is an error of this item (`success: false`, `retry: false`).
- `GET /api/tv/config`: `{"default_matte_percent": 10}`. `DEFAULT_CROP_PERCENT` goes away.
- The upload to the TV library uses `file_type="jpg"`.
