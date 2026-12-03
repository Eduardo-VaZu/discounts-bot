from src.persistency.models import Product
from src.use_cases.products.product_contract import ProductContract


def to_product_contract(product: Product) -> ProductContract:
    return ProductContract(
        store=product.store,
        name=product.name,
        category=product.category,
        url=product.url,
        price=product.price,
        list_price=product.list_price,
        image_url=product.image_url,
        cart_url=product.cart_url,
    )
