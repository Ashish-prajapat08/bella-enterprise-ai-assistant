"""Demo vendor dataset for BELLA (§47)."""

from bella.memory.models import Vendor, VendorCategory

DEMO_VENDORS = [
    Vendor(
        category=VendorCategory.VENUE,
        name="The Grand Taj Mahal Palace",
        price_range_low=1000000.0,
        price_range_high=2500000.0,
        style_tags=["luxury", "heritage", "grand", "traditional"],
        location="Mumbai",
        rating=4.9,
        availability_window="Book 12-18 months in advance"
    ),
    Vendor(
        category=VendorCategory.VENUE,
        name="Rustic Barn Retreat",
        price_range_low=300000.0,
        price_range_high=700000.0,
        style_tags=["rustic", "outdoor", "boho"],
        location="Pune",
        rating=4.6,
        availability_window="Book 6-9 months in advance"
    ),
    Vendor(
        category=VendorCategory.PHOTOGRAPHY,
        name="Candid Chronicles",
        price_range_low=150000.0,
        price_range_high=400000.0,
        style_tags=["candid", "modern", "cinematic"],
        location="Mumbai",
        rating=4.8,
        availability_window="Book 6-8 months in advance"
    ),
    Vendor(
        category=VendorCategory.PHOTOGRAPHY,
        name="Vintage Lens Studio",
        price_range_low=80000.0,
        price_range_high=200000.0,
        style_tags=["traditional", "vintage", "classic"],
        location="Delhi",
        rating=4.5,
        availability_window="Book 3-6 months in advance"
    ),
    Vendor(
        category=VendorCategory.CATERING,
        name="Royal Rajputana Feasts",
        price_range_low=200000.0,
        price_range_high=600000.0,
        style_tags=["traditional", "royal", "vegetarian"],
        location="Jaipur",
        rating=4.9,
        availability_window="Book 4-6 months in advance"
    ),
    Vendor(
        category=VendorCategory.CATERING,
        name="Modern Fusion Bites",
        price_range_low=300000.0,
        price_range_high=800000.0,
        style_tags=["modern", "fusion", "international"],
        location="Mumbai",
        rating=4.7,
        availability_window="Book 6 months in advance"
    ),
    Vendor(
        category=VendorCategory.DECORATION,
        name="Ethereal Events",
        price_range_low=100000.0,
        price_range_high=500000.0,
        style_tags=["floral", "pastel", "romantic"],
        location="Mumbai",
        rating=4.8,
        availability_window="Book 6-8 months in advance"
    ),
    Vendor(
        category=VendorCategory.MAKEUP,
        name="Glamour Glow Studio",
        price_range_low=30000.0,
        price_range_high=80000.0,
        style_tags=["glamorous", "airbrush", "bridal"],
        location="Mumbai",
        rating=4.7,
        availability_window="Book 3-6 months in advance"
    ),
    Vendor(
        category=VendorCategory.ENTERTAINMENT,
        name="Bollywood Beats DJ",
        price_range_low=50000.0,
        price_range_high=150000.0,
        style_tags=["bollywood", "high-energy", "dj"],
        location="Mumbai",
        rating=4.6,
        availability_window="Book 3 months in advance"
    ),
    Vendor(
        category=VendorCategory.TRANSPORTATION,
        name="Vintage Rides India",
        price_range_low=20000.0,
        price_range_high=60000.0,
        style_tags=["vintage", "luxury", "classic cars"],
        location="Mumbai",
        rating=4.9,
        availability_window="Book 4-6 months in advance"
    )
]
