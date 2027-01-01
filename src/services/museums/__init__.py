"""The sources of the tab "Museums". The app stores the id of a museum: never change it."""
from src.services.museums.base import Filters, Museum, MuseumBusyError, MuseumError
from src.services.museums.cleveland import Cleveland
from src.services.museums.commons import Commons
from src.services.museums.met import Met

MUSEUMS: dict[str, Museum] = {m.id: m for m in (Met(), Cleveland(), Commons())}

__all__ = ["MUSEUMS", "Filters", "Museum", "MuseumBusyError", "MuseumError"]
