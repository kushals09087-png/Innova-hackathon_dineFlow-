"""DineFlow Pulse: Real database analytics & operational intelligence for Restaurant Managers.

Every metric is strictly derived from real persisted restaurant records (orders,
order item stage timestamps, invoices, verified dish reviews, kitchen alerts,
and QuickAssist service requests). When insufficient data exists for a metric,
explicit null/empty structures are returned — never fabricated or placeholder numbers.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload

from .meal_periods import VALID_PERIOD_KEYS, ensure_restaurant_meal_periods, minute_to_hhmm
from .models import (
    CustomerOrder,
    FoodReview,
    Invoice,
    MenuAvailabilityRequest,
    MenuCategory,
    MenuItem,
    Restaurant,
    ServiceRequest,
)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _local_dt(dt: datetime, tz: ZoneInfo) -> datetime:
    return _ensure_utc(dt).astimezone(tz)


def _classify_period(dt_utc: datetime, periods: list, tz: ZoneInfo) -> str:
    local = _local_dt(dt_utc, tz)
    minute = local.hour * 60 + local.minute
    for p in periods:
        if not getattr(p, "is_active", True):
            continue
        if p.start_minute < p.end_minute:
            if p.start_minute <= minute < p.end_minute:
                return p.period_key
        else:
            if minute >= p.start_minute or minute < p.end_minute:
                return p.period_key
    return "OFF_PEAK"


def compute_restaurant_pulse(
    db: Session,
    restaurant_id: int,
    range_key: str = "7d",
    start_date: date | None = None,
    end_date: date | None = None,
    period_filter: str = "ALL",
) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    tz = ZoneInfo(restaurant.timezone or "Asia/Kolkata")
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(tz)
    today_local = now_local.date()

    if range_key == "today":
        win_start_date = today_local
        win_end_date = today_local
    elif range_key == "7d":
        win_start_date = today_local - timedelta(days=6)
        win_end_date = today_local
    elif range_key == "30d":
        win_start_date = today_local - timedelta(days=29)
        win_end_date = today_local
    elif range_key == "custom":
        if start_date is None or end_date is None:
            raise HTTPException(
                status_code=422,
                detail="start_date and end_date are required when range is custom",
            )
        if start_date > end_date:
            raise HTTPException(status_code=422, detail="start_date cannot be after end_date")
        if (end_date - start_date).days > 366:
            raise HTTPException(status_code=422, detail="Custom analytics window cannot exceed 366 days")
        win_start_date = start_date
        win_end_date = end_date
    else:
        raise HTTPException(status_code=422, detail="range must be one of today, 7d, 30d, custom")

    normalized_period = (period_filter or "ALL").strip().upper()
    if normalized_period != "ALL" and normalized_period not in VALID_PERIOD_KEYS:
        raise HTTPException(status_code=422, detail="Invalid dining period filter")

    start_local_dt = datetime.combine(win_start_date, time.min, tzinfo=tz)
    end_local_dt = datetime.combine(win_end_date + timedelta(days=1), time.min, tzinfo=tz)
    start_utc = start_local_dt.astimezone(timezone.utc)
    end_utc = end_local_dt.astimezone(timezone.utc)

    periods_cfg = ensure_restaurant_meal_periods(db, restaurant.id)
    periods_sorted = sorted(periods_cfg, key=lambda p: p.display_order)

    # Fetch restaurant-scoped orders in range
    raw_orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(
            CustomerOrder.restaurant_id == restaurant_id,
            CustomerOrder.created_at >= start_utc,
            CustomerOrder.created_at < end_utc,
        )
        .order_by(CustomerOrder.created_at.asc())
        .all()
    )

    orders: list[tuple[CustomerOrder, str]] = []
    for order in raw_orders:
        p_key = _classify_period(order.created_at, periods_sorted, tz)
        if normalized_period == "ALL" or p_key == normalized_period:
            orders.append((order, p_key))

    # Fetch non-void invoices in range
    raw_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.restaurant_id == restaurant_id,
            Invoice.payment_status != "VOID",
            Invoice.created_at >= start_utc,
            Invoice.created_at < end_utc,
        )
        .order_by(Invoice.created_at.asc())
        .all()
    )
    invoices = [
        inv
        for inv in raw_invoices
        if normalized_period == "ALL"
        or _classify_period(inv.created_at, periods_sorted, tz) == normalized_period
    ]

    # Fetch service requests in range
    raw_requests = (
        db.query(ServiceRequest)
        .filter(
            ServiceRequest.restaurant_id == restaurant_id,
            ServiceRequest.created_at >= start_utc,
            ServiceRequest.created_at < end_utc,
        )
        .all()
    )
    requests = [
        req
        for req in raw_requests
        if normalized_period == "ALL"
        or _classify_period(req.created_at, periods_sorted, tz) == normalized_period
    ]

    # Fetch verified visible reviews in range
    raw_reviews = (
        db.query(FoodReview, MenuItem.name, MenuItem.food_type)
        .join(MenuItem, MenuItem.id == FoodReview.menu_item_id)
        .filter(
            FoodReview.restaurant_id == restaurant_id,
            FoodReview.is_verified.is_(True),
            FoodReview.is_visible.is_(True),
            FoodReview.created_at >= start_utc,
            FoodReview.created_at < end_utc,
        )
        .order_by(FoodReview.created_at.desc())
        .all()
    )
    reviews = [
        (rev, dish_name, food_type)
        for rev, dish_name, food_type in raw_reviews
        if normalized_period == "ALL"
        or _classify_period(rev.created_at, periods_sorted, tz) == normalized_period
    ]

    # ── 1. SALES OVERVIEW ──
    non_cancelled_orders = [o for o, _ in orders if o.status != "CANCELLED"]
    completed_orders = [o for o, _ in orders if o.status in ("SERVED", "COMPLETED")]
    cancelled_orders = [o for o, _ in orders if o.status == "CANCELLED"]
    total_orders = len(non_cancelled_orders)
    gross_order_value_paise = sum(int(o.total_paise) for o in non_cancelled_orders)
    paid_invoice_revenue_paise = sum(
        int(inv.total_paise) for inv in invoices if inv.payment_status == "PAID"
    )
    pending_invoice_revenue_paise = sum(
        int(inv.total_paise) for inv in invoices if inv.payment_status in ("PENDING", "PARTIAL")
    )
    avg_order_value_paise = (
        round(gross_order_value_paise / total_orders) if total_orders > 0 else None
    )

    daily_map: dict[date, dict] = {}
    cursor_day = win_start_date
    while cursor_day <= win_end_date:
        daily_map[cursor_day] = {
            "date": cursor_day.isoformat(),
            "label": cursor_day.strftime("%d %b"),
            "orders_count": 0,
            "completed_orders": 0,
            "gross_order_value_paise": 0,
            "paid_revenue_paise": 0,
        }
        cursor_day += timedelta(days=1)

    hourly_map: dict[int, dict] = {
        h: {"hour": h, "label": f"{h:02d}:00", "orders_count": 0, "gross_revenue_paise": 0}
        for h in range(24)
    }

    veg_items_qty = 0
    non_veg_items_qty = 0
    veg_revenue_paise = 0
    non_veg_revenue_paise = 0

    for order in non_cancelled_orders:
        local = _local_dt(order.created_at, tz)
        d = local.date()
        if d in daily_map:
            daily_map[d]["orders_count"] += 1
            if order.status in ("SERVED", "COMPLETED"):
                daily_map[d]["completed_orders"] += 1
            daily_map[d]["gross_order_value_paise"] += int(order.total_paise)
        hourly_map[local.hour]["orders_count"] += 1
        hourly_map[local.hour]["gross_revenue_paise"] += int(order.total_paise)

        for item in order.items:
            if item.status == "CANCELLED":
                continue
            if item.food_type == "VEG":
                veg_items_qty += int(item.quantity)
                veg_revenue_paise += int(item.line_total_paise)
            else:
                non_veg_items_qty += int(item.quantity)
                non_veg_revenue_paise += int(item.line_total_paise)

    for inv in invoices:
        if inv.payment_status == "PAID":
            inv_day = _local_dt(inv.created_at, tz).date()
            if inv_day in daily_map:
                daily_map[inv_day]["paid_revenue_paise"] += int(inv.total_paise)

    # ── 2. FOOD PERFORMANCE ──
    menu_rows = (
        db.query(MenuItem, MenuCategory.name)
        .join(MenuCategory, MenuCategory.id == MenuItem.category_id)
        .filter(MenuItem.restaurant_id == restaurant_id)
        .all()
    )
    menu_lookup = {
        item.id: (item, cat_name) for item, cat_name in menu_rows
    }

    dish_sales: dict[int, dict] = {}
    category_sales: dict[str, dict] = defaultdict(
        lambda: {"category_name": "", "quantity_sold": 0, "revenue_paise": 0}
    )
    for order in non_cancelled_orders:
        for line in order.items:
            if line.status == "CANCELLED":
                continue
            menu_info = menu_lookup.get(line.menu_item_id)
            cat_name = menu_info[1] if menu_info else "Menu"
            menu_item_obj = menu_info[0] if menu_info else None
            entry = dish_sales.setdefault(
                line.menu_item_id,
                {
                    "menu_item_id": line.menu_item_id,
                    "name": line.item_name_snapshot,
                    "food_type": line.food_type,
                    "category_name": cat_name,
                    "quantity_sold": 0,
                    "revenue_paise": 0,
                    "average_rating": round(menu_item_obj.average_rating / 100, 2)
                    if menu_item_obj and menu_item_obj.review_count > 0
                    else None,
                    "review_count": menu_item_obj.review_count if menu_item_obj else 0,
                },
            )
            entry["quantity_sold"] += int(line.quantity)
            entry["revenue_paise"] += int(line.line_total_paise)

            cat_entry = category_sales[cat_name]
            cat_entry["category_name"] = cat_name
            cat_entry["quantity_sold"] += int(line.quantity)
            cat_entry["revenue_paise"] += int(line.line_total_paise)

    top_ordered_dishes = sorted(
        dish_sales.values(),
        key=lambda d: (d["quantity_sold"], d["revenue_paise"]),
        reverse=True,
    )[:8]

    rated_menu_items = [
        {
            "menu_item_id": item.id,
            "name": item.name,
            "food_type": item.food_type,
            "category_name": cat_name,
            "average_rating": round(item.average_rating / 100, 2),
            "review_count": int(item.review_count),
        }
        for item, cat_name in menu_rows
        if not item.is_archived and item.review_count > 0
    ]
    highest_rated_dishes = sorted(
        rated_menu_items,
        key=lambda d: (d["average_rating"], d["review_count"]),
        reverse=True,
    )[:6]

    low_rated_feedback_dishes = sorted(
        [d for d in rated_menu_items if d["average_rating"] <= 3.0],
        key=lambda d: (d["average_rating"], -d["review_count"]),
    )[:6]

    # Frequently unavailable items via real MenuAvailabilityRequest alerts
    avail_rows = (
        db.query(MenuAvailabilityRequest, MenuItem.name, MenuItem.availability_status, MenuItem.food_type)
        .join(MenuItem, MenuItem.id == MenuAvailabilityRequest.menu_item_id)
        .filter(
            MenuAvailabilityRequest.restaurant_id == restaurant_id,
            MenuAvailabilityRequest.created_at >= start_utc,
            MenuAvailabilityRequest.created_at < end_utc,
        )
        .all()
    )
    unavail_counts: dict[int, dict] = {}
    for req_row, dish_name, current_status, food_type in avail_rows:
        slot = unavail_counts.setdefault(
            req_row.menu_item_id,
            {
                "menu_item_id": req_row.menu_item_id,
                "name": dish_name,
                "food_type": food_type,
                "current_status": current_status,
                "unavailable_events": 0,
            },
        )
        slot["unavailable_events"] += 1
    frequently_unavailable_dishes = sorted(
        unavail_counts.values(),
        key=lambda d: d["unavailable_events"],
        reverse=True,
    )[:6]

    category_breakdown = sorted(
        category_sales.values(),
        key=lambda c: c["revenue_paise"],
        reverse=True,
    )

    # ── 3. RESTAURANT OPERATIONS ──
    prep_durations: list[float] = []
    for order in non_cancelled_orders:
        order_ready = _ensure_utc(order.ready_at)
        order_start = _ensure_utc(order.preparing_at or order.accepted_at or order.created_at)
        if order_ready and order_start and order_ready >= order_start:
            prep_durations.append((order_ready - order_start).total_seconds())
        else:
            # Fall back to item-level prep timestamps if individual items finished prep
            for line in order.items:
                if line.status == "CANCELLED":
                    continue
                l_ready = _ensure_utc(line.ready_at)
                l_start = _ensure_utc(line.preparing_at or line.accepted_at or order.created_at)
                if l_ready and l_start and l_ready >= l_start:
                    prep_durations.append((l_ready - l_start).total_seconds())

    avg_kitchen_prep_seconds = (
        round(sum(prep_durations) / len(prep_durations)) if prep_durations else None
    )

    waiter_resp_durations: list[float] = []
    req_by_type: dict[str, int] = defaultdict(int)
    pending_requests = 0
    completed_requests = 0
    for req in requests:
        req_by_type[req.request_type] += 1
        if req.status in ("PENDING", "ACCEPTED", "IN_PROGRESS"):
            pending_requests += 1
        elif req.status == "COMPLETED":
            completed_requests += 1
        acc = _ensure_utc(req.accepted_at)
        crt = _ensure_utc(req.created_at)
        if acc and crt and acc >= crt:
            waiter_resp_durations.append((acc - crt).total_seconds())

    avg_waiter_response_seconds = (
        round(sum(waiter_resp_durations) / len(waiter_resp_durations))
        if waiter_resp_durations
        else None
    )

    status_counts = defaultdict(int)
    for order, _ in orders:
        key = "placed" if order.status in ("NEW", "PLACED") else order.status.lower()
        status_counts[key] += 1

    # ── 4. CUSTOMER EXPERIENCE ──
    verified_reviews_count = len(reviews)
    avg_customer_rating = (
        round(sum(rev.rating for rev, _, _ in reviews) / verified_reviews_count, 2)
        if verified_reviews_count > 0
        else None
    )
    star_counts = {stars: 0 for stars in range(1, 6)}
    reviewed_order_item_ids: set[int] = set()
    for rev, _, _ in reviews:
        star_counts[rev.rating] = star_counts.get(rev.rating, 0) + 1
        if rev.order_item_id:
            reviewed_order_item_ids.add(rev.order_item_id)

    total_eligible_items = sum(
        1 for o in non_cancelled_orders for line in o.items if line.status != "CANCELLED"
    )
    review_participation_percent = (
        round((len(reviewed_order_item_ids) / total_eligible_items) * 100, 1)
        if total_eligible_items > 0
        else None
    )

    # ── 5. TIME-BASED INSIGHTS ──
    period_buckets: dict[str, dict] = {
        p.period_key: {
            "period_key": p.period_key,
            "label": p.label,
            "start_time": minute_to_hhmm(p.start_minute),
            "end_time": minute_to_hhmm(p.end_minute),
            "orders_count": 0,
            "completed_orders_count": 0,
            "gross_revenue_paise": 0,
            "service_requests_count": 0,
            "share_percent": 0.0,
        }
        for p in periods_sorted
    }
    for order, p_key in orders:
        if order.status == "CANCELLED":
            continue
        if p_key in period_buckets:
            period_buckets[p_key]["orders_count"] += 1
            if order.status in ("SERVED", "COMPLETED"):
                period_buckets[p_key]["completed_orders_count"] += 1
            period_buckets[p_key]["gross_revenue_paise"] += int(order.total_paise)
    for req in requests:
        rp = _classify_period(req.created_at, periods_sorted, tz)
        if rp in period_buckets:
            period_buckets[rp]["service_requests_count"] += 1

    period_insights_list = list(period_buckets.values())
    if total_orders > 0:
        for p_item in period_insights_list:
            p_item["share_percent"] = round((p_item["orders_count"] / total_orders) * 100, 1)

    non_zero_periods = [p for p in period_insights_list if p["orders_count"] > 0]
    busiest_period = (
        max(non_zero_periods, key=lambda p: (p["orders_count"], p["gross_revenue_paise"]))
        if non_zero_periods
        else None
    )

    has_sufficient_data = total_orders > 0 or len(invoices) > 0 or len(requests) > 0

    return {
        "range": range_key,
        "period_filter": normalized_period,
        "start_date": win_start_date.isoformat(),
        "end_date": win_end_date.isoformat(),
        "timezone": restaurant.timezone,
        "has_sufficient_data": has_sufficient_data,
        "empty_message": (
            None
            if has_sufficient_data
            else "Not enough completed orders to display this trend yet."
        ),
        "sales_overview": {
            "total_orders": total_orders,
            "completed_orders_count": len(completed_orders),
            "cancelled_orders_count": len(cancelled_orders),
            "gross_order_value_paise": gross_order_value_paise,
            "paid_invoice_revenue_paise": paid_invoice_revenue_paise,
            "pending_invoice_revenue_paise": pending_invoice_revenue_paise,
            "average_order_value_paise": avg_order_value_paise,
            "daily_trend": list(daily_map.values()),
            "veg_vs_non_veg": {
                "veg_items": veg_items_qty,
                "non_veg_items": non_veg_items_qty,
                "veg_revenue_paise": veg_revenue_paise,
                "non_veg_revenue_paise": non_veg_revenue_paise,
            },
        },
        "food_performance": {
            "top_ordered_dishes": top_ordered_dishes,
            "highest_rated_dishes": highest_rated_dishes,
            "low_rated_feedback_dishes": low_rated_feedback_dishes,
            "frequently_unavailable_dishes": frequently_unavailable_dishes,
            "category_breakdown": category_breakdown,
        },
        "operations": {
            "avg_kitchen_prep_seconds": avg_kitchen_prep_seconds,
            "prep_sample_size": len(prep_durations),
            "avg_waiter_response_seconds": avg_waiter_response_seconds,
            "waiter_response_sample_size": len(waiter_resp_durations),
            "service_requests_total": len(requests),
            "service_requests_pending": pending_requests,
            "service_requests_completed": completed_requests,
            "service_requests_by_type": [
                {
                    "request_type": r_type,
                    "label": r_type.replace("_", " ").title(),
                    "count": cnt,
                }
                for r_type, cnt in sorted(req_by_type.items(), key=lambda kv: kv[1], reverse=True)
            ],
            "order_status_breakdown": {
                "placed": status_counts["placed"],
                "accepted": status_counts["accepted"],
                "preparing": status_counts["preparing"],
                "ready": status_counts["ready"],
                "served": status_counts["served"],
                "completed": status_counts["completed"],
                "cancelled": status_counts["cancelled"],
            },
        },
        "customer_experience": {
            "verified_reviews_count": verified_reviews_count,
            "average_rating": avg_customer_rating,
            "review_participation_percent": review_participation_percent,
            "rating_distribution": [
                {"stars": s, "count": star_counts[s]} for s in range(5, 0, -1)
            ],
            "recent_verified_reviews": [
                {
                    "id": rev.id,
                    "dish_name": dish_name,
                    "food_type": food_type,
                    "reviewer_name": rev.reviewer_name,
                    "rating": rev.rating,
                    "spice_feedback": rev.spice_feedback,
                    "comment": rev.comment,
                    "created_at": rev.created_at,
                }
                for rev, dish_name, food_type in reviews[:8]
            ],
        },
        "time_based_insights": {
            "periods": period_insights_list,
            "busiest_period": busiest_period,
            "hourly_distribution": list(hourly_map.values()),
        },
    }
