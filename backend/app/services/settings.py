import uuid

from sqlalchemy.orm import Session

from app.db.models import Tenant
from app.schemas import SettingsOut


def tenant_settings(db: Session, tenant_id: uuid.UUID) -> SettingsOut:
    tenant = db.get(Tenant, tenant_id)
    return SettingsOut(**(tenant.settings if tenant else {}))
