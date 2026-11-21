"""Feature-gated endpoints for private Network reads and deletion."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.config import settings
from src.core.models import User
from src.jobify.network import import_sessions, service


def _require_network(response: Response) -> None:
    if not settings.network_enabled:
        raise HTTPException(status_code=404, detail="Network is unavailable")
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/me/network", tags=["Jobify"], dependencies=[Depends(_require_network)])


@router.post("/imports")
def create_import(manifest: import_sessions.ImportManifest, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.start(db, user, manifest)


@router.get("/imports/{session_id}")
def inspect_import(session_id: str, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.describe(import_sessions.require_session(db, user, session_id))


@router.delete("/imports/{session_id}", status_code=204, response_class=Response)
def cancel_import(session_id: str, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    db.delete(import_sessions.require_session(db, user, session_id))
    db.commit()


@router.get("/contacts")
def contacts(page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
             user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_people(db, user, page, page_size)


@router.get("/contacts/{person_id:int}")
def contact(person_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
            user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.person_detail(db, user, person_id, page, page_size)


@router.get("/sources")
def sources(page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
            user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_sources(db, user, page, page_size)


@router.delete("/contacts/{person_id:int}", status_code=204, response_class=Response)
def delete_contact(person_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_person(db, user, person_id)


@router.delete("/sources/{source_id:int}", status_code=204, response_class=Response)
def delete_source(source_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_source(db, user, source_id)


@router.delete("", status_code=204, response_class=Response)
def delete_directory(user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_directory(db, user)
