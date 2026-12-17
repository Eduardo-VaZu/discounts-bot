"""The /excel file: every offer in one sheet, ready to filter and sort."""

from collections.abc import Sequence
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from src.use_cases.products import ProductContract

HEADER = ("Tienda", "Categoría", "Producto", "Precio", "Precio regular", "Descuento", "Enlace")
# Without it Excel opens the name column cut at its header.
WIDTHS = {"A": 12, "B": 30, "C": 60, "D": 10, "E": 14, "F": 11, "G": 50}


def offers_workbook(products: Sequence[ProductContract]) -> bytes:
    # Write-only: each row goes to disk as it is added, so 100,000 rows do not sit in memory as
    # cell objects. Its sheet takes freeze panes and widths before the first row.
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Ofertas")
    sheet.freeze_panes = "A2"
    for column, width in WIDTHS.items():
        sheet.column_dimensions[column].width = width
    sheet.append(HEADER)
    count = 0
    for p in products:
        percent_off = WriteOnlyCell(sheet, float((p.list_price - p.price) / p.list_price))
        percent_off.number_format = "0%"
        sheet.append((p.store, p.category, p.name, p.price, p.list_price, percent_off, p.url))
        count += 1
    sheet.auto_filter.ref = f"A1:G{count + 1}"
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()
