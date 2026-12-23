"""Grounded AI Supply Chain Assistant API endpoints for SUPPLYGUARD AI."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import ROLE_ADMIN, ROLE_ANALYST, get_current_user, require_roles
from app.db.database import get_db
from app.db.models import User
from app.db.repositories import (
    MAX_PAGE_LIMIT,
    create_assistant_conversation,
    delete_assistant_conversation,
    get_assistant_conversation,
    list_assistant_conversations,
    serialize_conversation_detail,
)
from app.db.schemas import ConversationCreateRequest
from app.services.assistant_service import (
    MAX_HISTORY_MESSAGES,
    MAX_MESSAGE_LENGTH,
    AssistantConfigError,
    AssistantUpstreamError,
    chat_with_assistant,
    get_assistant_status,
)

router = APIRouter(prefix="/api/v1/assistant", tags=["AI Supply Chain Assistant"])


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)
    conversation_history: list[ConversationMessage] = Field(
        default_factory=list,
        max_length=MAX_HISTORY_MESSAGES,
    )
    supplier_id: str | None = Field(
        default=None,
        description="Optional supplier ID context (e.g., SUP-095).",
    )


def _envelope(data: Any) -> dict[str, Any]:
    return {
        "success": True,
        "data": data,
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


@router.get("/status")
def assistant_status(_current_user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Report whether the Google Gemini provider is configured (never exposes secrets)."""
    return _envelope(get_assistant_status())


@router.post("/chat")
def assistant_chat(
    payload: AssistantChatRequest,
    request: Request,
    _current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
) -> dict[str, Any]:
    """Answer a natural-language question grounded strictly in SUPPLYGUARD AI backend data."""
    graph = getattr(request.app.state, "graph", None)
    try:
        result = chat_with_assistant(
            message=payload.message,
            conversation_history=[m.model_dump() for m in payload.conversation_history],
            supplier_id=payload.supplier_id,
            graph=graph,
        )
    except AssistantConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AssistantUpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'\"")) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return _envelope(result)


@router.post("/conversations", status_code=201)
def save_conversation(
    payload: ConversationCreateRequest,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly save an assistant conversation snapshot to SQLite (never stores API keys)."""
    try:
        conv = create_assistant_conversation(
            db=db,
            title=payload.title,
            messages=[m.model_dump() for m in payload.messages],
            owner_user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _envelope(serialize_conversation_detail(conv))


@router.get("/conversations")
def list_conversations(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return _envelope(
            list_assistant_conversations(
                db=db,
                owner_user_id=current_user.id,
                limit=limit,
                offset=offset,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    row = get_assistant_conversation(
        db=db,
        conversation_id=conversation_id,
        owner_user_id=current_user.id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail=f"Conversation not found: {conversation_id}")
    return _envelope(serialize_conversation_detail(row))


@router.delete("/conversations/{conversation_id}")
def remove_conversation(
    conversation_id: str,
    current_user: User = Depends(require_roles(ROLE_ANALYST, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    deleted = delete_assistant_conversation(
        db=db,
        conversation_id=conversation_id,
        owner_user_id=current_user.id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Conversation not found: {conversation_id}")
    return _envelope({"deleted": True, "id": conversation_id})
