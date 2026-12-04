from sqlalchemy.orm import Session
from .models import Restaurant, DiningTable, StaffUser, MenuCategory, MenuItem, RestaurantTaxConfig
from .security import hash_password


def seed_demo(db: Session):
    restaurant = db.query(Restaurant).filter_by(slug="demo-cafe").first()
    if restaurant:
        return
    restaurant = Restaurant(name="DineFlow Demo Café", slug="demo-cafe", tagline="Good food. Great moments.")
    db.add(restaurant)
    db.flush()
    # Demonstration-only tax rates. A live restaurant must set its own verified tax configuration.
    db.add(RestaurantTaxConfig(restaurant_id=restaurant.id, cgst_rate_bps=250, sgst_rate_bps=250, tax_label="Demo GST configuration — replace before live use"))

    for number in range(1, 9):
        db.add(DiningTable(restaurant_id=restaurant.id, table_number=f"{number:02d}", capacity=4))

    demo_password = hash_password("Dineflow@123")
    staff = [
        ("Demo Manager", "manager@dineflow.local", "MANAGER", False),
        ("Aarav Waiter", "waiter@dineflow.local", "WAITER", True),
        ("Kitchen Display", "kitchen@dineflow.local", "KITCHEN", False),
    ]
    for name, email, role, on_duty in staff:
        db.add(StaffUser(restaurant_id=restaurant.id, name=name, email=email, password_hash=demo_password, role=role, is_on_duty=on_duty))

    veg = MenuCategory(restaurant_id=restaurant.id, name="Vegetarian", food_type="VEG", display_order=1)
    nonveg = MenuCategory(restaurant_id=restaurant.id, name="Non-Vegetarian", food_type="NON_VEG", display_order=2)
    db.add_all([veg, nonveg])
    db.flush()
    dishes = [
        MenuItem(restaurant_id=restaurant.id, category_id=veg.id, name="Paneer Tikka", description="Smoky tandoori paneer with peppers and mint chutney.", chef_description="A crowd favourite with a creamy centre and charred edges.", food_type="VEG", price_paise=24900, spice_level=3, ingredients='["Paneer", "Capsicum", "Yogurt", "Spices"]', allergens='["Milk"]', average_rating=460, review_count=128),
        MenuItem(restaurant_id=restaurant.id, category_id=veg.id, name="Masala Dosa", description="Crisp dosa filled with seasoned potato masala.", chef_description="Golden, crisp and best enjoyed with our house chutneys.", food_type="VEG", price_paise=15900, spice_level=2, ingredients='["Rice", "Lentils", "Potato", "Mustard seeds"]', allergens='[]', average_rating=470, review_count=94),
        MenuItem(restaurant_id=restaurant.id, category_id=veg.id, name="Veg Biryani", description="Fragrant basmati rice layered with garden vegetables.", chef_description="Slow-cooked with whole spices for a warm, balanced flavour.", food_type="VEG", price_paise=21900, spice_level=3, ingredients='["Basmati rice", "Mixed vegetables", "Yogurt", "Spices"]', allergens='["Milk"]', average_rating=440, review_count=73),
        MenuItem(restaurant_id=restaurant.id, category_id=nonveg.id, name="Chicken Biryani", description="Aromatic basmati rice with tender chicken and house spices.", chef_description="Our signature dum biryani, finished with fresh herbs.", food_type="NON_VEG", price_paise=28900, spice_level=4, ingredients='["Chicken", "Basmati rice", "Yogurt", "Mint", "Spices"]', allergens='["Milk"]', average_rating=480, review_count=212),
        MenuItem(restaurant_id=restaurant.id, category_id=nonveg.id, name="Chicken 65", description="Crispy, spicy chicken bites with curry leaves.", chef_description="A punchy South Indian favourite, served hot and crunchy.", food_type="NON_VEG", price_paise=25900, spice_level=5, ingredients='["Chicken", "Yogurt", "Curry leaves", "Chilli"]', allergens='["Milk"]', average_rating=450, review_count=156),
        MenuItem(restaurant_id=restaurant.id, category_id=nonveg.id, name="Fish Tikka", description="Tandoor-grilled fish with lemon and herbs.", chef_description="Lightly charred outside, tender and flaky inside.", food_type="NON_VEG", price_paise=32900, spice_level=2, ingredients='["Fish", "Yogurt", "Lemon", "Spices"]', allergens='["Fish", "Milk"]', average_rating=430, review_count=48),
    ]
    db.add_all(dishes)
    db.commit()
