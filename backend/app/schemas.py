from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


MealPeriodKey = Literal["BREAKFAST", "LUNCH", "EVENING_SNACKS", "DINNER"]
MenuAvailabilityStatus = Literal["AVAILABLE", "OUT_OF_STOCK", "INACTIVE", "DRAFT"]
MenuFoodType = Literal["VEG", "NON_VEG", "UNVERIFIED"]


def _validate_safe_image_url(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value.startswith(("https://", "http://")):
        return value
    if value.startswith("/") and not value.startswith("//"):
        return value
    raise ValueError("Image URL must use HTTP, HTTPS, or a local asset path starting with '/'")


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
    display_name: str
    slug: str
    logo_url: str | None = None
    tagline: str | None = None
    timezone: str = "Asia/Kolkata"
    hide_unavailable_items: bool = False


class RestaurantProfileUpdateIn(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    display_name: str = Field(min_length=2, max_length=160)
    tagline: str | None = Field(default=None, max_length=240)
    hide_unavailable_items: bool | None = None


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


class MealPeriodOut(BaseModel):
    id: int
    period_key: str
    label: str
    heading: str
    tagline: str
    start_time: str
    end_time: str
    start_minute: int
    end_minute: int
    display_order: int
    is_active: bool


class MealPeriodUpdateItemIn(StrictModel):
    period_key: MealPeriodKey
    start_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    heading: str | None = Field(default=None, min_length=2, max_length=160)
    tagline: str | None = Field(default=None, min_length=2, max_length=240)
    is_active: bool = True


class MealScheduleUpdateIn(StrictModel):
    timezone: str = Field(min_length=2, max_length=64)
    periods: list[MealPeriodUpdateItemIn] = Field(min_length=1, max_length=4)


class MenuItemVariantIn(StrictModel):
    label: str = Field(min_length=1, max_length=80)
    price_paise: int | None = Field(default=None, ge=0, le=50_000_000)
    is_default: bool = False
    is_available: bool = True
    display_order: int = Field(default=0, ge=0, le=1000)


class MenuItemVariantOut(BaseModel):
    id: int
    label: str
    price_paise: int | None = None
    is_default: bool
    is_available: bool
    display_order: int


class MenuItemOut(BaseModel):
    id: int
    category_id: int
    slug: str = ""
    name: str
    description: str
    chef_description: str
    food_type: str
    price_paise: int | None = None
    spice_level: int | None = None
    spice_profile: str = ""
    is_chef_signature: bool = False
    ingredients: list[str]
    allergens: list[str]
    preparation_method: str = ""
    speciality: str = ""
    accompaniments: list[str] = Field(default_factory=list)
    serving_information: str = ""
    nutrition_information: str = ""
    portion_options: list[str] = Field(default_factory=list)
    description_version: int = 1
    info_audit_status: str = "COMPLETE"
    audit_notes: str = ""
    image_url: str | None
    average_rating: float
    review_count: int
    availability_status: str
    is_available: bool
    dietary_verified: bool
    ingredients_verified: bool
    meal_periods: list[str]
    is_all_day: bool
    variants: list[MenuItemVariantOut] = Field(default_factory=list)


class MenuCategoryOut(BaseModel):
    id: int
    name: str
    food_type: str
    display_order: int


class MenuOut(BaseModel):
    timezone: str
    current_time_iso: str
    active_period: MealPeriodOut | None = None
    next_period: MealPeriodOut | None = None
    seconds_until_change: int
    is_transition: bool = False
    transition_message: str | None = None
    hide_unavailable_items: bool = False
    allergy_note: str = "Please inform your waiter or add a note in the DineFlow app for any food allergies or custom spice preferences."
    periods: list[MealPeriodOut]
    categories: list[MenuCategoryOut]
    items: list[MenuItemOut]


class OrderItemIn(StrictModel):
    menu_item_id: int = Field(gt=0)
    variant_id: int | None = Field(default=None, gt=0)
    quantity: int = Field(ge=1, le=20)
    note: str = Field(default="", max_length=500)


class OrderCreateIn(StrictModel):
    session_id: int = Field(gt=0)
    items: list[OrderItemIn] = Field(min_length=1, max_length=40)
    customer_note: str = Field(default="", max_length=1000)


class ServiceRequestIn(StrictModel):
    session_id: int = Field(gt=0)
    request_type: Literal[
        "CALL_WAITER",
        "WATER",
        "EXTRA_PLATES",
        "CUTLERY",
        "BILL",
        "ASK_ABOUT_ORDER",
        "ASK_ABOUT_FOOD",
        "OTHER",
    ] = "CALL_WAITER"
    note: str = Field(default="", max_length=500)


class StatusUpdateIn(StrictModel):
    status: Literal["NEW", "ACCEPTED", "PREPARING", "READY", "SERVED", "COMPLETED", "CANCELLED"]


class MenuItemCreateIn(StrictModel):
    category_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=2000)
    chef_description: str = Field(default="", max_length=2000)
    food_type: MenuFoodType = "UNVERIFIED"
    price_paise: int | None = Field(default=None, ge=0, le=50_000_000)
    spice_level: int | None = Field(default=None, ge=0, le=5)
    spice_profile: str = Field(default="", max_length=64)
    is_chef_signature: bool = False
    slug: str | None = Field(default=None, max_length=160)
    ingredients: list[str] = Field(default_factory=list, max_length=40)
    allergens: list[str] = Field(default_factory=list, max_length=40)
    preparation_method: str = Field(default="", max_length=1000)
    speciality: str = Field(default="", max_length=1000)
    accompaniments: list[str] = Field(default_factory=list, max_length=25)
    serving_information: str = Field(default="", max_length=1000)
    nutrition_information: str = Field(default="", max_length=1000)
    info_audit_status: str = Field(default="COMPLETE", max_length=40)
    audit_notes: str = Field(default="", max_length=1000)
    image_url: str | None = Field(default=None, max_length=500)
    availability_status: MenuAvailabilityStatus | None = None
    is_available: bool | None = None
    dietary_verified: bool = False
    ingredients_verified: bool = False
    meal_periods: list[MealPeriodKey] = Field(default_factory=list, max_length=4)
    is_all_day: bool = False
    variants: list[MenuItemVariantIn] = Field(default_factory=list, max_length=20)

    @field_validator("image_url")
    @classmethod
    def image_url_must_be_safe(cls, value: str | None) -> str | None:
        return _validate_safe_image_url(value)


class MenuItemUpdateIn(StrictModel):
    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=2000)
    chef_description: str | None = Field(default=None, max_length=2000)
    food_type: MenuFoodType | None = None
    price_paise: int | None = Field(default=None, ge=0, le=50_000_000)
    clear_price: bool = False
    spice_level: int | None = Field(default=None, ge=0, le=5)
    clear_spice_level: bool = False
    spice_profile: str | None = Field(default=None, max_length=64)
    is_chef_signature: bool | None = None
    ingredients: list[str] | None = Field(default=None, max_length=40)
    allergens: list[str] | None = Field(default=None, max_length=40)
    preparation_method: str | None = Field(default=None, max_length=1000)
    speciality: str | None = Field(default=None, max_length=1000)
    accompaniments: list[str] | None = Field(default=None, max_length=25)
    serving_information: str | None = Field(default=None, max_length=1000)
    nutrition_information: str | None = Field(default=None, max_length=1000)
    info_audit_status: str | None = Field(default=None, max_length=40)
    audit_notes: str | None = Field(default=None, max_length=1000)
    image_url: str | None = Field(default=None, max_length=500)
    clear_image_url: bool = False
    availability_status: MenuAvailabilityStatus | None = None
    dietary_verified: bool | None = None
    ingredients_verified: bool | None = None
    meal_periods: list[MealPeriodKey] | None = Field(default=None, max_length=4)
    is_all_day: bool | None = None
    variants: list[MenuItemVariantIn] | None = Field(default=None, max_length=20)

    @field_validator("image_url")
    @classmethod
    def image_url_must_be_safe(cls, value: str | None) -> str | None:
        return _validate_safe_image_url(value)


class DutyUpdateIn(StrictModel):
    is_on_duty: bool


class StaffCreateIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)
    role: Literal["MANAGER", "CASHIER", "WAITER", "KITCHEN"]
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


class CategoryUpdateIn(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    food_type: Literal["VEG", "NON_VEG", "BOTH"] | None = None
    display_order: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


class AvailabilityUpdateIn(StrictModel):
    availability_status: MenuAvailabilityStatus | None = None
    is_available: bool | None = None


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    variant_id: int | None = None
    variant_label: str = ""
    item_name: str
    food_type: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int
    note: str
    status: str
    accepted_at: datetime | None = None
    preparing_at: datetime | None = None
    ready_at: datetime | None = None
    completed_at: datetime | None = None
    delivered_by_waiter_id: int | None = None


class OrderOut(BaseModel):
    id: int
    table_number: str
    status: str
    total_paise: int
    customer_note: str
    created_at: datetime
    updated_at: datetime | None = None
    accepted_at: datetime | None = None
    preparing_at: datetime | None = None
    ready_at: datetime | None = None
    served_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    items: list[OrderItemOut]


class OverviewOut(BaseModel):
    active_tables: int
    open_orders: int
    pending_service_requests: int
    on_duty_waiters: int
    pending_menu_requests: int = 0


class MenuAvailabilityRequestCreateIn(StrictModel):
    menu_item_id: int = Field(gt=0)
    request_type: Literal["MARK_UNAVAILABLE", "REQUEST_REMOVAL"]
    reason: str = Field(min_length=2, max_length=140)
    note: str = Field(default="", max_length=500)
    kitchen_section: Literal["VEG", "NON_VEG", "ALL"] = "ALL"


class MenuAvailabilityRequestReviewIn(StrictModel):
    decision: Literal["APPROVE", "REJECT"]
    review_note: str = Field(default="", max_length=500)


class MenuAvailabilityRequestOut(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    item_food_type: str
    item_availability_status: str
    requested_by_name: str
    requested_by_role: str
    kitchen_section: str
    request_type: str
    reason: str
    note: str
    status: str
    reviewed_by_name: str | None = None
    review_note: str
    created_at: datetime
    reviewed_at: datetime | None = None


class MenuAuditLogOut(BaseModel):
    id: int
    entity_type: str = "MENU"
    menu_item_id: int | None = None
    item_name: str
    actor_name: str
    actor_role: str
    action: str
    details: str
    created_at: datetime


class SplitAllocationItemIn(StrictModel):
    payer_label: str = Field(min_length=1, max_length=80)
    amount_paise: int = Field(ge=0, le=500_000_000)
    order_item_ids: list[int] = Field(default_factory=list, max_length=80)


class InvoiceCreateIn(StrictModel):
    order_ids: list[int] = Field(min_length=1, max_length=50)
    discount_paise: int = Field(default=0, ge=0, le=500_000_000)
    discount_label: str = Field(default="", max_length=120)
    additional_charge_paise: int = Field(default=0, ge=0, le=500_000_000)
    additional_charge_label: str = Field(default="", max_length=120)
    split_mode: Literal["NONE", "EQUAL", "ITEM", "CUSTOM"] = "NONE"
    split_count: int | None = Field(default=None, ge=1, le=30)
    splits: list[SplitAllocationItemIn] = Field(default_factory=list, max_length=30)
    mark_paid: bool = False
    payment_method: Literal["UNPAID", "CASH", "CARD", "UPI", "SPLIT"] = "UNPAID"
    notes: str = Field(default="", max_length=500)


class InvoicePaymentUpdateIn(StrictModel):
    payment_status: Literal["PENDING", "PAID"]
    payment_method: Literal["CASH", "CARD", "UPI", "SPLIT", "UNPAID"] = "CASH"
    split_id: int | None = Field(default=None, gt=0)


class InvoiceSplitsUpdateIn(StrictModel):
    split_mode: Literal["NONE", "EQUAL", "ITEM", "CUSTOM"]
    split_count: int | None = Field(default=None, ge=1, le=30)
    splits: list[SplitAllocationItemIn] = Field(default_factory=list, max_length=30)


class FoodReviewCreateIn(StrictModel):
    menu_item_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5)
    spice_feedback: int | None = Field(default=None, ge=1, le=5)
    comment: str = Field(default="", max_length=1200)


class TaxConfigUpdateIn(StrictModel):
    cgst_rate_bps: int = Field(ge=0, le=2800)
    sgst_rate_bps: int = Field(ge=0, le=2800)
    tax_inclusive: bool = False
    tax_label: str = Field(min_length=3, max_length=80)


class CustomerVoicePreferencesOut(BaseModel):
    system_language: str
    voice_language: str
    voice_profile: str = "INDIAN_FEMALE"
    ui_language: str
    voice_search_language: str
    narration_language: str
    narration_voice: str = "INDIAN_FEMALE"
    voice_auto_switched: bool = False
    switch_notice: str | None = None
    updated_at: datetime | None = None


class CustomerVoicePreferencesUpdateIn(StrictModel):
    system_language: str | None = Field(default=None, min_length=2, max_length=16)
    voice_language: str | None = Field(default=None, min_length=2, max_length=16)
    voice_profile: str | None = Field(default=None, max_length=80)
    ui_language: str | None = Field(default=None, min_length=2, max_length=16)
    voice_search_language: str | None = Field(default=None, min_length=2, max_length=16)
    narration_language: str | None = Field(default=None, min_length=2, max_length=16)
    narration_voice: str | None = Field(default=None, max_length=80)


class ServiceRequestHandoverIn(StrictModel):
    target_waiter_id: int = Field(gt=0)
    note: str = Field(default="", max_length=240)
