"""The stores the worker scrapes, in order. A new store: a StoreScraper in a module here, and
one line in STORES (the backend-structure skill, "Adding a store")."""

from src.scraping.store_scraper import StoreScraper

STORES: list[StoreScraper] = []

__all__ = ["STORES"]
