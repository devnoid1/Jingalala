"""Authenticated settings, answer-bank and application-draft endpoints for web and mobile."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from src.api.contract import paginate
from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.auth.dependencies import require_admin
from src.core.models import User

from . import accounts, drafts, links, proof, service
from .schemas import (
    AnswerInput,
    ApplicationCodeInput,
    ConsentInput,
    ConsentKind,
    DraftApproveInput,
    DraftBatchSubmitInput,
    DraftCreate,
    DraftFieldsInput,
    DraftResumeInput,
    DraftSubmitInput,
    EeoInput,
    LinkCheck,
    ProfileInput,
    SettingsInput,
    WorkdayStart,
)


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/apply", tags=["apply"], dependencies=[Depends(no_store)])


@router.get("/profile")
def get_profile(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_profile(db, user)


@router.put("/profile")
def put_profile(payload: ProfileInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_profile(db, user, payload)


@router.get("/profile/eeo")
def get_eeo(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_eeo(db, user)


@router.put("/profile/eeo")
def put_eeo(payload: EeoInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_eeo(db, user, payload)


@router.get("/settings")
def get_settings(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_settings(db, user)


@router.put("/settings")
def put_settings(payload: SettingsInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_settings(db, user, payload)


@router.get("/consents")
def get_consents(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"items": service.consents(db, user)}


@router.put("/consents/{kind}")
def put_consent(kind: ConsentKind, payload: ConsentInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_consent(db, user, kind, payload)


@router.get("/answers")
def get_answers(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user: User = CURRENT_USER, db: Session = DB_SESSION):
    query = service.answer_query(db, user)
    return paginate(query, page, pageSize, lambda answer: answer.to_dict())


@router.put("/answers")
def put_answer(payload: AnswerInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_answer(db, user, payload)


# ── application drafts: read -> review -> approve -> confirm send (src/jobify/apply/drafts.py) ─────────────

@router.post("/drafts")
def create_draft(payload: DraftCreate, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return drafts.create(db, user, payload.jobId, payload.url, apply=payload.apply)


@router.post("/drafts/{draft_id:int}/notice")
def deliver_notice(draft_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION):
    """When only the API has SMTP, deliver a pending worker result to its owner."""
    return {"sent": drafts.deliver_notice(db, user, draft_id)}


@router.get("/posting-status")
def posting_status(jobId: list[int] = Query(min_length=1, max_length=100), user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"items": drafts.posting_statuses(db, user, jobId)}


@router.get("/drafts")
def list_drafts(jobId: int | None = Query(None, ge=1), user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"items": drafts.list_for(db, user, jobId)}


@router.get("/drafts/{draft_id:int}")
def get_draft(draft_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return drafts.get(db, user, draft_id)


@router.put("/drafts/{draft_id:int}/fields")
def put_draft_fields(draft_id: int, payload: DraftFieldsInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    values = [v.model_dump() for v in payload.values]
    return drafts.update_fields(db, user, draft_id, payload.revision, values)


@router.put("/drafts/{draft_id:int}/resume")
def put_draft_resume(draft_id: int, payload: DraftResumeInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    """Send the resume made for this job (default when there is one) or the original; voids the approval."""
    return drafts.set_resume(db, user, draft_id, payload.revision, payload.choice)


@router.post("/drafts/{draft_id:int}/application-code", status_code=204)
def application_code(draft_id: int, payload: ApplicationCodeInput, user: User = CURRENT_USER, db: Session = DB_SESSION) -> Response:
    drafts.deliver_application_code(db, user, draft_id, payload)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/drafts/{draft_id:int}/approve")
def approve_draft(draft_id: int, payload: DraftApproveInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return drafts.approve(db, user, draft_id, payload.revision)


@router.post("/drafts/{draft_id:int}/submit")
def submit_draft(draft_id: int, payload: DraftSubmitInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    """Sends nothing itself: charges the credits and queues the one send of the approved revision."""
    return drafts.request_submit(db, user, draft_id, payload.revision, payload.confirm)


@router.post("/drafts/batch-submit")
def submit_batch(payload: DraftBatchSubmitInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return drafts.request_batch_submit(db, user, payload.items, payload.expectedCredits, payload.confirm)


@router.delete("/drafts/{draft_id:int}", status_code=204)
def delete_draft(draft_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> Response:
    drafts.cancel(db, user, draft_id)
    return Response(status_code=204)


@router.post("/workday")
def start_workday(payload: WorkdayStart, user: User = CURRENT_USER, db: Session = DB_SESSION):
    """One approval for a Workday job: Jingalala makes the login, fills every page and submits."""
    return drafts.start_workday(db, user, payload.jobId, payload.confirm, payload.url)


@router.get("/accounts")
def get_accounts(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"items": accounts.list_for(db, user)}


@router.post("/accounts/{account_id:int}/reveal")
def reveal_account(account_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return accounts.reveal(db, user, account_id)


@router.get("/drafts/{draft_id:int}/attachment")
def draft_attachment(draft_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> Response:
    return Response(drafts.attachment(db, user, draft_id), media_type="application/pdf",
                    headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="Resume.pdf"'})


@router.get("/drafts/{draft_id:int}/proof")
def draft_proof(draft_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> Response:
    """The final page Jingalala saw after pressing submit (a small JPEG), for the draft's owner only."""
    return Response(proof.image(db, user, draft_id), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/links/check")
def check_link(payload: LinkCheck, user: User = CURRENT_USER, db: Session = DB_SESSION):
    """Is a pasted job link one Jingalala can fill? Never opens the page; logs the host of unsupported ones."""
    return links.check(db, user, payload.url)


@router.get("/portal-requests")
def portal_requests(limit: int = Query(50, ge=1, le=200), _admin: User = Depends(require_admin),
                    db: Session = DB_SESSION):
    """Owner only: unsupported portals people pasted, most-asked first."""
    return {"items": links.report(db, limit)}
