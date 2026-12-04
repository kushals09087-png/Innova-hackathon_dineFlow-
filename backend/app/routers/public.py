import json
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Restaurant, DiningTable, MenuCategory, MenuItem, FoodReview
from ..schemas import RestaurantOut, TableCheckOut, MenuOut, MenuCategoryOut, MenuItemOut

router = APIRouter(prefix="/public", tags=["public restaurant and menu"])


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(entry) for entry in parsed]
    except (ValueError, TypeError):
        pass
    return []


@router.get("/restaurants/{slug}", response_model=RestaurantOut)
def get_restaurant(slug: str, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant


@router.get("/restaurants/{slug}/tables/{table_number}/validate", response_model=TableCheckOut)
def validate_table(slug: str, table_number: str, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    normalized = table_number.strip().upper()
    table = db.query(DiningTable).filter_by(restaurant_id=restaurant.id, table_number=normalized, is_active=True).first()
    return TableCheckOut(
        valid=bool(table),
        table_number=table.table_number if table else normalized,
        message="Table verified" if table else "Please check the table number",
    )


@router.get("/restaurants/{slug}/menu", response_model=MenuOut)
def get_menu(slug: str, food_type: str | None = Query(default=None, pattern="^(VEG|NON_VEG)$"), db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    cat_query = db.query(MenuCategory).filter_by(restaurant_id=restaurant.id, is_active=True)
    if food_type:
        cat_query = cat_query.filter(MenuCategory.food_type.in_(["BOTH", food_type]))
    categories = cat_query.order_by(MenuCategory.display_order).all()

    item_query = (
        db.query(MenuItem)
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.is_available.is_(True),
            MenuCategory.is_active.is_(True),
        )
    )
    if food_type:
        item_query = item_query.filter(MenuItem.food_type == food_type)
    items = item_query.order_by(MenuItem.name).all()
    category_out = [MenuCategoryOut(id=c.id, name=c.name, food_type=c.food_type, display_order=c.display_order) for c in categories]
    item_out = [MenuItemOut(
        id=i.id, category_id=i.category_id, name=i.name, description=i.description,
        chef_description=i.chef_description, food_type=i.food_type, price_paise=i.price_paise,
        spice_level=i.spice_level, ingredients=_parse_json_list(i.ingredients),
        allergens=_parse_json_list(i.allergens), image_url=i.image_url,
        average_rating=i.average_rating / 100, review_count=i.review_count, is_available=i.is_available,
    ) for i in items]
    return MenuOut(categories=category_out, items=item_out)


@router.get("/restaurants/{slug}/menu/items/{menu_item_id}/reviews")
def get_menu_item_reviews(slug: str, menu_item_id: int, db: Session = Depends(get_db)):
    restaurant = db.query(Restaurant).filter(Restaurant.slug == slug, Restaurant.is_active.is_(True)).first()
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    item = db.query(MenuItem).filter_by(id=menu_item_id, restaurant_id=restaurant.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    reviews = (
        db.query(FoodReview)
        .filter_by(restaurant_id=restaurant.id, menu_item_id=item.id, is_visible=True)
        .order_by(FoodReview.created_at.desc())
        .limit(12)
        .all()
    )
    return [{
        "id": review.id,
        "reviewer_name": review.reviewer_name,
        "rating": review.rating,
        "spice_feedback": review.spice_feedback,
        "comment": review.comment,
        "is_verified": review.is_verified,
        "created_at": review.created_at,
    } for review in reviews]
