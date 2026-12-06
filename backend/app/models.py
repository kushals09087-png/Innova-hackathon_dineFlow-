from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, TypeDecorator, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stores timezone-aware UTC timestamps and normalizes naive values read from SQLite."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    logo_url: Mapped[str | None] = mapped_column(String(500))
    tagline: Mapped[str | None] = mapped_column(String(240))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    hide_unavailable_items: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    tables: Mapped[list["DiningTable"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")
    categories: Mapped[list["MenuCategory"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")
    items: Mapped[list["MenuItem"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")
    meal_periods: Mapped[list["MealPeriodConfig"]] = relationship(back_populates="restaurant", cascade="all, delete-orphan")


class MealPeriodConfig(Base):
    __tablename__ = "meal_period_configs"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "period_key", name="uq_restaurant_meal_period"),
        CheckConstraint("period_key IN ('BREAKFAST', 'LUNCH', 'EVENING_SNACKS', 'DINNER')", name="ck_meal_period_key"),
        CheckConstraint("start_minute >= 0 AND start_minute < 1440", name="ck_meal_period_start"),
        CheckConstraint("end_minute >= 1 AND end_minute <= 1440", name="ck_meal_period_end"),
        CheckConstraint("start_minute != end_minute", name="ck_meal_period_distinct_bounds"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    period_key: Mapped[str] = mapped_column(String(24), nullable=False)
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    heading: Mapped[str] = mapped_column(String(160), nullable=False)
    tagline: Mapped[str] = mapped_column(String(240), nullable=False)
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    end_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
    restaurant: Mapped[Restaurant] = relationship(back_populates="meal_periods")


class DiningTable(Base):
    __tablename__ = "dining_tables"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "table_number", name="uq_restaurant_table_number"),
        CheckConstraint("capacity >= 1 AND capacity <= 30", name="ck_table_capacity"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    table_number: Mapped[str] = mapped_column(String(24), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=4)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    restaurant: Mapped[Restaurant] = relationship(back_populates="tables")


class StaffUser(Base):
    __tablename__ = "staff_users"
    __table_args__ = (
        CheckConstraint("role IN ('MANAGER', 'CASHIER', 'WAITER', 'KITCHEN')", name="ck_staff_role"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # MANAGER / CASHIER / WAITER / KITCHEN
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_on_duty: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint("email IS NOT NULL OR phone IS NOT NULL", name="ck_customer_contact_required"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), unique=True, index=True)
    preferred_ui_language: Mapped[str] = mapped_column(String(16), default="en-IN", nullable=False)
    preferred_voice_search_language: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    preferred_narration_language: Mapped[str] = mapped_column(String(16), default="en-IN", nullable=False)
    preferred_narration_voice: Mapped[str] = mapped_column(String(80), default="INDIAN_FEMALE", nullable=False)
    preferences_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    identifier: Mapped[str] = mapped_column(String(255), index=True)
    channel: Mapped[str] = mapped_column(String(12))
    customer_name: Mapped[str] = mapped_column(String(120))
    code_hash: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    consumed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MenuCategory(Base):
    __tablename__ = "menu_categories"
    __table_args__ = (
        CheckConstraint("food_type IN ('VEG', 'NON_VEG', 'BOTH')", name="ck_category_food_type"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    food_type: Mapped[str] = mapped_column(String(10), default="BOTH")  # VEG / NON_VEG / BOTH
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    restaurant: Mapped[Restaurant] = relationship(back_populates="categories")
    items: Mapped[list["MenuItem"]] = relationship(back_populates="category")


class MenuItem(Base):
    __tablename__ = "menu_items"
    __table_args__ = (
        CheckConstraint("price_paise IS NULL OR price_paise >= 0", name="ck_menu_price_nonnegative"),
        CheckConstraint("spice_level IS NULL OR (spice_level >= 0 AND spice_level <= 5)", name="ck_menu_spice_level"),
        CheckConstraint("food_type IN ('VEG', 'NON_VEG', 'UNVERIFIED')", name="ck_menu_food_type"),
        CheckConstraint("availability_status IN ('AVAILABLE', 'OUT_OF_STOCK', 'INACTIVE', 'DRAFT')", name="ck_menu_availability_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("menu_categories.id", ondelete="RESTRICT"), index=True)
    slug: Mapped[str] = mapped_column(String(160), default="", nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    chef_description: Mapped[str] = mapped_column(Text, default="")
    food_type: Mapped[str] = mapped_column(String(16), default="UNVERIFIED", nullable=False)  # VEG / NON_VEG / UNVERIFIED
    price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spice_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spice_profile: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_chef_signature: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ingredients: Mapped[str] = mapped_column(Text, default="[]")  # JSON-encoded array
    allergens: Mapped[str] = mapped_column(Text, default="[]")
    preparation_method: Mapped[str] = mapped_column(Text, default="", nullable=False)
    speciality: Mapped[str] = mapped_column(Text, default="", nullable=False)
    accompaniments: Mapped[str] = mapped_column(Text, default="[]", nullable=False)  # JSON-encoded array
    serving_information: Mapped[str] = mapped_column(Text, default="", nullable=False)
    nutrition_information: Mapped[str] = mapped_column(Text, default="", nullable=False)
    description_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    info_audit_status: Mapped[str] = mapped_column(String(40), default="COMPLETE", nullable=False)
    audit_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500))
    average_rating: Mapped[int] = mapped_column(Integer, default=0)  # hundredths: 450 = 4.50
    review_count: Mapped[int] = mapped_column(Integer, default=0)
    availability_status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False, index=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    archived_by_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    dietary_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ingredients_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    meal_periods: Mapped[str] = mapped_column(Text, default="[]", nullable=False)  # JSON list of period keys
    is_all_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
    restaurant: Mapped[Restaurant] = relationship(back_populates="items")
    category: Mapped[MenuCategory] = relationship(back_populates="items")
    variants: Mapped[list["MenuItemVariant"]] = relationship(
        back_populates="menu_item",
        cascade="all, delete-orphan",
        order_by="MenuItemVariant.display_order, MenuItemVariant.id",
    )


class MenuItemVariant(Base):
    __tablename__ = "menu_item_variants"
    __table_args__ = (
        UniqueConstraint("menu_item_id", "label", name="uq_menu_item_variant_label"),
        CheckConstraint("price_paise IS NULL OR price_paise >= 0", name="ck_variant_price_nonnegative"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    menu_item: Mapped[MenuItem] = relationship(back_populates="variants")


class DiningSession(Base):
    __tablename__ = "dining_sessions"
    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'CLOSED')", name="ck_dining_session_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("dining_tables.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(12), default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    participants: Mapped[list["SessionParticipant"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class SessionParticipant(Base):
    __tablename__ = "session_participants"
    __table_args__ = (UniqueConstraint("session_id", "customer_id", name="uq_session_customer"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("dining_sessions.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="CASCADE"), index=True)
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    session: Mapped[DiningSession] = relationship(back_populates="participants")


class CustomerOrder(Base):
    __tablename__ = "customer_orders"
    __table_args__ = (
        CheckConstraint("total_paise >= 0", name="ck_order_total_nonnegative"),
        CheckConstraint(
            "status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'SERVED', 'COMPLETED', 'CANCELLED')",
            name="ck_order_status",
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("dining_tables.id", ondelete="RESTRICT"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("dining_sessions.id", ondelete="RESTRICT"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="PLACED", index=True)
    total_paise: Mapped[int] = mapped_column(Integer, default=0)
    customer_note: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    preparing_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ready_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    served_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity >= 1 AND quantity <= 20", name="ck_order_item_quantity"),
        CheckConstraint("unit_price_paise >= 0 AND line_total_paise >= 0", name="ck_order_item_prices"),
        CheckConstraint("line_total_paise = unit_price_paise * quantity", name="ck_order_item_line_total"),
        CheckConstraint("food_type IN ('VEG', 'NON_VEG')", name="ck_order_item_food_type"),
        CheckConstraint(
            "status IN ('NEW', 'PLACED', 'ACCEPTED', 'PREPARING', 'READY', 'COMPLETED', 'CANCELLED')",
            name="ck_order_item_status",
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("customer_orders.id", ondelete="CASCADE"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="RESTRICT"), index=True)
    variant_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_name_snapshot: Mapped[str] = mapped_column(String(140), nullable=False)
    variant_label_snapshot: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    food_type: Mapped[str] = mapped_column(String(10), nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="PLACED", index=True)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    preparing_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ready_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    delivered_by_waiter_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"), nullable=True)
    order: Mapped[CustomerOrder] = relationship(back_populates="items")


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="ck_service_request_status",
        ),
        CheckConstraint(
            "request_type IN ('CALL_WAITER', 'WATER', 'EXTRA_PLATES', 'CUTLERY', 'BILL', 'ASK_ABOUT_ORDER', 'ASK_ABOUT_FOOD', 'OTHER')",
            name="ck_service_request_type",
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    table_id: Mapped[int] = mapped_column(ForeignKey("dining_tables.id", ondelete="RESTRICT"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("dining_sessions.id", ondelete="RESTRICT"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"), index=True)
    request_type: Mapped[str] = mapped_column(String(30), default="CALL_WAITER")
    note: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    assigned_waiter_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    in_progress_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class RestaurantTaxConfig(Base):
    __tablename__ = "restaurant_tax_configs"
    __table_args__ = (
        CheckConstraint("cgst_rate_bps >= 0 AND cgst_rate_bps <= 2800", name="ck_tax_cgst_range"),
        CheckConstraint("sgst_rate_bps >= 0 AND sgst_rate_bps <= 2800", name="ck_tax_sgst_range"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), unique=True, index=True)
    cgst_rate_bps: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    sgst_rate_bps: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    tax_inclusive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tax_label: Mapped[str] = mapped_column(String(80), default="Demo GST configuration", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow)


class FoodReview(Base):
    __tablename__ = "food_reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_food_review_rating"),
        CheckConstraint("spice_feedback IS NULL OR (spice_feedback >= 1 AND spice_feedback <= 5)", name="ck_food_review_spice"),
        UniqueConstraint("order_item_id", name="uq_food_review_order_item"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    order_item_id: Mapped[int | None] = mapped_column(ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True)
    reviewer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    spice_feedback: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str] = mapped_column(String(1200), default="", nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


Index("uq_one_open_session_per_table", DiningSession.restaurant_id, DiningSession.table_id, unique=True, postgresql_where=text("status = 'OPEN'"), sqlite_where=text("status = 'OPEN'"))
Index("ix_orders_restaurant_created", CustomerOrder.restaurant_id, CustomerOrder.created_at)
Index(
    "uq_order_customer_idempotency",
    CustomerOrder.customer_id,
    CustomerOrder.idempotency_key,
    unique=True,
    postgresql_where=text("idempotency_key IS NOT NULL"),
    sqlite_where=text("idempotency_key IS NOT NULL"),
)
Index("ix_requests_restaurant_status", ServiceRequest.restaurant_id, ServiceRequest.status)
Index(
    "uq_open_service_request",
    ServiceRequest.session_id,
    ServiceRequest.customer_id,
    ServiceRequest.request_type,
    unique=True,
    postgresql_where=text("status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS')"),
    sqlite_where=text("status IN ('PENDING', 'ACCEPTED', 'IN_PROGRESS')"),
)

Index("ix_staff_waiter_duty", StaffUser.restaurant_id, StaffUser.role, StaffUser.is_on_duty, StaffUser.is_active)
Index("ix_orders_restaurant_status_created", CustomerOrder.restaurant_id, CustomerOrder.status, CustomerOrder.created_at)
Index("ix_order_items_order_status", OrderItem.order_id, OrderItem.status)
Index("ix_service_requests_restaurant_status_created", ServiceRequest.restaurant_id, ServiceRequest.status, ServiceRequest.created_at)
Index("ix_menu_items_restaurant_status_archived", MenuItem.restaurant_id, MenuItem.availability_status, MenuItem.is_archived)


class MenuAvailabilityRequest(Base):
    __tablename__ = "menu_availability_requests"
    __table_args__ = (
        CheckConstraint("request_type IN ('MARK_UNAVAILABLE', 'REQUEST_REMOVAL')", name="ck_menu_req_type"),
        CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED')", name="ck_menu_req_status"),
        CheckConstraint("kitchen_section IN ('VEG', 'NON_VEG', 'ALL')", name="ck_menu_req_section"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    menu_item_id: Mapped[int] = mapped_column(ForeignKey("menu_items.id", ondelete="CASCADE"), index=True)
    requested_by_staff_id: Mapped[int] = mapped_column(ForeignKey("staff_users.id", ondelete="CASCADE"), index=True)
    reviewed_by_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    kitchen_section: Mapped[str] = mapped_column(String(16), default="ALL", nullable=False)
    request_type: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(String(140), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False, index=True)
    review_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class MenuAuditLog(Base):
    __tablename__ = "menu_audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(24), default="MENU", nullable=False)
    menu_item_id: Mapped[int | None] = mapped_column(ForeignKey("menu_items.id", ondelete="SET NULL"), index=True)
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    actor_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"), index=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(20), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "invoice_number", name="uq_restaurant_invoice_number"),
        CheckConstraint("subtotal_paise >= 0", name="ck_invoice_subtotal_nonneg"),
        CheckConstraint("discount_paise >= 0", name="ck_invoice_discount_nonneg"),
        CheckConstraint("additional_charge_paise >= 0", name="ck_invoice_charge_nonneg"),
        CheckConstraint("total_paise >= 0", name="ck_invoice_total_nonneg"),
        CheckConstraint("payment_status IN ('PENDING', 'PARTIAL', 'PAID', 'VOID')", name="ck_invoice_payment_status"),
        CheckConstraint("payment_method IN ('UNPAID', 'CASH', 'CARD', 'UPI', 'SPLIT')", name="ck_invoice_payment_method"),
        CheckConstraint("split_mode IN ('NONE', 'EQUAL', 'ITEM', 'CUSTOM')", name="ck_invoice_split_mode"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("dining_sessions.id", ondelete="SET NULL"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    table_number: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    restaurant_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    restaurant_display_name_snapshot: Mapped[str] = mapped_column(String(160), nullable=False)
    order_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    discount_label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    additional_charge_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    additional_charge_label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    cgst_rate_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    sgst_rate_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    cgst_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    sgst_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_label: Mapped[str] = mapped_column(String(80), nullable=False)
    tax_inclusive_snapshot: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    payment_status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(String(24), default="UNPAID", nullable=False)
    split_mode: Mapped[str] = mapped_column(String(16), default="NONE", nullable=False)
    created_by_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    created_by_name: Mapped[str] = mapped_column(String(120), nullable=False)
    paid_by_staff_id: Mapped[int | None] = mapped_column(ForeignKey("staff_users.id", ondelete="SET NULL"))
    paid_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    items: Mapped[list["InvoiceItem"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")
    splits: Mapped[list["InvoiceSplit"]] = relationship(back_populates="invoice", cascade="all, delete-orphan")


class InvoiceItem(Base):
    __tablename__ = "invoice_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    order_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    order_item_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    menu_item_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_name_snapshot: Mapped[str] = mapped_column(String(140), nullable=False)
    variant_label_snapshot: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    food_type: Mapped[str] = mapped_column(String(10), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    invoice: Mapped[Invoice] = relationship(back_populates="items")


class InvoiceSplit(Base):
    __tablename__ = "invoice_splits"
    __table_args__ = (
        CheckConstraint("amount_paise >= 0", name="ck_invoice_split_nonneg"),
        CheckConstraint("payment_status IN ('PENDING', 'PAID')", name="ck_invoice_split_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), index=True)
    payer_label: Mapped[str] = mapped_column(String(80), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_items_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    payment_status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)
    payment_method: Mapped[str] = mapped_column(String(24), default="UNPAID", nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    invoice: Mapped[Invoice] = relationship(back_populates="splits")


Index("ix_menu_requests_restaurant_status", MenuAvailabilityRequest.restaurant_id, MenuAvailabilityRequest.status, MenuAvailabilityRequest.created_at)
Index("ix_menu_audit_logs_restaurant_created", MenuAuditLog.restaurant_id, MenuAuditLog.created_at)
Index("ix_invoices_restaurant_created", Invoice.restaurant_id, Invoice.created_at)
Index(
    "uq_menu_item_restaurant_slug",
    MenuItem.restaurant_id,
    MenuItem.slug,
    unique=True,
    postgresql_where=text("slug != ''"),
    sqlite_where=text("slug != ''"),
)


class GuestPreference(Base):
    """Per-guest-session preferences isolated by opaque per-tab guest token."""

    __tablename__ = "guest_preferences"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    guest_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    restaurant_slug: Mapped[str] = mapped_column(String(100), default="", nullable=False)
    preferred_ui_language: Mapped[str] = mapped_column(String(16), default="en-IN", nullable=False)
    preferred_voice_search_language: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    preferred_narration_language: Mapped[str] = mapped_column(String(16), default="en-IN", nullable=False)
    preferred_narration_voice: Mapped[str] = mapped_column(String(80), default="INDIAN_FEMALE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False)


# High-frequency query path & integrity indexes synced with PostgreSQL schema and migrations.
Index("ix_otp_identifier_channel_created", OtpChallenge.identifier, OtpChallenge.channel, OtpChallenge.created_at)
Index("ix_menu_cat_rest_active_order", MenuCategory.restaurant_id, MenuCategory.is_active, MenuCategory.display_order)
Index("uq_menu_cat_rest_lower_name", MenuCategory.restaurant_id, func.lower(MenuCategory.name), unique=True)
Index("ix_orders_session_created", CustomerOrder.session_id, CustomerOrder.created_at)
Index("ix_orders_cust_rest_created", CustomerOrder.customer_id, CustomerOrder.restaurant_id, CustomerOrder.created_at)
Index("ix_service_req_session_cust_created", ServiceRequest.session_id, ServiceRequest.customer_id, ServiceRequest.created_at)
Index("ix_service_req_rest_created", ServiceRequest.restaurant_id, ServiceRequest.created_at)
Index("ix_food_reviews_rest_item_vis_created", FoodReview.restaurant_id, FoodReview.menu_item_id, FoodReview.is_visible, FoodReview.created_at)
Index("ix_invoices_rest_status_created", Invoice.restaurant_id, Invoice.payment_status, Invoice.created_at)
Index("ix_invoices_session_created", Invoice.session_id, Invoice.created_at)
