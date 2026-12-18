"""The stores the worker scrapes, in order. A new store: a StoreScraper in a module here, and
one line in STORES (the backend-structure skill, "Adding a store")."""

from src.scraping.store_scraper import StoreScraper
from src.scraping.stores.realplaza import RealPlazaScraper
from src.scraping.stores.vtex import VtexScraper

STORES: list[StoreScraper] = [
    VtexScraper(
        "plazavea",
        "https://www.plazavea.com.pe",
        internal_departments=frozenset({"O", "M", "FLUJO COMPRA - NO INACTIVAR"}),
        # ~730k items and rounds of 5 hours with a full walk: read only the best discounts.
        pages_per_department=5,
    ),
    # Its catalog is ~370k items and its pages take ~2 s: read only the best discounts.
    VtexScraper("oechsle", "https://www.oechsle.pe", pages_per_department=5),
    # ~290k items: same capped walk. Its legacy discount order is loose but still holds 96-100%
    # of each department's real top 250 (checked live), better than Intelligent Search.
    VtexScraper("promart", "https://www.promart.pe", pages_per_department=5),
    # Fixed-price promotions per mall (the ones of its sitemap), read from plain HTML.
    # shortcut: the mall list is fixed here, add a new mall by hand when the sitemap grows.
    RealPlazaScraper(
        "https://www.realplaza.com",
        (
            "arequipa",
            "cajamarca",
            "chiclayo",
            "cusco",
            "guardia-civil",
            "huanuco",
            "juliaca",
            "nuevo-chimbote",
            "piura",
            "plaza-center-trujillo",
            "primavera",
            "pro",
            "pucallpa",
            "puruchuco",
            "salaverry",
            "santa-clara",
            "sullana",
            "trujillo",
            "villa-maria",
        ),
    ),
]

__all__ = ["STORES"]
