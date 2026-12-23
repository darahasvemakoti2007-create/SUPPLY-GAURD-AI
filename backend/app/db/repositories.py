"""Parameterized SQLAlchemy 2.x repositories with explicit transaction boundaries."""

from __future__ import annotations

from datetime import timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AssistantConversation,
    AssistantMessage,
    ReportRecord,
    SimulationComparison,
    SimulationRun,
)

MAX_PAGE_LIMIT = 100


def _iso_utc(dt) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _clamp_pagination(limit: int, offset: int) -> tuple[int, int]:
    if limit < 1 or limit > MAX_PAGE_LIMIT:
        raise ValueError(f"limit must be between 1 and {MAX_PAGE_LIMIT}.")
    if offset < 0:
        raise ValueError("offset must be >= 0.")
    return limit, offset


def serialize_simulation_summary(row: SimulationRun) -> dict[str, Any]:
    cis = (row.result_json or {}).get("criticality_impact_summary", {})
    return {
        "id": row.id,
        "supplier_id": row.supplier_id,
        "scenario_type": row.scenario_type,
        "severity": row.severity,
        "feature_period": row.feature_period,
        "total_affected_entities": (row.result_json or {}).get("total_affected_entities", 0),
        "overall_severity_band": cis.get("overall_severity_band", "UNKNOWN"),
        "peak_downstream_impact_pct": cis.get("peak_downstream_impact_pct", 0.0),
        "direct_annual_spend_at_risk_usd_k": cis.get("direct_annual_spend_at_risk_usd_k", 0.0),
        "is_simulated": row.is_simulated,
        "data_origin": row.data_origin,
        "created_at": _iso_utc(row.created_at),
    }


def serialize_simulation_detail(row: SimulationRun) -> dict[str, Any]:
    return {
        **serialize_simulation_summary(row),
        "result": row.result_json,
    }


def save_simulation_run(
    db: Session,
    supplier_id: str,
    scenario_type: str,
    severity: float,
    feature_period: str | None,
    result_json: dict[str, Any],
    owner_user_id: str | None = None,
) -> SimulationRun:
    row = SimulationRun(
        owner_user_id=owner_user_id,
        supplier_id=supplier_id,
        scenario_type=scenario_type,
        severity=float(severity),
        feature_period=feature_period,
        result_json=result_json,
        is_simulated=True,
        data_origin=str(result_json.get("data_origin", "synthetic")),
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    except Exception:
        db.rollback()
        raise


def list_simulation_runs(
    db: Session,
    owner_user_id: str,
    limit: int = 20,
    offset: int = 0,
    supplier_id: str | None = None,
) -> dict[str, Any]:
    limit, offset = _clamp_pagination(limit, offset)
    stmt = select(SimulationRun).where(SimulationRun.owner_user_id == owner_user_id)
    count_stmt = select(func.count(SimulationRun.id)).where(
        SimulationRun.owner_user_id == owner_user_id
    )
    if supplier_id:
        stmt = stmt.where(SimulationRun.supplier_id == supplier_id)
        count_stmt = count_stmt.where(SimulationRun.supplier_id == supplier_id)
    total = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(
        stmt.order_by(SimulationRun.created_at.desc()).limit(limit).offset(offset)
    ).scalars().all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_simulation_summary(r) for r in rows],
    }


def get_simulation_run(
    db: Session,
    simulation_id: str,
    owner_user_id: str,
) -> SimulationRun | None:
    return db.execute(
        select(SimulationRun).where(
            SimulationRun.id == simulation_id,
            SimulationRun.owner_user_id == owner_user_id,
        )
    ).scalar_one_or_none()


def delete_simulation_run(
    db: Session,
    simulation_id: str,
    owner_user_id: str,
) -> bool:
    row = get_simulation_run(db=db, simulation_id=simulation_id, owner_user_id=owner_user_id)
    if row is None:
        return False
    try:
        db.delete(row)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def serialize_comparison(row: SimulationComparison) -> dict[str, Any]:
    return {
        "id": row.id,
        "name": row.name,
        "simulation_ids": row.simulation_ids,
        "comparison": row.comparison_json,
        "created_at": _iso_utc(row.created_at),
        "data_origin": "synthetic",
        "is_synthetic": True,
        "is_simulated": True,
    }


def create_simulation_comparison(
    db: Session,
    simulation_ids: list[str],
    owner_user_id: str,
    name: str | None = None,
) -> SimulationComparison:
    # Deduplicate preserving order
    unique_ids = list(dict.fromkeys(sid.strip() for sid in simulation_ids if sid and sid.strip()))
    if len(unique_ids) < 2:
        raise ValueError("At least 2 distinct simulation IDs are required for comparison.")

    runs = db.execute(
        select(SimulationRun).where(
            SimulationRun.id.in_(unique_ids),
            SimulationRun.owner_user_id == owner_user_id,
        )
    ).scalars().all()
    run_map = {r.id: r for r in runs}
    missing = [sid for sid in unique_ids if sid not in run_map]
    if missing:
        raise KeyError(f"Referenced simulation ID(s) not found: {', '.join(missing)}")

    ordered_runs = [run_map[sid] for sid in unique_ids]
    entries = [serialize_simulation_summary(r) for r in ordered_runs]
    highest_impact = max(entries, key=lambda e: e["peak_downstream_impact_pct"])
    highest_spend = max(entries, key=lambda e: e["direct_annual_spend_at_risk_usd_k"])
    comparison_json = {
        "runs": entries,
        "highest_peak_impact_simulation_id": highest_impact["id"],
        "highest_spend_at_risk_simulation_id": highest_spend["id"],
    }

    comp = SimulationComparison(
        owner_user_id=owner_user_id,
        name=name.strip() if name else None,
        simulation_ids=unique_ids,
        comparison_json=comparison_json,
    )
    try:
        db.add(comp)
        db.commit()
        db.refresh(comp)
        return comp
    except Exception:
        db.rollback()
        raise


def list_simulation_comparisons(
    db: Session,
    owner_user_id: str,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    limit, offset = _clamp_pagination(limit, offset)
    total = int(
        db.execute(
            select(func.count(SimulationComparison.id)).where(
                SimulationComparison.owner_user_id == owner_user_id
            )
        ).scalar_one()
    )
    rows = db.execute(
        select(SimulationComparison)
        .where(SimulationComparison.owner_user_id == owner_user_id)
        .order_by(SimulationComparison.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_comparison(r) for r in rows],
    }


def get_simulation_comparison(
    db: Session,
    comparison_id: str,
    owner_user_id: str,
) -> SimulationComparison | None:
    return db.execute(
        select(SimulationComparison).where(
            SimulationComparison.id == comparison_id,
            SimulationComparison.owner_user_id == owner_user_id,
        )
    ).scalar_one_or_none()


def delete_simulation_comparison(
    db: Session,
    comparison_id: str,
    owner_user_id: str,
) -> bool:
    row = get_simulation_comparison(db=db, comparison_id=comparison_id, owner_user_id=owner_user_id)
    if row is None:
        return False
    try:
        db.delete(row)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def serialize_report_record(row: ReportRecord) -> dict[str, Any]:
    return {
        "id": row.id,
        "supplier_id": row.supplier_id,
        "feature_period": row.feature_period,
        "include_simulation": row.include_simulation,
        "scenario_type": row.scenario_type,
        "severity": row.severity,
        "filename": row.filename,
        "binary_stored": False,
        "data_origin": row.data_origin,
        "is_synthetic": True,
        "created_at": _iso_utc(row.created_at),
    }


def save_report_record(
    db: Session,
    supplier_id: str,
    feature_period: str,
    include_simulation: bool,
    scenario_type: str | None,
    severity: float | None,
    filename: str,
    owner_user_id: str | None = None,
) -> ReportRecord:
    row = ReportRecord(
        owner_user_id=owner_user_id,
        supplier_id=supplier_id,
        feature_period=feature_period,
        include_simulation=include_simulation,
        scenario_type=scenario_type if include_simulation else None,
        severity=float(severity) if include_simulation and severity is not None else None,
        filename=filename,
        data_origin="synthetic",
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    except Exception:
        db.rollback()
        raise


def list_report_records(
    db: Session,
    owner_user_id: str,
    limit: int = 20,
    offset: int = 0,
    supplier_id: str | None = None,
) -> dict[str, Any]:
    limit, offset = _clamp_pagination(limit, offset)
    stmt = select(ReportRecord).where(ReportRecord.owner_user_id == owner_user_id)
    count_stmt = select(func.count(ReportRecord.id)).where(
        ReportRecord.owner_user_id == owner_user_id
    )
    if supplier_id:
        stmt = stmt.where(ReportRecord.supplier_id == supplier_id)
        count_stmt = count_stmt.where(ReportRecord.supplier_id == supplier_id)
    total = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(
        stmt.order_by(ReportRecord.created_at.desc()).limit(limit).offset(offset)
    ).scalars().all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_report_record(r) for r in rows],
    }


def get_report_record(
    db: Session,
    report_id: str,
    owner_user_id: str,
) -> ReportRecord | None:
    return db.execute(
        select(ReportRecord).where(
            ReportRecord.id == report_id,
            ReportRecord.owner_user_id == owner_user_id,
        )
    ).scalar_one_or_none()


def delete_report_record(
    db: Session,
    report_id: str,
    owner_user_id: str,
) -> bool:
    row = get_report_record(db=db, report_id=report_id, owner_user_id=owner_user_id)
    if row is None:
        return False
    try:
        db.delete(row)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise


def serialize_conversation_summary(row: AssistantConversation) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "message_count": len(row.messages),
        "created_at": _iso_utc(row.created_at),
        "updated_at": _iso_utc(row.updated_at),
        "data_origin": "synthetic",
        "is_synthetic": True,
    }


def serialize_conversation_detail(row: AssistantConversation) -> dict[str, Any]:
    return {
        **serialize_conversation_summary(row),
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "created_at": _iso_utc(m.created_at),
            }
            for m in row.messages
        ],
    }


def create_assistant_conversation(
    db: Session,
    title: str,
    messages: list[dict[str, str]],
    owner_user_id: str | None = None,
) -> AssistantConversation:
    cleaned_title = title.strip()
    if not cleaned_title:
        raise ValueError("Conversation title must not be empty.")
    conv = AssistantConversation(owner_user_id=owner_user_id, title=cleaned_title)
    for msg in messages:
        role = str(msg.get("role", "")).strip().lower()
        if role not in ("user", "assistant"):
            raise ValueError(f"Invalid message role '{role}'. Allowed: user, assistant.")
        content = str(msg.get("content", "")).strip()
        if not content:
            raise ValueError("Message content must not be empty.")
        conv.messages.append(AssistantMessage(role=role, content=content))
    try:
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv
    except Exception:
        db.rollback()
        raise


def list_assistant_conversations(
    db: Session,
    owner_user_id: str,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    limit, offset = _clamp_pagination(limit, offset)
    total = int(
        db.execute(
            select(func.count(AssistantConversation.id)).where(
                AssistantConversation.owner_user_id == owner_user_id
            )
        ).scalar_one()
    )
    rows = db.execute(
        select(AssistantConversation)
        .where(AssistantConversation.owner_user_id == owner_user_id)
        .order_by(AssistantConversation.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_conversation_summary(r) for r in rows],
    }


def get_assistant_conversation(
    db: Session,
    conversation_id: str,
    owner_user_id: str,
) -> AssistantConversation | None:
    return db.execute(
        select(AssistantConversation).where(
            AssistantConversation.id == conversation_id,
            AssistantConversation.owner_user_id == owner_user_id,
        )
    ).scalar_one_or_none()


def delete_assistant_conversation(
    db: Session,
    conversation_id: str,
    owner_user_id: str,
) -> bool:
    row = get_assistant_conversation(
        db=db,
        conversation_id=conversation_id,
        owner_user_id=owner_user_id,
    )
    if row is None:
        return False
    try:
        db.delete(row)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
