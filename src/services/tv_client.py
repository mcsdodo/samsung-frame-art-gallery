import logging
import re
import threading
import time
from typing import Optional
from pathlib import Path
from samsungframetv import SamsungTVWS, connection, event
from samsungframetv.art import SamsungTVArt
from samsungframetv.exceptions import (
    ArtError, ArtTemporarilyUnavailableError, ArtTimeoutError, ChannelTimeoutError, UnauthorizedError
)
from websocket import WebSocketTimeoutException

from src.services import tv_uploads
from src.services.tv_thumbnail_cache import TVThumbnailCache
from src.services.tv_settings import SETTINGS_FILE, load_settings

_LOGGER = logging.getLogger(__name__)

# The library writes each new token to the log
logging.getLogger("samsungframetv.connection").setLevel(logging.WARNING)

# The TV tells each connection when another one starts or stops, also before the first answer. Version 4.4.0 of the
# library ignores this only after the first answer, so two requests at the same time made one of them fail
connection.IGNORE_EVENTS_AT_STARTUP = event.IGNORE_EVENTS_BEFORE_READY

TV_TIMEOUT = 30
PAIRING_TIMEOUT = 60  # the time to press Allow on the TV
OPEN_PORT = 8001  # older TVs, no pairing
SECURE_PORT = 8002  # needs a token, which the TV gives after Allow
CLIENT_NAME = "Frame Art Gallery"  # the TV shows this name in the Allow prompt
# Without a token, the TV refuses the art channel at once or stays silent, which depends on the model
AUTH_ERRORS = (UnauthorizedError, ChannelTimeoutError, WebSocketTimeoutException)


class NotPairedError(Exception):
    """The TV accepts only a client that the user allowed on the TV."""


class UploadError(RuntimeError):
    """The TV did not take the picture. retry: a new try cannot put the picture on the TV twice."""

    def __init__(self, message: str, retry: bool = False):
        super().__init__(message)
        self.retry = retry


class TVClient:
    _instance: Optional["TVClient"] = None
    _current_ip: Optional[str] = None
    _upload_lock = threading.Lock()  # for all clients: the TV gets one picture at a time

    def __init__(self, ip: str):
        self._ip = ip
        self._tv: Optional[SamsungTVWS] = None
        self._api_version: Optional[str] = None
        self._needs_pairing = False
        self._lock = threading.Lock()
        self._thumbnail_cache = TVThumbnailCache()

    @classmethod
    def get_instance(cls) -> Optional["TVClient"]:
        """Get current TVClient instance, or None if not configured."""
        return cls._instance

    @classmethod
    def configure(cls, ip: str) -> "TVClient":
        """Configure TVClient with a new IP. Clears old connection if switching.

        Thread-safe: Acquires instance lock before clearing old TV connection.
        """
        return cls.use(cls(ip))

    @classmethod
    def use(cls, client: "TVClient") -> "TVClient":
        """Make this client the current one."""
        if cls._instance is not None and cls._current_ip != client.ip:
            _LOGGER.info(f"Switching TV from {cls._current_ip} to {client.ip}")
            with cls._instance._lock:
                cls._instance._tv = None
                cls._instance._thumbnail_cache.clear()

        cls._instance = client
        cls._current_ip = client.ip
        _LOGGER.info(f"TVClient configured for {client.ip}")
        return client

    @classmethod
    def initialize_from_settings(cls) -> Optional["TVClient"]:
        """Initialize TVClient from saved settings."""
        settings = load_settings()
        if settings.configured:
            return cls.configure(settings.selected_tv_ip)
        _LOGGER.info("No TV configured in settings")
        return None

    @property
    def ip(self) -> str:
        return self._ip

    @property
    def _token_file(self) -> Path:
        # The address is a part of the file name, so it must not hold a path
        return SETTINGS_FILE.parent / f"tv_token_{re.sub(r'[^0-9A-Za-z.-]', '_', self._ip)}"

    def _has_token(self) -> bool:
        return self._token_file.is_file() and self._token_file.stat().st_size > 0

    def _get_tv(self) -> SamsungTVWS:
        if self._tv is None:
            # Never start the secure port without a token here: the TV would show an Allow prompt
            secure = self._has_token()
            self._tv = SamsungTVWS(
                self._ip,
                port=SECURE_PORT if secure else OPEN_PORT,
                token_file=str(self._token_file) if secure else None,
                timeout=TV_TIMEOUT,
                name=CLIENT_NAME,
            )
        return self._tv

    def pair(self) -> None:
        """Make sure that the TV accepts this app. Can wait for the user to press Allow on the TV."""
        if not self._has_token():
            try:
                self.get_api_version()
                return  # an older TV, which needs no token
            except AUTH_ERRORS:
                _LOGGER.info(f"{self._ip} needs a token")
        self._token_file.parent.mkdir(parents=True, exist_ok=True)
        art = SamsungTVArt(
            self._ip, port=SECURE_PORT, token_file=str(self._token_file), timeout=TV_TIMEOUT, name=CLIENT_NAME
        )
        try:
            # Checks a saved token first, and asks for a new one only if the TV rejects it
            art.pair(timeout=PAIRING_TIMEOUT)
        except (*AUTH_ERRORS, TimeoutError) as e:
            raise NotPairedError("Press Allow on the TV, then connect again") from e
        if self._has_token():
            self._token_file.chmod(0o600)
        # After the wait: another request can make a connection without the token in that time
        self._tv = None
        self._api_version = None
        self._needs_pairing = False

    def get_api_version(self) -> str:
        """Get and cache TV API version."""
        if self._api_version is None:
            tv = self._get_tv()
            self._api_version = tv.art().get_api_version()
            _LOGGER.info(f"TV API version: {self._api_version}")
        return self._api_version

    def _is_new_api(self) -> bool:
        """Check if TV uses new API (4.0+) which requires SSL for thumbnails."""
        try:
            version = self.get_api_version()
            major = int(version.split('.')[0])
            return major >= 4
        except Exception as e:
            _LOGGER.warning(f"Could not determine API version: {e}, assuming new API")
            return True

    def _not_paired_status(self) -> dict:
        return {
            "connected": False,
            "needs_pairing": True,
            "error": "The TV does not know this app. Connect again, and press Allow on the TV",
            "tv_ip": self._ip,
        }

    def get_status(self) -> dict:
        if self._needs_pairing:
            # Each new try can show a prompt on the TV
            return self._not_paired_status()
        try:
            tv = self._get_tv()
            supported = tv.art().supported()
            api_version = self.get_api_version()
            return {
                "connected": True,
                "art_mode_supported": supported,
                "tv_ip": self._ip,
                "api_version": api_version,
                "uses_ssl_thumbnails": self._is_new_api()
            }
        except AUTH_ERRORS as e:
            self._tv = None
            self._api_version = None
            if self._has_token() and isinstance(e, WebSocketTimeoutException):
                return {"connected": False, "error": str(e), "tv_ip": self._ip}
            self._needs_pairing = True
            return self._not_paired_status()
        except Exception as e:
            self._tv = None
            self._api_version = None
            return {"connected": False, "error": str(e), "tv_ip": self._ip}

    def get_artwork_list(self) -> list:
        """Get artwork list from TV, deduplicated by content_id."""
        tv = self._get_tv()
        artwork = tv.art().available() or []

        # Deduplicate by content_id (TV sometimes returns duplicates)
        seen = set()
        unique = []
        for item in artwork:
            content_id = item.get("content_id")
            if content_id and content_id not in seen:
                seen.add(content_id)
                unique.append(item)

        if len(artwork) != len(unique):
            _LOGGER.warning(f"Removed {len(artwork) - len(unique)} duplicate(s) from artwork list (raw: {len(artwork)}, unique: {len(unique)})")

        # Cleanup orphaned thumbnails that are no longer on the TV
        self._thumbnail_cache.cleanup_orphaned(seen)
        tv_uploads.set_tv_list(self._ip, seen)

        return unique

    def get_current_artwork(self) -> dict:
        tv = self._get_tv()
        return tv.art().get_current() or {}

    def set_current_artwork(self, content_id: str) -> bool:
        tv = self._get_tv()
        tv.art().select_image(content_id)
        return True

    def delete_artwork(self, content_id: str) -> bool:
        tv = self._get_tv()
        # False: the TV did not confirm. The next list of the TV shows if the picture is gone
        if tv.art().delete(content_id) is not False:
            tv_uploads.remove(self._ip, content_id)
        self._thumbnail_cache.invalidate(content_id)
        return True

    def upload_artwork(self, image_data: bytes, display: bool = False, origin: Optional[tv_uploads.Origin] = None) -> dict:
        with self._upload_lock:
            return self._upload(image_data, display, origin)

    def _upload(self, image_data: bytes, display: bool, origin: Optional[tv_uploads.Origin]) -> dict:
        tv = self._get_tv()
        art = tv.art()
        try:
            art.open()
        except (UnauthorizedError, ChannelTimeoutError):
            raise  # the TV wants the user to press Allow
        except Exception as e:
            raise UploadError(f"The TV did not answer: {e}", retry=True) from e

        content_id = error = None
        try:
            # Always use no matte - the white border is already in the image
            # The library returns the content id as text, or None if the TV did not confirm in time
            content_id = art.upload(image_data, matte="none", portrait_matte="none", file_type="jpg")
        except (ArtTimeoutError, ArtTemporarilyUnavailableError) as e:
            raise UploadError(str(e), retry=True) from e  # before the picture, or the TV refused it
        except ArtError:
            raise  # the TV refused the picture
        except Exception as e:
            _LOGGER.warning(f"The upload stopped: {e!r}")
            error = e  # the connection broke, maybe after the last byte
        if not content_id:
            raise UploadError(
                "The TV did not confirm the image. It can still appear: refresh the TV list before you send it again"
            ) from error
        if origin:
            # Before the display: the picture is on the TV, also if the display fails
            tv_uploads.add(self._ip, content_id, origin)
        if display:
            tv.art().select_image(content_id)
        return {"content_id": content_id}

    def _fetch_thumbnail_from_tv(self, content_id: str) -> Optional[bytes]:
        """Fetch thumbnail from TV using appropriate API based on TV version."""
        tv = self._get_tv()

        if self._is_new_api():
            thumbnails = tv.art().get_thumbnail_list([content_id])
            if thumbnails:
                data = list(thumbnails.values())[0]
                return bytes(data) if isinstance(data, bytearray) else data
        else:
            data = tv.art().get_thumbnail(content_id)
            if data:
                return bytes(data) if isinstance(data, bytearray) else data

        return None

    def get_thumbnail(self, content_id: str, retries: int = 2) -> Optional[bytes]:
        """Get thumbnail with caching, request serialization, and retry logic."""
        cached = self._thumbnail_cache.get(content_id)
        if cached:
            return cached

        data = None
        last_error = None

        for attempt in range(retries + 1):
            try:
                with self._lock:
                    data = self._fetch_thumbnail_from_tv(content_id)
                    if data:
                        break
            except Exception as e:
                last_error = e
                _LOGGER.warning(f"Thumbnail fetch attempt {attempt + 1} failed for {content_id}: {e}")
                if attempt < retries:
                    time.sleep(0.5)
                    self._tv = None

        if data:
            self._thumbnail_cache.set(content_id, data)
            return data

        if last_error:
            _LOGGER.error(f"All thumbnail fetch attempts failed for {content_id}: {last_error}")
            raise last_error

        return None

    def clear_thumbnail_cache(self) -> None:
        """Clear all cached thumbnails."""
        self._thumbnail_cache.clear()

    def get_slideshow_status(self) -> dict:
        """Get current slideshow status."""
        try:
            tv = self._get_tv()
            return tv.art().get_slideshow_status()
        except Exception as e:
            _LOGGER.warning(f"Failed to get slideshow status: {e}")
            return {"error": str(e)}

    def set_slideshow_status(self, enabled: bool, duration: int = 15, shuffle: bool = True) -> dict:
        """Set slideshow status.

        Args:
            enabled: Whether slideshow is enabled
            duration: Minutes between image changes (0 to disable)
            shuffle: Random order (True) or sequential (False)
        """
        try:
            tv = self._get_tv()
            if not enabled:
                return tv.art().set_slideshow_status(duration=0)
            else:
                # type=True means shuffle/random, type=False means sequential
                return tv.art().set_slideshow_status(
                    duration=duration,
                    type=shuffle,
                    category=2  # MY-C0002 = My Collection
                )
        except Exception as e:
            _LOGGER.error(f"Failed to set slideshow status: {e}")
            return {"error": str(e)}


def get_tv_client() -> Optional[TVClient]:
    """Get current TVClient instance."""
    return TVClient.get_instance()


def keys_on_tv(source: str) -> set[str]:
    """Source keys (the paths of "local", or the object ids of a museum) that are on the current TV. Does not ask the TV."""
    client = get_tv_client()
    return tv_uploads.keys_on_tv(client.ip, source) if client else set()
