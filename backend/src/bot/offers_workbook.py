"""The /excel file: every offer in one sheet, ready to filter and sort."""

from collections.abc import Sequence
from io import BytesIO

from openpyxl import Workbook

from src.use_cases.products import ProductContract

HEADER = ("Tienda", "Categoría", "Producto", "Precio", "Precio regular", "Descuento", "Enlace")
# Without it Excel opens the name column cut at its header.
WIDTHS = {"A": 12, "B": 30, "C": 60, "D": 10, "E": 14, "F": 11, "G": 50}


def offers_workbook(products: Sequence[ProductContract]) -> bytes:
    workbook = Workbook()
    sheet = workbook.create_sheet("Ofertas")
    workbook.remove(workbook.worksheets[0])  # the empty sheet every new workbook starts with
    sheet.append(HEADER)
    for p in products:
        percent_off = float((p.list_price - p.price) / p.list_price)
        sheet.append((p.store, p.category, p.name, p.price, p.list_price, percent_off, p.url))
        sheet.cell(sheet.max_row, 6).number_format = "0%"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes = "A2"
    for column, width in WIDTHS.items():
        sheet.column_dimensions[column].width = width
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()
