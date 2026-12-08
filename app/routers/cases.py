"""Case, media, notice, timewarp, packet, and audit endpoints (B-owned)."""

from __future__ import annotations

import io
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from PIL import Image, ImageFilter

from .. import config, db, feed
from ..legal import notice as notice_legal
from ..legal import packet as packet_legal
from ..legal import rules
from ..models import (
    CaseSummary,
    Confirm,
    ConfirmResult,
    NoticeDraft,
    NoticeRequest,
    NoticeResult,
    TimewarpResult,
)

router = APIRouter()


def _get_case(case_id: int) -> dict[str, Any]:
    case = db.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def _require_state(case: dict[str, Any], expected: str) -> None:
    if case["state"] != expected:
        raise HTTPException(
            status_code=409,
            detail=f"Case is {case['state']}, expected {expected}",
        )


def _iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _post_image_path(case: dict[str, Any]) -> Path:
    post = feed.get_post_by_url(case["post_url"])
    if post is None:
        raise HTTPException(status_code=404, detail="Post is not in the corpus")

    image_path = Path(post["image_path"])
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Post image is missing")
    return image_path


def _blurred_png(image_path: Path) -> bytes:
    """Downscale first, then apply a strong server-side Gaussian blur."""
    with Image.open(image_path) as source:
        image = source.convert("RGB")
        image.thumbnail((72, 72), Image.Resampling.LANCZOS)
        image = image.filter(ImageFilter.GaussianBlur(radius=14))

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()


@router.get("/cases/{user_id}", response_model=list[CaseSummary])
def list_user_cases(user_id: int) -> list[dict[str, Any]]:
    return [
        {
            "id": case["id"],
            "platform": case["platform"],
            "post_url": case["post_url"],
            "state": case["state"],
            "matched": True,
            "cluster_size": case["cluster_size"] or 1,
        }
        for case in db.list_cases(user_id)
    ]


@router.get("/media/{case_id}")
def case_media(case_id: int) -> Response:
    case = _get_case(case_id)
    image_path = _post_image_path(case)

    if case["state"] == "found":
        return Response(
            content=_blurred_png(image_path),
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    media_type = mimetypes.guess_type(image_path.name)[0] or "application/octet-stream"
    return Response(content=image_path.read_bytes(), media_type=media_type)


@router.post("/cases/{case_id}/confirm", response_model=ConfirmResult)
def confirm_case(case_id: int, answers: Confirm) -> ConfirmResult:
    case = _get_case(case_id)
    _require_state(case, "found")

    new_state = (
        "confirmed"
        if answers.is_me and answers.non_consensual
        else "dismissed"
    )
    try:
        db.transition(case_id, new_state, payload=answers.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return ConfirmResult(state=new_state)


@router.post("/cases/{case_id}/notice", response_model=NoticeResult)
def send_notice(
    case_id: int, payload: NoticeRequest | None = None
) -> NoticeResult:
    case = _get_case(case_id)
    _require_state(case, "confirmed")
    complainant = notice_legal.clean_complainant(
        payload.name if payload else None
    )

    deadline = datetime.now(timezone.utc) + rules.pick_deadline(case)
    due_at = _iso_utc(deadline)
    render_case = {**case, "state": "noticed", "due_at": due_at}

    pdf_path = Path(config.PDF_DIR) / f"notice_{case_id}.pdf"
    notice_legal.render_notice_pdf(render_case, pdf_path, complainant)

    pdf_url = f"/notice_pdf/{case_id}"
    payload = {
        "notice_pdf_url": pdf_url,
        "due_at": due_at,
        "render": "template",
    }
    try:
        db.transition(case_id, "noticed", payload=payload, due_at=due_at)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return NoticeResult(
        notice_pdf_url=pdf_url,
        due_at=deadline,
        citations=[
            {"text": citation["text"], "status": citation["status"]}
            for citation in rules.CITATIONS.values()
        ],
    )


@router.get("/cases/{case_id}/notice_draft", response_model=NoticeDraft)
def case_notice_draft(
    case_id: int, name: str | None = None
) -> NoticeDraft:
    """The draft notice as text, readable before the clock starts.

    Deterministic: same case, same template, same words. The client may swap
    the complainant placeholder for a name; nothing else is editable.
    """
    case = _get_case(case_id)
    if case["state"] not in {"confirmed", "noticed", "escalated", "resolved"}:
        raise HTTPException(
            status_code=409,
            detail="Confirm the case in Review before drafting a notice.",
        )

    deadline = rules.pick_deadline(case)
    complainant = notice_legal.clean_complainant(name)
    return NoticeDraft(
        draft_text=notice_legal.render_notice_text(case, complainant),
        deadline=notice_legal.formatted_deadline(case),
        deadline_hours=deadline.total_seconds() / 3600,
        due_at=case.get("due_at"),
        citations=[
            {"text": citation["text"], "status": citation["status"]}
            for citation in rules.CITATIONS.values()
            if citation["status"] in {"OK", "VERIFY"}
            and citation["text"] != rules.CITATIONS["DISCLAIMER"]["text"]
        ],
        disclaimer=rules.CITATIONS["DISCLAIMER"]["text"],
    )


@router.get("/notice_pdf/{case_id}")
def notice_pdf(case_id: int) -> FileResponse:
    path = Path(config.PDF_DIR) / f"notice_{case_id}.pdf"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Notice PDF not found")
    return FileResponse(
        str(path),
        media_type="application/pdf",
        filename=f"notice_{case_id}.pdf",
    )


@router.post("/timewarp/{case_id}", response_model=TimewarpResult)
def timewarp(case_id: int) -> TimewarpResult:
    if not config.DRY_RUN:
        raise HTTPException(status_code=403, detail="Timewarp is disabled")

    case = _get_case(case_id)
    _require_state(case, "noticed")

    checked_live = bool(feed.still_live(case["post_url"]))
    new_state = "escalated" if checked_live else "resolved"

    try:
        db.transition(
            case_id,
            new_state,
            payload={"checked_live": checked_live, "source": "corpus"},
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return TimewarpResult(state=new_state, checked_live=checked_live)


@router.get("/cases/{case_id}/packet")
def case_packet(case_id: int) -> Response:
    case = _get_case(case_id)
    _require_state(case, "escalated")

    pdf_bytes = packet_legal.render_packet(case, db.list_events(case_id))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="packet_{case_id}.pdf"'
        },
    )


@router.get("/audit/{case_id}")
def audit(case_id: int) -> list[dict[str, Any]]:
    _get_case(case_id)
    return db.list_events(case_id)
