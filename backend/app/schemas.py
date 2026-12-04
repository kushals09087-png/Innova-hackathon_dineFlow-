from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OTPRequestIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    identifier: str = Field(min_length=5, max_length=255)


class OTPRequestOut(BaseModel):
    message: str
    debug_otp: str | None = None


class OTPVerifyIn(StrictModel):
    identifier: str = Field(min_length=5, max_length=255)
    code: str = Field(pattern=r"^\d{6}$")


class StaffLoginIn(StrictModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^\s@]+@[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)


class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    name: str
    restaurant_id: int | None = None


class RestaurantOut(BaseModel):
    id: int
    name: str
    slug: str
    logo_url: str | None = None
    tagline: str | None = None


class TableCheckOut(BaseModel):
    valid: bool
    table_number: str
    message: str


class SessionCreateIn(StrictModel):
    restaurant_slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    table_number: str = Field(min_length=1, max_length=24)


class SessionOut(BaseModel):
    id: int
    restaurant_id: int
    table_id: int
    table_number: str
    status: str
    created_at: datetime


class MenuItemOut(BaseModel):
    id: int
    category_id: int
    name: str
    description: str
    chef_description: str
    food_type: str
    price_paise: int
    spice_level: int
    ingredients: list[str]
    allergens: list[str]
    image_url: str | None
    average_rating: float
    review_count: int
    is_available: bool


class MenuCategoryOut(BaseModel):
    id: int
    name: str
    food_type: str
    display_order: int


class MenuOut(BaseModel):
    categories: list[MenuCategoryOut]
    items: list[MenuItemOut]


class OrderItemIn(StrictModel):
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=20)
    note: str = Field(default="", max_length=500)


class OrderCreateIn(StrictModel):
    session_id: int = Field(gt=0)
    items: list[OrderItemIn] = Field(min_length=1, max_length=40)
    customer_note: str = Field(default="", max_length=1000)


class ServiceRequestIn(StrictModel):
    session_id: int = Field(gt=0)
    request_type: Literal["CALL_WAITER", "WATER", "CUTLERY", "BILL", "OTHER"] = "CALL_WAITER"
    note: str = Field(default="", max_length=500)


class StatusUpdateIn(StrictModel):
    status: Literal["PREPARING", "READY", "SERVED", "CANCELLED"]


class MenuItemCreateIn(StrictModel):
    category_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=2000)
    chef_description: str = Field(default="", max_length=2000)
    food_type: Literal["VEG", "NON_VEG"]
    price_paise: int = Field(ge=0, le=50_000_000)
    spice_level: int = Field(ge=0, le=5)
    ingredients: list[str] = Field(default_factory=list, max_length=40)
    allergens: list[str] = Field(default_factory=list, max_length=40)
    image_url: str | None = Field(default=None, max_length=500)
    is_available: bool = True

    @field_validator("image_url")
    @classmethod
    def image_url_must_be_safe(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if value.startswith(("https://", "http://")):
            return value
        if value.startswith("/") and not value.startswith("//"):
            return value
        raise ValueError("Image URL must use HTTP, HTTPS, or a local asset path starting with '/'")


class DutyUpdateIn(StrictModel):
    is_on_duty: bool


class StaffCreateIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)
    role: Literal["MANAGER", "WAITER", "KITCHEN"]
    is_on_duty: bool = False


class StaffActiveUpdateIn(StrictModel):
    is_active: bool


class TableCreateIn(StrictModel):
    table_number: str = Field(min_length=1, max_length=24, pattern=r"^[A-Za-z0-9 -]+$")
    capacity: int = Field(default=4, ge=1, le=30)


class TableUpdateIn(StrictModel):
    capacity: int | None = Field(default=None, ge=1, le=30)
    is_active: bool | None = None


class CategoryCreateIn(StrictModel):
    name: str = Field(min_length=2, max_length=100)
    food_type: Literal["VEG", "NON_VEG", "BOTH"] = "BOTH"
    display_order: int = Field(default=0, ge=0, le=10000)


class AvailabilityUpdateIn(StrictModel):
    is_available: bool


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    food_type: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int
    note: str
    status: str


class OrderOut(BaseModel):
    id: int
    table_number: str
    status: str
    total_paise: int
    customer_note: str
    created_at: datetime
    items: list[OrderItemOut]


class OverviewOut(BaseModel):
    active_tables: int
    open_orders: int
    pending_service_requests: int
    on_duty_waiters: int


class FoodReviewCreateIn(StrictModel):
    menu_item_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5)
    spice_feedback: int | None = Field(default=None, ge=1, le=5)
    comment: str = Field(default="", max_length=1200)


class TaxConfigUpdateIn(StrictModel):
    cgst_rate_bps: int = Field(ge=0, le=2800)
    sgst_rate_bps: int = Field(ge=0, le=2800)
    tax_label: str = Field(min_length=3, max_length=80)
