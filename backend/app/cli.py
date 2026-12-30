"""Operational commands: python -m app.cli seed | create-admin | recover."""

import argparse
import getpass
import os
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.agent import runner
from app.core.config import get_settings
from app.db.models import (
    Order,
    OrderItem,
    OrderStatus,
    Role,
    Tenant,
    Ticket,
    TicketPriority,
    TicketStatus,
    User,
    order_number_seq,
)
from app.db.session import session_factory
from app.rag import ingestion
from app.services import auth, tickets

SEED_DIR = Path(__file__).resolve().parent.parent / "seed_data"
DEMO_PASSWORD = "DemoPass123!"  # fictional local accounts only
PRODUCTS = [
    ("AcmeSound wireless headphones", "AS-100", Decimal("89.00")),
    ("Acme mechanical keyboard", "AK-210", Decimal("129.00")),
    ("Acme USB-C dock", "AD-330", Decimal("59.50")),
    ("Acme 4K webcam", "AW-440", Decimal("99.00")),
]


def _order(db, tenant, customer, status: OrderStatus, product: int, days_ago: int) -> Order:
    name, sku, price = PRODUCTS[product]
    placed = datetime.now(UTC) - timedelta(days=days_ago)
    delivered = placed + timedelta(days=3) if status == OrderStatus.DELIVERED else None
    order = Order(
        tenant_id=tenant.id,
        customer_id=customer.id,
        number=f"ORD-{db.scalar(order_number_seq.next_value())}",
        status=status,
        total=price,
        placed_at=placed,
        delivered_at=delivered,
        tracking_number=f"TRK{sku[-3:]}{days_ago:04d}"
        if status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED)
        else None,
        items=[OrderItem(product_name=name, sku=sku, quantity=1, unit_price=price)],
    )
    db.add(order)
    db.flush()
    return order


def seed(password: str = DEMO_PASSWORD) -> bool:
    """Idempotent: does nothing if the demo tenant already exists. Returns True when data was created."""
    if get_settings().environment == "production":
        sys.exit("Refusing to load demo data in production.")
    document_ids = []
    with session_factory()() as db:
        if db.scalar(select(Tenant).where(Tenant.slug == "acme")):
            return False
        acme = Tenant(slug="acme", name="Acme Electronics", settings={})
        globex = Tenant(slug="globex", name="Globex Outdoor", settings={})
        db.add_all([acme, globex])
        db.flush()

        def user(tenant, email, name, role) -> User:
            return auth.create_user(db, tenant, email, password, name, role)

        admin = user(acme, "admin@acme.example.com", "Asha Admin", Role.ADMIN)
        agent = user(acme, "agent@acme.example.com", "Arjun Agent", Role.SUPPORT_AGENT)
        priya = user(acme, "priya@acme.example.com", "Priya Sharma", Role.CUSTOMER)
        sam = user(acme, "sam@acme.example.com", "Sam Carter", Role.CUSTOMER)
        user(globex, "admin@globex.example.com", "Gina Admin", Role.ADMIN)
        gary = user(globex, "gary@globex.example.com", "Gary Hiker", Role.CUSTOMER)
        for u in (priya, sam, gary):
            db.refresh(u, ["customer"])
        assert priya.customer and sam.customer and gary.customer  # noqa: S101
        priya.customer.phone, priya.customer.company = "+91 98765 43210", "Sharma Studios"

        c = priya.customer
        _order(db, acme, c, OrderStatus.DELIVERED, 0, 10)
        _order(db, acme, c, OrderStatus.PROCESSING, 1, 1)
        _order(db, acme, c, OrderStatus.SHIPPED, 2, 4)
        _order(db, acme, c, OrderStatus.DELIVERED, 3, 75)
        _order(db, acme, sam.customer, OrderStatus.DELIVERED, 1, 6)
        _order(db, globex, gary.customer, OrderStatus.PENDING, 2, 1)

        for owner, subject, status, priority, assignee in (
            (priya, "Keyboard delivery estimate", TicketStatus.OPEN, TicketPriority.MEDIUM, None),
            (priya, "Invoice copy needed", TicketStatus.RESOLVED, TicketPriority.LOW, agent),
            (sam, "Headphones not pairing", TicketStatus.IN_PROGRESS, TicketPriority.HIGH, agent),
        ):
            assert owner.customer  # noqa: S101
            ticket: Ticket = tickets.create(
                db,
                tenant_id=acme.id,
                customer_id=owner.customer.id,
                subject=subject,
                description=f"{subject}. (Fictional demo ticket.)",
                priority=priority,
                actor_id=owner.id,
            )
            ticket.status = status
            ticket.assignee_id = assignee.id if assignee else None
            if status == TicketStatus.RESOLVED:
                ticket.resolved_at = datetime.now(UTC)
        db.commit()

        for path in sorted(SEED_DIR.glob("*.md")):
            title = path.stem.replace("-", " ").capitalize()
            document_ids.append(ingestion.create_document(db, admin, path.name, path.read_bytes(), title).id)
    for document_id in document_ids:
        ingestion.process(document_id)
    return True


def create_admin(email: str, name: str, tenant_slug: str, tenant_name: str) -> None:
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    with session_factory()() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == tenant_slug))
        if not tenant:
            tenant = Tenant(slug=tenant_slug, name=tenant_name or tenant_slug, settings={})
            db.add(tenant)
            db.flush()
        auth.create_user(db, tenant, email, password, name, Role.ADMIN)
        db.commit()
    print(f"Administrator {email} created for '{tenant_slug}'.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="load fictional demo data")
    admin = sub.add_parser("create-admin", help="provision an organization administrator")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--tenant", default=get_settings().default_tenant_slug)
    admin.add_argument("--tenant-name", default="")
    sub.add_parser("recover", help="finish interrupted approvals and ingestion")
    args = parser.parse_args()
    if args.command == "seed":
        created = seed()
        print("Demo data loaded." if created else "Demo data already present.")
    elif args.command == "create-admin":
        create_admin(args.email, args.name, args.tenant, args.tenant_name)
    else:
        print(f"approvals completed: {runner.recover_workflows()}, documents: {ingestion.recover_interrupted()}")


if __name__ == "__main__":
    main()
