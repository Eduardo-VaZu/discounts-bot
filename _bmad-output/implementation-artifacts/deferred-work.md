- source_spec: `_bmad-output/implementation-artifacts/spec-plazavea-discounted-products-by-category.md`
  summary: Make the products sync batch its reads and writes instead of one query per product.
  evidence: PlazaVea alone can return ~15k products per round; `SyncProductsHandler` does a `find_by_store_and_sku` plus a `save` for each one inside one transaction, hourly.
