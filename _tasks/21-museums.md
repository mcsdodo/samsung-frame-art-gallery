# 21 - More museums

Status: Done

The tab "The Met" becomes "Museums". The user chooses the source: The Met, Cleveland Museum of Art, or Wikimedia Commons. The user approved this without a mockup review. Rule: do not change the design only to change it. The only new control is the list for the source.

## Behaviour

1. **Names.** Phone navigation and header: "Museums". PC tab: "Museums". The list for the source has "The Met", "Cleveland", "Wikimedia Commons". The browser remembers the choice. The URL keeps it (`museum=cleveland`), and old links with `tab=met` still work.
2. **Each source shows only the filters that it has.**
   - The Met: as today.
   - Cleveland: type (All, Painting, Print, Drawing, Photograph) and Highlights, if the API really filters it.
   - Wikimedia Commons: no filters. Without a search text, show a good start page of famous paintings.
   The rule of task 20 applies: a new search text starts without the default filters.
3. **A change of the source** keeps the search text and searches again. It clears the selection, because one upload has one source. Selected pictures never change their source without a word.
4. **All the rest works the same for each source:** large view, preview with Crop and Matte, low resolution check, upload queue, "On TV" marks, names on the TV page, collections (also mixed), covers, paging.
5. **Errors:** a source that is busy or blocked shows a clear message with "Retry". It does not stop the other sources.
6. **Old data stays valid:** collections and upload records with the type `met`, and a stored upload queue.

## Sources

All ids are integers.

- **Cleveland:** `https://openaccess-api.clevelandart.org/api/artworks/?cc0&has_image=1&q=&type=&highlight=1&skip=&limit=&fields=`, one artwork: `/api/artworks/{id}`. No key.
  - `images.web` (900 px) for the grid, `images.print` (at most 3400 px, a few MB) for the TV. Never use `images.full`: a TIFF of up to 500 MB. Width and height are strings in the answer.
  - `highlight=1` is a real filter: 250 of 42,133 pictures, and 63 of 3,963 paintings. It needs the value: `highlight` alone does nothing.
  - An unknown type, or a `skip` after the end, gives a total of 0 and no error. An unknown name in `fields` gives HTTP 500 with plain text. An unknown id gives 404.
  - A creator can have a `qualifier`, for example "workshop of" or "attributed to". The app shows it before the name.
- **Wikimedia Commons:** MediaWiki API, `generator=search`, namespace 6, `haswbstatement:P6243` (the file shows an artwork), `filemime:image/jpeg`, `filew:>2500`, `prop=imageinfo`. Only public domain and CC0 files: check `LicenseShortName`, because the search cannot filter it.
  - The search often answers with HTTP 200 and the error `cirrussearch-too-busy-error`. In the tests, 12 of the first 12 requests failed, and later about half. So the server tries 4 times (waits of 1, 2 and 4 s), and then shows a clear message. An answer stays in the cache for one hour.
  - The other requests (`titles=`, `pageids=`, at most 50 for each request) are not busy. So the start page does not search. It uses the list `src/services/museums/commons_start.json`: the featured paintings of the English Wikipedia, the most famous first. All of them have a free license and more than 2500 px.
  - Many fast requests give HTTP 429. Send a User-Agent with the name of the app, as Wikimedia asks.
  - The server renders only some widths (for example 960, 1920 and 3840). Another width gives 400. `iiurlwidth` rounds up to one of them, so `thumbwidth` and `thumbheight` can be wrong.
  - For the TV use the render with 3840 px, not the original: this can have 100 MB or more. A portrait is then up to 5,700 px high, and with its matte it is a PNG of 50 MB. So the server makes the longer side 3840 px.
  - One answer has the data of only 50 files. So a page has at most 50 pictures, also if the request asks for more.
  - Titles, artists and dates contain HTML, also parts that are not visible (`title QS:P1476,en:"..."`). The server makes plain text and prefers the English title.
- **The low resolution check** compares the finished image, with crop and matte, with 3840 x 2160 (`isBelowTvSize` in `geometry.js`). The largest image of Cleveland has 3400 px, and with the usual matte it is large enough.

## Server

One router for all sources: `/api/museums/{source}/search`, `/preview`, `/upload`, and `/departments` for The Met. One small interface for each source: search, get one artwork, load an image. Remove the code that is then double. Keep `/api/met/upload` as long as a stored queue can hold it, or map it on load.

Made so:

- `src/services/museums/`: `base.py` has the interface `Museum` and all common code (requests, retries, cache, download limits of 50 MB and 60 s). `met.py`, `cleveland.py` and `commons.py` have only the differences. `MUSEUMS` has the museums by id: `met`, `cleveland`, `commons`.
- `src/api/museums.py`: the router. It is also mounted at the old address `/api/met`, for a page or a stored queue from before the update.
- The id of the museum is the `source` of each artwork, preview and upload result, the `type` of a collection item, and the `source` of an upload record. The same object id can exist in two museums.
- An error of a museum is HTTP 503 if it is busy, or 502, with the text for the user in `detail`.
- After two connection errors (`MuseumDownError`), or one busy answer, `get_many` does not ask for more artworks. A collection loads its museums at the same time. So a museum that hangs delays a collection for about 20 s, not for minutes.
- The covers of the collections have their own threads, so they do not delay the calls to the TV.
- The tests use recorded answers in `tests/fixtures/museums.json`.

## Frontend

- `src/frontend/src/utils/museums.js`: the names of the museums, their filters, the URL and the requests. `MuseumsPanel.vue` (before: `MetPanel.vue`) shows the filters that the museum has.
- The place has the id `museums`. `useBack.js` changes the old id `met` in a link and in the browser history.
- Each museum keeps its own filters until the page loads again. After that, only the museum in the URL keeps them.
- A link with `museum=` opens this museum, and it does not change the choice that the browser remembers.
- The stored queue accepts the addresses of all museums and `/api/met/upload`.
- The button after an error keeps its name "Try again", because it is the same button for all lists. It also shows below the pictures if the next page does not load. Then only this button asks again, not a scroll.
- The list of the departments is at most 188 px wide on a PC. So the museum list does not change the lines of the header.

## Design

Frames 1, 6 and 7 of [mockups/met.html](../mockups/met.html) show the current state. The file keeps its name, and the frames keep their `met-` names, because the canvas uses them.
