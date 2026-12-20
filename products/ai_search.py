
import re


PRODUCT_KEYWORDS = {
    "sunglasses": ["sunglasses", "sunglass", "sun glasses"],
    "watch": ["watches", "watch"],
    "necklace": ["necklaces", "necklace"],
    "handbag": ["handbags", "handbag", "shoulder bag", "bags", "bag"],
    "hair clip": ["hair clips", "hair clip", "hair claw"],
    "phone charm": ["phone charms", "phone charm"],

    # Electronics
    "mouse": ["wireless mouse", "computer mouse", "mice", "mouse"],
    "speaker": ["bluetooth speaker", "speakers", "speaker"],
    "earbuds": ["earbuds", "earphones", "wireless earbuds"],
    "headphones": ["headphones", "headphone"],
    "charger": ["chargers", "charger", "mobile charger"],
    "power bank": ["power banks", "powerbank", "power bank"],
    "smartwatch": ["smartwatches", "smartwatch"],
}


CATEGORY_MAP = {
    "sunglasses": "Fashion Accessories",
    "watch": "Fashion Accessories",
    "necklace": "Fashion Accessories",
    "handbag": "Bags & Luggage",
    "hair clip": "Fashion Accessories",
    "phone charm": "Gifts & Accessories",
}


def extract_search_filters(user_query, category_names):

    query = user_query.lower().strip()

    product_type = None
    category = None
    max_price = None
    min_discount = None
    sort_by = None

    # Identify sorting preference
    if any(word in query for word in [
        'cheapest', 'lowest price', 'price low to high',
        'low to high', 'inexpensive'
    ]):
        sort_by = 'price_low'

    elif any(word in query for word in [
        'most expensive', 'highest price', 'price high to low',
        'high to low', 'costliest'
    ]):
        sort_by = 'price_high'

    elif any(word in query for word in [
        'biggest discount', 'highest discount',
        'maximum discount', 'best discount'
    ]):
        sort_by = 'discount'

    elif any(word in query for word in [
        'best rated', 'highest rated', 'top rated',
        'highest rating'
    ]):
        sort_by = 'rating'

    elif any(word in query for word in [
        'newest', 'latest', 'new arrivals',
        'recently added'
    ]):
        sort_by = 'newest'

    # Identify product type
    for product, keywords in PRODUCT_KEYWORDS.items():
        if any(
            re.search(r"\b" + re.escape(word) + r"\b", query)
            for word in keywords
        ):
            product_type = product
            break

    # Identify category
    if product_type:
        category = CATEGORY_MAP.get(product_type)

        if category not in category_names:
            category = None

    # Identify maximum price
    price_match = re.search(
        r"(?:under|below|less than|within|max|maximum)\s*₹?\s*([\d,]+)",
        query
    )

    if price_match:
        max_price = int(price_match.group(1).replace(",", ""))

    # Identify minimum discount percentage
    discount_match = re.search(
        r"(\d+)\s*(?:%|percent)\s*(?:discount|off)?",
        query
    )

    if discount_match:
        min_discount = int(discount_match.group(1))

    return {
        "product_type": product_type,
        "category": category,
        "max_price": max_price,
        "min_discount": min_discount,
        "sort_by": sort_by,
    }
