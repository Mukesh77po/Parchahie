"""Optional online reverse-image check (OFF unless ONLINE_CHECK=true).

Contract:

    GET  /online/status -> {"enabled": bool, "configured": bool,
                            "provider": str, "supports_upload": bool}
    POST /online/check  {"subject_label", "consent", "image_url"}
         or             {"subject_label", "consent", "photo" (base64)}
         -> {"results": [...], "disclaimer": str, "checked_at": str}

Exactly one of ``image_url`` and ``photo`` is required. Uploads are only
accepted when the active provider takes image bytes; URL-only providers reject
them with 400. ``image_url`` must be a public http(s) URL: the server never
fetches it, it only passes the string to the provider.

The status route stays reachable while the feature is off. It is a capability
probe, not a check: the Watch panel needs it to decide whether to show
anything. Every route that can touch an image returns 403 while disabled.

This router never writes a photo or an embedding to disk. The only audit row
is ``online_checks(subject_label, consent_at, result_count, provider)``; it
never enters the cases or events tables.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import config, db, face, online_check

router = APIRouter(tags=["online"])

MAX_SUBJECT_LABEL = 200


class OnlineCheckRequest(BaseModel):
    subject_label: str = ""
    consent: bool = False
    photo: str = ""
    image_url: str = ""


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def _require_enabled() -> None:
    if not config.ONLINE_CHECK:
        raise HTTPException(
            status_code=403,
            detail=(
                "Online check is disabled on this server. It is optional and "
                "off by default; set ONLINE_CHECK=true to enable it."
            ),
        )


def _decode_photo(value: str) -> bytes:
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(status_code=400, detail="A base64 photo is required")
    payload = value
    if payload.startswith("data:"):
        _, _, payload = payload.partition(",")
    try:
        data = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail="The photo is not valid base64"
        ) from exc
    if not data:
        raise HTTPException(status_code=400, detail="The photo decoded to zero bytes")
    return data


def _validated_subject_label(value: str) -> str:
    label = (value or "").strip()
    if not label:
        raise HTTPException(
            status_code=400,
            detail=(
                "A subject label is required. Use your name or a nickname "
                "that identifies whose photo this is."
            ),
        )
    if len(label) > MAX_SUBJECT_LABEL:
        raise HTTPException(
            status_code=400,
            detail=f"The subject label must be {MAX_SUBJECT_LABEL} characters or fewer",
        )
    return label


def _require_consent(consent: bool) -> None:
    if consent is not True:
        raise HTTPException(
            status_code=400,
            detail=(
                "Consent is required. Only check a photo of yourself, or of "
                "someone who is present and has agreed."
            ),
        )


def _require_one_face(photo: bytes) -> None:
    try:
        count = face.count_faces(photo)
    except face.FaceModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=400, detail=f"The photo could not be read: {exc}"
        ) from exc

    if count == 0:
        raise HTTPException(
            status_code=400,
            detail="One person per check: no face was found in that photo.",
        )
    if count > 1:
        raise HTTPException(
            status_code=400,
            detail=(
                f"One person per check: {count} faces were detected. "
                "Use a photo of one person."
            ),
        )


@router.get("/online/status")
def online_status() -> dict[str, object]:
    """Capability probe for the Watch panel. Never calls the provider."""
    provider = online_check.active_provider_name()
    return {
        "enabled": bool(config.ONLINE_CHECK),
        "configured": bool(online_check.is_configured()),
        "provider": provider,
        "supports_upload": bool(online_check.provider_supports_upload(provider)),
    }


@router.post("/online/check")
def online_check_route(payload: OnlineCheckRequest) -> dict:
    """One image, one official provider, one audit row. No scraping."""
    _require_enabled()
    label = _validated_subject_label(payload.subject_label)
    _require_consent(payload.consent)

    photo_text = (payload.photo or "").strip()
    url_text = (payload.image_url or "").strip()
    if photo_text and url_text:
        raise HTTPException(
            status_code=400,
            detail="Provide either an image URL or a photo, not both.",
        )
    if not photo_text and not url_text:
        raise HTTPException(
            status_code=400,
            detail="Provide an image URL or a photo to check.",
        )

    if photo_text and not online_check.provider_supports_upload():
        raise HTTPException(
            status_code=400,
            detail=(
                "Upload not supported by this provider. Use the image URL tab "
                "instead."
            ),
        )

    if url_text:
        try:
            url_text = online_check.validate_image_url(url_text)
        except online_check.InvalidImageURL as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Fail with "not configured" before spending face-model time. Still no
    # network call: the constructor only reads the environment.
    try:
        provider = online_check.get_provider()
    except online_check.NotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    photo: bytes | None = None
    if photo_text:
        photo = _decode_photo(photo_text)
        _require_one_face(photo)

    # Only a request that passed every validation consumes the hourly budget.
    try:
        online_check.consume_rate_limit()
    except online_check.RateLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    checked_at = _now_iso()
    try:
        if photo is not None:
            raw_results = provider.search(photo)
        else:
            raw_results = provider.search_url(url_text)
    except online_check.ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    results = [
        online_check.describe_result(item["url"])
        for item in raw_results
        if isinstance(item, dict) and isinstance(item.get("url"), str)
    ]

    # Audit last: a failed provider call leaves no row, and the row never
    # contains a URL, an image, or an embedding.
    db.record_online_check(
        subject_label=label,
        consent_at=checked_at,
        result_count=len(results),
        provider=getattr(provider, "name", online_check.PROVIDER_NAME),
    )

    return {
        "results": results,
        "disclaimer": online_check.DISCLAIMER,
        "checked_at": checked_at,
    }
