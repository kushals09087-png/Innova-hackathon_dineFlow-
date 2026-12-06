from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..audit import record_menu_audit
from ..database import get_db
from ..dependencies import Actor, require_roles
from ..models import (
    CustomerOrder,
    DiningTable,
    Invoice,
    InvoiceItem,
    InvoiceSplit,
    Restaurant,
    RestaurantTaxConfig,
    StaffUser,
)
from ..money import compute_tax_breakdown, distribute_equal_paise, distribute_weighted_paise
from ..realtime import customer_hub, staff_hub
from ..schemas import (
    InvoiceCreateIn,
    InvoicePaymentUpdateIn,
    InvoiceSplitsUpdateIn,
    SplitAllocationItemIn,
)

router = APIRouter(prefix="/billing", tags=["cashier and manager billing"])


def _safe_json_ids(raw: str | None) -> list[int]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [int(x) for x in parsed]
    except (ValueError, TypeError):
        pass
    return []


def serialise_invoice(invoice: Invoice) -> dict:
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "session_id": invoice.session_id,
        "table_number": invoice.table_number,
        "restaurant_name": invoice.restaurant_name_snapshot,
        "restaurant_display_name": invoice.restaurant_display_name_snapshot,
        "order_ids": _safe_json_ids(invoice.order_ids_json),
        "subtotal_paise": invoice.subtotal_paise,
        "discount_paise": invoice.discount_paise,
        "discount_label": invoice.discount_label,
        "additional_charge_paise": invoice.additional_charge_paise,
        "additional_charge_label": invoice.additional_charge_label,
        "cgst_rate_bps": invoice.cgst_rate_bps,
        "sgst_rate_bps": invoice.sgst_rate_bps,
        "cgst_paise": invoice.cgst_paise,
        "sgst_paise": invoice.sgst_paise,
        "tax_label": invoice.tax_label,
        "tax_inclusive": bool(invoice.tax_inclusive_snapshot),
        "total_paise": invoice.total_paise,
        "payment_status": invoice.payment_status,
        "payment_method": invoice.payment_method,
        "split_mode": invoice.split_mode,
        "created_by_name": invoice.created_by_name,
        "paid_at": invoice.paid_at,
        "created_at": invoice.created_at,
        "notes": invoice.notes,
        "items": [
            {
                "id": item.id,
                "order_id": item.order_id,
                "order_item_id": item.order_item_id,
                "menu_item_id": item.menu_item_id,
                "item_name": item.item_name_snapshot,
                "variant_label": item.variant_label_snapshot or "",
                "food_type": item.food_type,
                "quantity": item.quantity,
                "unit_price_paise": item.unit_price_paise,
                "line_total_paise": item.line_total_paise,
            }
            for item in invoice.items
        ],
        "splits": [
            {
                "id": split.id,
                "payer_label": split.payer_label,
                "amount_paise": split.amount_paise,
                "allocated_item_ids": _safe_json_ids(split.allocated_items_json),
                "payment_status": split.payment_status,
                "payment_method": split.payment_method,
                "paid_at": split.paid_at,
            }
            for split in invoice.splits
        ],
    }


def _build_validated_splits(
    *,
    split_mode: str,
    split_count: int | None,
    splits_in: list[SplitAllocationItemIn],
    total_paise: int,
    billable_item_totals: dict[int, int] | None,
    mark_all_paid: bool,
    payment_method: str,
    now: datetime,
) -> list[InvoiceSplit]:
    if split_mode == "NONE":
        return []

    if split_mode == "EQUAL":
        count = split_count or (len(splits_in) if len(splits_in) >= 2 else 2)
        if count < 2 or count > 30:
            raise HTTPException(status_code=422, detail="Equal bill split requires between 2 and 30 guests")
        shares = distribute_equal_paise(total_paise, count)
        rows: list[InvoiceSplit] = []
        for idx, share in enumerate(shares):
            label = splits_in[idx].payer_label if idx < len(splits_in) else f"Guest {idx + 1}"
            rows.append(
                InvoiceSplit(
                    payer_label=label,
                    amount_paise=share,
                    allocated_items_json="[]",
                    payment_status="PAID" if mark_all_paid else "PENDING",
                    payment_method=payment_method if mark_all_paid else "UNPAID",
                    paid_at=now if mark_all_paid else None,
                )
            )
        return rows

    if len(splits_in) < 2:
        raise HTTPException(status_code=422, detail=f"{split_mode.title()} split requires at least 2 split allocations")

    if split_mode == "ITEM" and billable_item_totals:
        all_assigned_ids = [oid for entry in splits_in for oid in entry.order_item_ids]
        if not all_assigned_ids:
            raise HTTPException(status_code=422, detail="Assign all billable order items across the split shares")
        if len(all_assigned_ids) != len(set(all_assigned_ids)):
            raise HTTPException(status_code=422, detail="Each order item can belong to only one payer share")
        invalid_ids = [oid for oid in all_assigned_ids if oid not in billable_item_totals]
        if invalid_ids:
            raise HTTPException(status_code=422, detail="Split allocation references items not on this invoice")
        if set(all_assigned_ids) != set(billable_item_totals.keys()):
            raise HTTPException(status_code=422, detail="Assign all billable order items across the split shares")
        weights = [sum(billable_item_totals[oid] for oid in entry.order_item_ids) for entry in splits_in]
        expected_shares = distribute_weighted_paise(total_paise, weights)
        submitted_sum = sum(entry.amount_paise for entry in splits_in)
        if submitted_sum != total_paise:
            raise HTTPException(
                status_code=422,
                detail=f"Item split allocations ({submitted_sum} paise) must equal the invoice total ({total_paise} paise)",
            )
        # Accept server-computed shares when difference is within 1 paise rounding per share
        if any(abs(entry.amount_paise - exp) > 1 for entry, exp in zip(splits_in, expected_shares)):
            raise HTTPException(
                status_code=422,
                detail="Item split amounts do not match the selected item weights",
            )

    allocated_sum = sum(entry.amount_paise for entry in splits_in)
    if allocated_sum != total_paise:
        raise HTTPException(
            status_code=422,
            detail=f"Split allocations ({allocated_sum} paise) must equal the invoice total ({total_paise} paise) with no rounding discrepancy",
        )
    return [
        InvoiceSplit(
            payer_label=entry.payer_label,
            amount_paise=entry.amount_paise,
            allocated_items_json=json.dumps(entry.order_item_ids),
            payment_status="PAID" if mark_all_paid else "PENDING",
            payment_method=payment_method if mark_all_paid else "UNPAID",
            paid_at=now if mark_all_paid else None,
        )
        for entry in splits_in
    ]


@router.get("/tax-config")
def get_billing_tax_config(
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=actor.restaurant_id).first()
    if not config:
        return {
            "cgst_rate_bps": 0,
            "sgst_rate_bps": 0,
            "tax_inclusive": False,
            "tax_label": "Tax configuration not set",
            "is_demo": False,
        }
    return {
        "cgst_rate_bps": config.cgst_rate_bps,
        "sgst_rate_bps": config.sgst_rate_bps,
        "tax_inclusive": bool(config.tax_inclusive),
        "tax_label": config.tax_label,
        "is_demo": "demo" in config.tax_label.casefold(),
    }


@router.get("/orders")
def list_billable_orders(
    q: str = Query(default="", max_length=64),
    limit: int = Query(default=120, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    term = q.strip().lstrip("#").casefold()
    query = (
        db.query(CustomerOrder, DiningTable.table_number)
        .join(DiningTable, DiningTable.id == CustomerOrder.table_id)
        .options(selectinload(CustomerOrder.items))
        .filter(
            CustomerOrder.restaurant_id == actor.restaurant_id,
            CustomerOrder.status != "CANCELLED",
        )
    )
    if term:
        if term.isdigit():
            query = query.filter(
                (CustomerOrder.id == int(term)) | DiningTable.table_number.ilike(f"%{term}%")
            )
        else:
            query = query.filter(DiningTable.table_number.ilike(f"%{term}%"))

    rows = (
        query.order_by(CustomerOrder.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    if not rows:
        return []

    order_ids = [order.id for order, _ in rows]
    billed_map: dict[int, tuple[int, str, str]] = {}
    invoice_links = (
        db.query(InvoiceItem.order_id, Invoice.id, Invoice.invoice_number, Invoice.payment_status)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .filter(
            Invoice.restaurant_id == actor.restaurant_id,
            Invoice.payment_status != "VOID",
            InvoiceItem.order_id.in_(order_ids),
        )
        .all()
    )
    for order_id, inv_id, inv_num, pay_status in invoice_links:
        billed_map[order_id] = (inv_id, inv_num, pay_status)

    results = []
    for order, table_num in rows:
        active_items = [line for line in order.items if line.status != "CANCELLED"]
        if not active_items:
            continue
        billed = billed_map.get(order.id)
        results.append(
            {
                "id": order.id,
                "session_id": order.session_id,
                "table_number": table_num,
                "status": order.status,
                "total_paise": sum(int(line.line_total_paise) for line in active_items),
                "customer_note": order.customer_note,
                "created_at": order.created_at,
                "is_billed": billed is not None,
                "invoice_id": billed[0] if billed else None,
                "invoice_number": billed[1] if billed else None,
                "invoice_payment_status": billed[2] if billed else None,
                "items": [
                    {
                        "id": line.id,
                        "menu_item_id": line.menu_item_id,
                        "variant_id": line.variant_id,
                        "variant_label": line.variant_label_snapshot or "",
                        "item_name": line.item_name_snapshot,
                        "food_type": line.food_type,
                        "quantity": line.quantity,
                        "unit_price_paise": line.unit_price_paise,
                        "line_total_paise": line.line_total_paise,
                        "status": line.status,
                    }
                    for line in active_items
                ],
            }
        )
    return results


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
async def create_invoice(
    payload: InvoiceCreateIn,
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    unique_order_ids = list(dict.fromkeys(payload.order_ids))
    orders = (
        db.query(CustomerOrder)
        .options(selectinload(CustomerOrder.items))
        .filter(
            CustomerOrder.id.in_(unique_order_ids),
            CustomerOrder.restaurant_id == actor.restaurant_id,
            CustomerOrder.status != "CANCELLED",
        )
        .all()
    )
    if len(orders) != len(unique_order_ids):
        raise HTTPException(status_code=404, detail="One or more selected orders could not be billed")

    table_ids = {order.table_id for order in orders}
    if len(table_ids) != 1:
        raise HTTPException(status_code=422, detail="Combine only orders belonging to the same table onto one invoice")

    already_billed = (
        db.query(InvoiceItem.order_id, Invoice.invoice_number)
        .join(Invoice, Invoice.id == InvoiceItem.invoice_id)
        .filter(
            Invoice.restaurant_id == actor.restaurant_id,
            Invoice.payment_status != "VOID",
            InvoiceItem.order_id.in_(unique_order_ids),
        )
        .first()
    )
    if already_billed:
        raise HTTPException(
            status_code=409,
            detail=f"Order #{already_billed[0]} is already included on invoice {already_billed[1]}",
        )

    billable_lines: list[tuple[CustomerOrder, object]] = []
    subtotal_paise = 0
    for order in orders:
        for line in order.items:
            if line.status != "CANCELLED":
                billable_lines.append((order, line))
                subtotal_paise += int(line.line_total_paise)

    if not billable_lines:
        raise HTTPException(status_code=409, detail="Selected orders contain no billable items")

    if payload.discount_paise > subtotal_paise:
        raise HTTPException(status_code=422, detail="Discount cannot exceed the order subtotal")

    config = db.query(RestaurantTaxConfig).filter_by(restaurant_id=actor.restaurant_id).first()
    cgst_bps = config.cgst_rate_bps if config else 0
    sgst_bps = config.sgst_rate_bps if config else 0
    tax_inclusive = bool(config.tax_inclusive) if config else False
    tax_calc = compute_tax_breakdown(
        subtotal_paise=subtotal_paise,
        discount_paise=payload.discount_paise,
        additional_charge_paise=payload.additional_charge_paise,
        cgst_rate_bps=cgst_bps,
        sgst_rate_bps=sgst_bps,
        tax_inclusive=tax_inclusive,
    )
    cgst_paise = tax_calc["cgst_paise"]
    sgst_paise = tax_calc["sgst_paise"]
    total_paise = tax_calc["total_paise"]

    restaurant = db.get(Restaurant, actor.restaurant_id)
    table = db.get(DiningTable, orders[0].table_id)
    staff_user = db.get(StaffUser, actor.subject_id)
    existing_count = db.query(func.count(Invoice.id)).filter_by(restaurant_id=actor.restaurant_id).scalar() or 0
    invoice_number = f"DF-{existing_count + 1:05d}"
    while db.query(Invoice.id).filter_by(restaurant_id=actor.restaurant_id, invoice_number=invoice_number).first():
        existing_count += 1
        invoice_number = f"DF-{existing_count + 1:05d}"

    now = datetime.now(timezone.utc)
    payment_method = payload.payment_method
    if payload.mark_paid and payment_method == "UNPAID":
        payment_method = "CASH"

    billable_item_totals = {line.id: int(line.line_total_paise) for _, line in billable_lines}
    split_rows = _build_validated_splits(
        split_mode=payload.split_mode,
        split_count=payload.split_count,
        splits_in=payload.splits,
        total_paise=total_paise,
        billable_item_totals=billable_item_totals,
        mark_all_paid=payload.mark_paid,
        payment_method=payment_method,
        now=now,
    )

    invoice = Invoice(
        restaurant_id=actor.restaurant_id,
        session_id=orders[0].session_id,
        invoice_number=invoice_number,
        table_number=table.table_number if table else "—",
        restaurant_name_snapshot=restaurant.name if restaurant else "DineFlow Restaurant",
        restaurant_display_name_snapshot=(restaurant.display_name or restaurant.name) if restaurant else "DineFlow Restaurant",
        order_ids_json=json.dumps(unique_order_ids),
        subtotal_paise=subtotal_paise,
        discount_paise=payload.discount_paise,
        discount_label=payload.discount_label,
        additional_charge_paise=payload.additional_charge_paise,
        additional_charge_label=payload.additional_charge_label,
        cgst_rate_bps=cgst_bps,
        sgst_rate_bps=sgst_bps,
        cgst_paise=cgst_paise,
        sgst_paise=sgst_paise,
        tax_label=config.tax_label if config else "Tax configuration not set",
        tax_inclusive_snapshot=tax_inclusive,
        total_paise=total_paise,
        payment_status="PAID" if payload.mark_paid else "PENDING",
        payment_method=payment_method if payload.mark_paid else "UNPAID",
        split_mode=payload.split_mode,
        created_by_staff_id=actor.subject_id,
        created_by_name=staff_user.name if staff_user else actor.role.title(),
        paid_by_staff_id=actor.subject_id if payload.mark_paid else None,
        paid_at=now if payload.mark_paid else None,
        notes=payload.notes,
    )
    for order, line in billable_lines:
        invoice.items.append(
            InvoiceItem(
                order_id=order.id,
                order_item_id=line.id,
                menu_item_id=line.menu_item_id,
                item_name_snapshot=line.item_name_snapshot,
                variant_label_snapshot=line.variant_label_snapshot or "",
                food_type=line.food_type,
                quantity=line.quantity,
                unit_price_paise=line.unit_price_paise,
                line_total_paise=line.line_total_paise,
            )
        )
    invoice.splits.extend(split_rows)

    db.add(invoice)
    db.flush()
    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        entity_type="BILLING",
        menu_item_id=None,
        item_name=f"Invoice {invoice.invoice_number} (Table {invoice.table_number})",
        actor_user=staff_user,
        actor_role=actor.role,
        action="INVOICE_CREATED",
        details=f"Total: ₹{invoice.total_paise / 100:.2f} | Status: {invoice.payment_status} | Orders: {unique_order_ids}",
    )
    completed_session_ids: set[int] = set()
    if invoice.payment_status == "PAID":
        linked_orders = (
            db.query(CustomerOrder)
            .filter(CustomerOrder.id.in_(unique_order_ids), CustomerOrder.restaurant_id == actor.restaurant_id)
            .all()
        )
        for linked in linked_orders:
            if linked.status == "SERVED":
                linked.status = "COMPLETED"
                if linked.completed_at is None:
                    linked.completed_at = now
                linked.updated_at = now
                completed_session_ids.add(linked.session_id)
    db.commit()
    db.refresh(invoice)

    for sid in completed_session_ids:
        await customer_hub.broadcast(sid, {"type": "ORDER_STATUS_UPDATED", "order_status": "COMPLETED"})

    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "INVOICE_CREATED", "invoice_id": invoice.id, "invoice_number": invoice.invoice_number, "table_number": invoice.table_number},
        roles={"MANAGER", "CASHIER"},
    )
    return serialise_invoice(invoice)


@router.get("/invoices")
def list_invoices(
    q: str = Query(default="", max_length=64),
    payment_status: str | None = Query(default=None, pattern="^(PENDING|PARTIAL|PAID|VOID)$"),
    limit: int = Query(default=150, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    query = (
        db.query(Invoice)
        .options(selectinload(Invoice.items), selectinload(Invoice.splits))
        .filter(Invoice.restaurant_id == actor.restaurant_id)
    )
    if payment_status:
        query = query.filter(Invoice.payment_status == payment_status)
    term = q.strip()
    if term:
        like_term = f"%{term}%"
        query = query.filter(
            Invoice.invoice_number.ilike(like_term)
            | Invoice.table_number.ilike(like_term)
            | Invoice.order_ids_json.ilike(like_term)
        )
    rows = query.order_by(Invoice.created_at.desc()).offset(offset).limit(limit).all()
    return [serialise_invoice(inv) for inv in rows]


@router.get("/invoices/{invoice_id}")
def get_invoice(
    invoice_id: int,
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    invoice = (
        db.query(Invoice)
        .options(selectinload(Invoice.items), selectinload(Invoice.splits))
        .filter_by(id=invoice_id, restaurant_id=actor.restaurant_id)
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return serialise_invoice(invoice)


@router.patch("/invoices/{invoice_id}/payment")
async def update_invoice_payment(
    invoice_id: int,
    payload: InvoicePaymentUpdateIn,
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    invoice = (
        db.query(Invoice)
        .options(selectinload(Invoice.items), selectinload(Invoice.splits))
        .filter_by(id=invoice_id, restaurant_id=actor.restaurant_id)
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.payment_status == "VOID":
        raise HTTPException(status_code=409, detail="Void invoices cannot accept payment updates")

    now = datetime.now(timezone.utc)
    staff_user = db.get(StaffUser, actor.subject_id)

    if payload.split_id is not None:
        split = next((s for s in invoice.splits if s.id == payload.split_id), None)
        if not split:
            raise HTTPException(status_code=404, detail="Split allocation not found on this invoice")
        split.payment_status = payload.payment_status
        split.payment_method = payload.payment_method if payload.payment_status == "PAID" else "UNPAID"
        split.paid_at = now if payload.payment_status == "PAID" else None
        if all(s.payment_status == "PAID" for s in invoice.splits):
            invoice.payment_status = "PAID"
            invoice.payment_method = "SPLIT"
            invoice.paid_at = now
            invoice.paid_by_staff_id = actor.subject_id
        elif any(s.payment_status == "PAID" for s in invoice.splits):
            invoice.payment_status = "PARTIAL"
            invoice.payment_method = "SPLIT"
            invoice.paid_at = None
        else:
            invoice.payment_status = "PENDING"
            invoice.payment_method = "UNPAID"
            invoice.paid_at = None
    else:
        invoice.payment_status = payload.payment_status
        if payload.payment_status == "PAID":
            invoice.payment_method = payload.payment_method if payload.payment_method != "UNPAID" else "CASH"
            invoice.paid_at = now
            invoice.paid_by_staff_id = actor.subject_id
            for split in invoice.splits:
                split.payment_status = "PAID"
                split.payment_method = invoice.payment_method
                split.paid_at = now
        else:
            invoice.payment_method = "UNPAID"
            invoice.paid_at = None
            invoice.paid_by_staff_id = None
            for split in invoice.splits:
                split.payment_status = "PENDING"
                split.payment_method = "UNPAID"
                split.paid_at = None

    record_menu_audit(
        db,
        restaurant_id=actor.restaurant_id,
        entity_type="BILLING",
        menu_item_id=None,
        item_name=f"Invoice {invoice.invoice_number}",
        actor_user=staff_user,
        actor_role=actor.role,
        action="INVOICE_PAYMENT_UPDATED",
        details=f"Status: {invoice.payment_status} | Method: {invoice.payment_method}",
    )
    completed_session_ids: set[int] = set()
    if invoice.payment_status == "PAID":
        try:
            order_ids = json.loads(invoice.order_ids_json or "[]")
        except Exception:
            order_ids = []
        if order_ids:
            linked_orders = (
                db.query(CustomerOrder)
                .filter(CustomerOrder.id.in_(order_ids), CustomerOrder.restaurant_id == actor.restaurant_id)
                .all()
            )
            for linked in linked_orders:
                if linked.status == "SERVED":
                    linked.status = "COMPLETED"
                    if linked.completed_at is None:
                        linked.completed_at = now
                    linked.updated_at = now
                    completed_session_ids.add(linked.session_id)
    db.commit()
    db.refresh(invoice)

    for sid in completed_session_ids:
        await customer_hub.broadcast(sid, {"type": "ORDER_STATUS_UPDATED", "order_status": "COMPLETED"})

    await staff_hub.broadcast(
        actor.restaurant_id,
        {"type": "INVOICE_UPDATED", "invoice_id": invoice.id, "payment_status": invoice.payment_status},
        roles={"MANAGER", "CASHIER"},
    )
    return serialise_invoice(invoice)


@router.post("/invoices/{invoice_id}/splits")
def update_invoice_splits(
    invoice_id: int,
    payload: InvoiceSplitsUpdateIn,
    actor: Actor = Depends(require_roles("CASHIER", "MANAGER")),
    db: Session = Depends(get_db),
):
    invoice = (
        db.query(Invoice)
        .options(selectinload(Invoice.items), selectinload(Invoice.splits))
        .filter_by(id=invoice_id, restaurant_id=actor.restaurant_id)
        .first()
    )
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.payment_status in {"PAID", "PARTIAL", "VOID"} or any(
        s.payment_status == "PAID" for s in invoice.splits
    ):
        raise HTTPException(
            status_code=409,
            detail="Invoice splits cannot be replaced after partial/full payment or voiding",
        )

    now = datetime.now(timezone.utc)
    billable_item_totals = {item.order_item_id: int(item.line_total_paise) for item in invoice.items}
    new_splits = _build_validated_splits(
        split_mode=payload.split_mode,
        split_count=payload.split_count,
        splits_in=payload.splits,
        total_paise=invoice.total_paise,
        billable_item_totals=billable_item_totals,
        mark_all_paid=False,
        payment_method="UNPAID",
        now=now,
    )
    invoice.split_mode = payload.split_mode
    invoice.splits.clear()
    invoice.splits.extend(new_splits)
    if any(s.payment_status == "PAID" for s in new_splits):
        invoice.payment_status = "PARTIAL"
    else:
        invoice.payment_status = "PENDING"
    db.commit()
    db.refresh(invoice)
    return serialise_invoice(invoice)
