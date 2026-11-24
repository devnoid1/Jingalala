"""Remove idle expired sessions and staged rows. Run periodically while staging uploads are enabled."""

from datetime import UTC, datetime

from sqlalchemy import delete, false, select, update
from sqlalchemy.orm import Session

from src.core.database import db_session
from src.core.models import User
from src.core.models.network import NetworkImportSession


def purge_expired(db: Session) -> int:
    cutoff = datetime.now(UTC).replace(tzinfo=None)
    expired = NetworkImportSession.expires_at <= cutoff
    owners = (select(User.id).where(User.id.in_(select(NetworkImportSession.user_id).where(expired)))
              .order_by(User.id).limit(100).with_for_update(skip_locked=True))
    removed = 0
    while True:
        if db.get_bind().dialect.name == "sqlite":
            db.execute(update(User.__table__).where(false()).values(id=User.id))
        # Account deletion and upload lock the owner before touching sessions or batches.
        ids = db.scalars(owners).all()
        if not ids:
            db.commit()
            return removed
        result = db.execute(delete(NetworkImportSession).where(NetworkImportSession.user_id.in_(ids), expired))
        removed += result.rowcount
        db.commit()


if __name__ == "__main__":
    with db_session() as session:
        print(f"Expired import sessions removed: {purge_expired(session)}")
