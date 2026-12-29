"""Ticket CRUD, filtering, stats, and comment endpoints."""

from __future__ import annotations

import math
import secrets
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    Ticket,
    TicketCategory,
    TicketComment,
    TicketPriority,
    TicketStatus,
    User,
    UserRole,
    utc_now,
)
from app.schemas import (
    CommentCreateRequest,
    CommentResponse,
    PublicTicketCreateResponse,
    PublicTicketListItem,
    PublicTicketListResponse,
    PublicTicketStatusResponse,
    PublicTicketStatsResponse,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketListResponse,
    TicketResponse,
    TicketStatsResponse,
    TicketUpdateRequest,
)
from app.security import get_current_user, is_staff, require_roles

router = APIRouter(prefix="/tickets", tags=["tickets"])
public_router = APIRouter(prefix="/public/tickets", tags=["public tickets"])


@public_router.get("/stats", response_model=PublicTicketStatsResponse)
def public_ticket_stats(db: Session = Depends(get_db)) -> PublicTicketStatsResponse:
    total = db.scalar(select(func.count(Ticket.id))) or 0
    by_status = {item.value: 0 for item in TicketStatus}
    for ticket_status, count in db.execute(
        select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
    ):
        by_status[ticket_status] = count

    by_priority = {item.value: 0 for item in TicketPriority}
    for priority, count in db.execute(
        select(Ticket.priority, func.count(Ticket.id)).group_by(Ticket.priority)
    ):
        by_priority[priority] = count
    return PublicTicketStatsResponse(total=total, by_status=by_status, by_priority=by_priority)


@public_router.get("", response_model=PublicTicketListResponse)
def list_public_tickets(
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    category: TicketCategory | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> PublicTicketListResponse:
    filters = []
    if status_filter is not None:
        filters.append(Ticket.status == status_filter.value)
    if priority is not None:
        filters.append(Ticket.priority == priority.value)
    if category is not None:
        filters.append(Ticket.category == category.value)

    total = db.scalar(select(func.count(Ticket.id)).where(*filters)) or 0
    pages = max(1, math.ceil(total / page_size)) if total else 1
    tickets = db.scalars(
        select(Ticket)
        .where(*filters)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PublicTicketListResponse(
        items=[
            PublicTicketListItem(
                ticket_key=ticket.ticket_key,
                title=ticket.title,
                status=TicketStatus(ticket.status),
                priority=TicketPriority(ticket.priority),
                category=TicketCategory(ticket.category),
                created_at=ticket.created_at,
            )
            for ticket in tickets
        ],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@public_router.post("", response_model=PublicTicketCreateResponse, status_code=status.HTTP_201_CREATED)
def create_public_ticket(payload: TicketCreateRequest, db: Session = Depends(get_db)) -> PublicTicketCreateResponse:
    ticket = Ticket(
        ticket_key=f"TMP-{uuid4().hex[:14]}",
        title=payload.title,
        description=payload.description,
        status=TicketStatus.OPEN.value,
        priority=payload.priority.value,
        category=payload.category.value,
        requester_id=None,
        assignee_id=None,
        public_token=secrets.token_urlsafe(32),
    )
    db.add(ticket)
    db.flush()
    ticket.ticket_key = f"TD-{ticket.id:04d}"
    db.commit()
    return PublicTicketCreateResponse(
        ticket_key=ticket.ticket_key,
        tracking_code=ticket.public_token,
        status=TicketStatus(ticket.status),
        created_at=ticket.created_at,
    )


@public_router.get("/{tracking_code}", response_model=PublicTicketStatusResponse)
def get_public_ticket_status(
    tracking_code: str = Path(min_length=32, max_length=64),
    db: Session = Depends(get_db),
) -> PublicTicketStatusResponse:
    ticket = db.scalar(select(Ticket).where(Ticket.public_token == tracking_code))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found. Check the tracking code.")
    return PublicTicketStatusResponse(
        ticket_key=ticket.ticket_key,
        title=ticket.title,
        status=TicketStatus(ticket.status),
        priority=TicketPriority(ticket.priority),
        category=TicketCategory(ticket.category),
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def _load_ticket_or_404(db: Session, ticket_id: int) -> Ticket:
    stmt = (
        select(Ticket)
        .options(
            selectinload(Ticket.requester),
            selectinload(Ticket.assignee),
            selectinload(Ticket.comments).selectinload(TicketComment.author),
        )
        .where(Ticket.id == ticket_id)
    )
    ticket = db.scalar(stmt)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    return ticket


def _ensure_ticket_access(user: User, ticket: Ticket) -> None:
    if not is_staff(user) and ticket.requester_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this ticket.",
        )


def _serialize_detail(ticket: Ticket, user: User) -> TicketDetailResponse:
    visible_comments = [
        comment
        for comment in ticket.comments
        if is_staff(user) or not comment.is_internal
    ]
    base = TicketResponse.model_validate(ticket).model_dump()
    base["comments"] = [CommentResponse.model_validate(c) for c in visible_comments]
    return TicketDetailResponse(**base)


@router.get("/stats", response_model=TicketStatsResponse)
def ticket_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketStatsResponse:
    base_filter = []
    if not is_staff(current_user):
        base_filter.append(Ticket.requester_id == current_user.id)

    total = db.scalar(select(func.count(Ticket.id)).where(*base_filter)) or 0
    open_statuses = [TicketStatus.OPEN.value, TicketStatus.IN_PROGRESS.value]
    open_count = (
        db.scalar(
            select(func.count(Ticket.id)).where(*base_filter, Ticket.status.in_(open_statuses))
        )
        or 0
    )
    unassigned_open = (
        db.scalar(
            select(func.count(Ticket.id)).where(
                *base_filter,
                Ticket.status.in_(open_statuses),
                Ticket.assignee_id.is_(None),
            )
        )
        or 0
    )

    by_status = {item.value: 0 for item in TicketStatus}
    for row_status, count in db.execute(
        select(Ticket.status, func.count(Ticket.id)).where(*base_filter).group_by(Ticket.status)
    ):
        by_status[row_status] = count

    by_priority = {item.value: 0 for item in TicketPriority}
    for row_priority, count in db.execute(
        select(Ticket.priority, func.count(Ticket.id)).where(*base_filter).group_by(Ticket.priority)
    ):
        by_priority[row_priority] = count

    by_category = {item.value: 0 for item in TicketCategory}
    for row_category, count in db.execute(
        select(Ticket.category, func.count(Ticket.id)).where(*base_filter).group_by(Ticket.category)
    ):
        by_category[row_category] = count

    return TicketStatsResponse(
        total=total,
        open_count=open_count,
        unassigned_open=unassigned_open,
        by_status=by_status,
        by_priority=by_priority,
        by_category=by_category,
    )


@router.get("", response_model=TicketListResponse)
def list_tickets(
    q: str | None = Query(default=None, max_length=200),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    priority: TicketPriority | None = Query(default=None),
    category: TicketCategory | None = Query(default=None),
    assignee_id: int | None = Query(default=None),
    unassigned: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketListResponse:
    filters = []
    if not is_staff(current_user):
        filters.append(Ticket.requester_id == current_user.id)

    if status_filter is not None:
        filters.append(Ticket.status == status_filter.value)
    if priority is not None:
        filters.append(Ticket.priority == priority.value)
    if category is not None:
        filters.append(Ticket.category == category.value)
    if unassigned:
        filters.append(Ticket.assignee_id.is_(None))
    elif assignee_id is not None:
        filters.append(Ticket.assignee_id == assignee_id)

    if q:
        needle = f"%{q.strip()}%"
        filters.append(
            or_(
                Ticket.ticket_key.ilike(needle),
                Ticket.title.ilike(needle),
                Ticket.description.ilike(needle),
            )
        )

    total = db.scalar(select(func.count(Ticket.id)).where(*filters)) or 0
    pages = max(1, math.ceil(total / page_size)) if total else 1
    offset = (page - 1) * page_size

    stmt = (
        select(Ticket)
        .options(selectinload(Ticket.requester), selectinload(Ticket.assignee))
        .where(*filters)
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    items = db.scalars(stmt).all()
    return TicketListResponse(
        items=[TicketResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("", response_model=TicketDetailResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    ticket = Ticket(
        ticket_key=f"TMP-{uuid4().hex[:14]}",
        title=payload.title,
        description=payload.description,
        status=TicketStatus.OPEN.value,
        priority=payload.priority.value,
        category=payload.category.value,
        requester_id=current_user.id,
        assignee_id=None,
        public_token=secrets.token_urlsafe(32),
    )
    db.add(ticket)
    db.flush()
    ticket.ticket_key = f"TD-{ticket.id:04d}"
    db.commit()

    created = _load_ticket_or_404(db, ticket.id)
    return _serialize_detail(created, current_user)


@router.get("/{ticket_id}", response_model=TicketDetailResponse)
def get_ticket(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    ticket = _load_ticket_or_404(db, ticket_id)
    _ensure_ticket_access(current_user, ticket)
    return _serialize_detail(ticket, current_user)


@router.patch("/{ticket_id}", response_model=TicketDetailResponse)
def update_ticket(
    ticket_id: int,
    payload: TicketUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TicketDetailResponse:
    ticket = _load_ticket_or_404(db, ticket_id)
    _ensure_ticket_access(current_user, ticket)

    fields_set = payload.model_fields_set
    staff_only_fields = {"status", "priority", "category", "assignee_id"}
    if not is_staff(current_user):
        if fields_set & staff_only_fields:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only support agents or admins can change ticket workflow fields.",
            )
        if ticket.status in {TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Requesters cannot edit resolved or closed tickets.",
            )

    if "title" in fields_set and payload.title is not None:
        ticket.title = payload.title
    if "description" in fields_set and payload.description is not None:
        ticket.description = payload.description

    if is_staff(current_user):
        if "priority" in fields_set and payload.priority is not None:
            ticket.priority = payload.priority.value
        if "category" in fields_set and payload.category is not None:
            ticket.category = payload.category.value
        if "assignee_id" in fields_set:
            if payload.assignee_id is None:
                ticket.assignee_id = None
            else:
                assignee = db.scalar(select(User).where(User.id == payload.assignee_id))
                if assignee is None or not assignee.is_active or not is_staff(assignee):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Assignee must be an active agent or admin.",
                    )
                ticket.assignee_id = assignee.id
        if "status" in fields_set and payload.status is not None:
            ticket.status = payload.status.value
            if payload.status in {TicketStatus.RESOLVED, TicketStatus.CLOSED}:
                if ticket.resolved_at is None:
                    ticket.resolved_at = utc_now()
            else:
                ticket.resolved_at = None

    ticket.updated_at = utc_now()
    db.commit()

    refreshed = _load_ticket_or_404(db, ticket.id)
    return _serialize_detail(refreshed, current_user)


@router.delete("/{ticket_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_ticket(
    ticket_id: int,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> None:
    ticket = db.scalar(select(Ticket).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found.")
    db.delete(ticket)
    db.commit()


@router.get("/{ticket_id}/comments", response_model=list[CommentResponse])
def list_comments(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CommentResponse]:
    ticket = _load_ticket_or_404(db, ticket_id)
    _ensure_ticket_access(current_user, ticket)
    comments = [
        comment
        for comment in ticket.comments
        if is_staff(current_user) or not comment.is_internal
    ]
    return [CommentResponse.model_validate(c) for c in comments]


@router.post(
    "/{ticket_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    ticket_id: int,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentResponse:
    ticket = _load_ticket_or_404(db, ticket_id)
    _ensure_ticket_access(current_user, ticket)

    if payload.is_internal and not is_staff(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only support agents or admins can add internal notes.",
        )

    comment = TicketComment(
        ticket_id=ticket.id,
        author_id=current_user.id,
        body=payload.body,
        is_internal=payload.is_internal,
    )
    ticket.updated_at = utc_now()
    db.add(comment)
    db.commit()

    created = db.scalar(
        select(TicketComment)
        .options(selectinload(TicketComment.author))
        .where(TicketComment.id == comment.id)
    )
    assert created is not None
    return CommentResponse.model_validate(created)
