from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session, selectinload

from app.db.session import get_db
from app.models import AppSettings, ChatMessage, Conversation, ModelRecord, PromptVersion
from app.schemas.common import (
    ChatMessageCreate,
    ChatMessageOut,
    ChatTurnOut,
    ConversationCreate,
    ConversationOut,
)
from app.services.bot import generate_chat_response

router = APIRouter(prefix="/conversations", tags=["conversations"])

DEFAULT_TITLE = "New conversation"


def _load_conversation(db: Session, conversation_id: str) -> Conversation:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id)
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' not found",
        )
    return conv


def _validate_model_and_prompt(db: Session, model_id: str, prompt_id: str) -> None:
    if db.get(ModelRecord, model_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Model '{model_id}' does not exist",
        )
    if db.get(PromptVersion, prompt_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Prompt version '{prompt_id}' does not exist",
        )


@router.get("", response_model=list[ConversationOut])
def list_conversations(db: Session = Depends(get_db)) -> list[Conversation]:
    return list(
        db.scalars(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .order_by(desc(Conversation.created_at), desc(Conversation.id))
        )
    )


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate, db: Session = Depends(get_db)
) -> Conversation:
    settings_row = db.get(AppSettings, 1)
    model_id = payload.model_id or (
        settings_row.selected_model_id if settings_row else "gpt-4.1"
    )
    prompt_id = payload.prompt_version_id or (
        settings_row.selected_prompt_version_id if settings_row else "v3"
    )
    _validate_model_and_prompt(db, model_id, prompt_id)

    title = payload.title.strip() if payload.title and payload.title.strip() else DEFAULT_TITLE
    conv = Conversation(
        id=f"conv-{uuid4().hex[:12]}",
        title=title,
        model_id=model_id,
        prompt_version_id=prompt_id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(conv)
    db.commit()
    return _load_conversation(db, conv.id)


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: str, db: Session = Depends(get_db)
) -> Conversation:
    return _load_conversation(db, conversation_id)


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatTurnOut,
    status_code=status.HTTP_201_CREATED,
)
def send_message(
    conversation_id: str,
    payload: ChatMessageCreate,
    db: Session = Depends(get_db),
) -> ChatTurnOut:
    content = payload.content.strip()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message content cannot be empty",
        )

    conv = _load_conversation(db, conversation_id)
    model_id = payload.model_id or conv.model_id
    prompt_id = payload.prompt_version_id or conv.prompt_version_id
    _validate_model_and_prompt(db, model_id, prompt_id)

    if len(conv.messages) == 0 and conv.title == DEFAULT_TITLE:
        conv.title = content[:48]
    conv.model_id = model_id
    conv.prompt_version_id = prompt_id

    user_ts = datetime.now(timezone.utc)
    bot_ts = user_ts + timedelta(microseconds=1)

    user_msg = ChatMessage(
        id=f"m-{uuid4().hex[:12]}",
        conversation_id=conv.id,
        role="user",
        content=content,
        timestamp=user_ts,
    )
    history = [
        {"role": m.role, "content": m.content}
        for m in conv.messages[-20:]
        if m.role in ("user", "assistant")
    ]
    try:
        reply = generate_chat_response(content, model_id, prompt_id, history=history)
    except Exception as exc:
        msg = str(exc)
        if "429" in msg or "rate limit" in msg.lower():
            detail = msg if "please wait" in msg.lower() else f"Rate limit reached for model '{model_id}'. Please wait 60s before trying again."
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=detail,
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI Bot error for model '{model_id}': {msg}",
        ) from exc
    assistant_msg = ChatMessage(
        id=f"m-{uuid4().hex[:12]}",
        conversation_id=conv.id,
        role="assistant",
        content=reply.text,
        timestamp=bot_ts,
        model_id=model_id,
        prompt_version_id=prompt_id,
    )

    db.add(user_msg)
    db.add(assistant_msg)
    db.commit()

    db.expire(conv, ["messages"])
    refreshed = _load_conversation(db, conv.id)
    return ChatTurnOut(
        user_message=ChatMessageOut.model_validate(user_msg),
        assistant_message=ChatMessageOut.model_validate(assistant_msg),
        conversation=ConversationOut.model_validate(refreshed),
    )


@router.delete("/{conversation_id}/messages", response_model=ConversationOut)
def clear_conversation_messages(
    conversation_id: str, db: Session = Depends(get_db)
) -> Conversation:
    conv = _load_conversation(db, conversation_id)
    db.execute(delete(ChatMessage).where(ChatMessage.conversation_id == conv.id))
    conv.title = DEFAULT_TITLE
    db.commit()
    return _load_conversation(db, conv.id)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str, db: Session = Depends(get_db)
) -> Response:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation '{conversation_id}' not found",
        )
    db.delete(conv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
