from sqlalchemy.orm import Session

from .models import MenuAuditLog, StaffUser


def record_menu_audit(
    db: Session,
    *,
    restaurant_id: int,
    entity_type: str = "MENU",
    menu_item_id: int | None,
    item_name: str,
    actor_user: StaffUser | None,
    actor_role: str,
    action: str,
    details: str = "",
) -> MenuAuditLog:
    """Append an immutable restaurant operations audit log entry."""
    entry = MenuAuditLog(
        restaurant_id=restaurant_id,
        entity_type=entity_type,
        menu_item_id=menu_item_id,
        item_name=item_name,
        actor_staff_id=actor_user.id if actor_user else None,
        actor_name=actor_user.name if actor_user else actor_role.title(),
        actor_role=actor_role,
        action=action,
        details=details,
    )
    db.add(entry)
    return entry
