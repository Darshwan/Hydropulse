"""HydroPulse Streamlit frontend.

Three pages:
1. Run Pipeline
2. Investment Memos
3. Project Intelligence

The app keeps a lightweight SQLite memo index so previously generated memos can
be browsed from the UI even though the source artifacts are stored as Markdown
and JSON files in `output/`.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from src.asyncio_compat import ensure_windows_proactor_event_loop
from src.analytics.promoter_profile import build_reliability_score, refresh_promoter_metrics
from src.doed_scraper import ensure_investment_projects_view
from src.env_loader import load_env_file
from src.orchestrator import HydroPulseOrchestrator


ensure_windows_proactor_event_loop()
load_env_file(Path(__file__).parent / ".env")


DB_PATH = Path(os.getenv("HYDROPULSE_SIGNAL_DB", "data/hydropulse.sqlite"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "output"))
PAGE_OPTIONS = ["🏠 Run Pipeline", "📋 Memos", "📊 Intelligence"]


@dataclass(frozen=True)
class MemoRecord:
    memo_id: str
    project_id: str
    project_name: str
    created_at: str
    viability_score: float
    recommendation: str
    memo_path: str
    state_path: str
    memo_content: str
    project_json: str
    auditor_json: str
    skeptic_json: str


def _ensure_dirs() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _safe_json_loads(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _coerce_float(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    text = re.sub(r"\s+", " ", str(value)).strip().replace(",", "")
    match = re.search(r"[-+]?\d*\.?\d+", text)
    if not match:
        return default
    try:
        return float(match.group(0))
    except ValueError:
        return default


def _format_nrs(value: float | int | None) -> str:
    amount = float(value or 0)
    sign = "-" if amount < 0 else ""
    integer = int(abs(amount))
    if integer < 1000:
        return f"NRs {sign}{integer}"

    raw = str(integer)
    last_three = raw[-3:]
    remaining = raw[:-3]
    chunks: list[str] = []
    while remaining:
        chunks.insert(0, remaining[-2:])
        remaining = remaining[:-2]
    return f"NRs {sign}{','.join(chunks + [last_three])}"


def _score_color(score: float) -> str:
    if score >= 70:
        return "#127c4f"
    if score >= 50:
        return "#b7791f"
    return "#b42318"


def _score_label(score: float) -> str:
    if score >= 70:
        return "Strong"
    if score >= 50:
        return "Watchlist"
    return "Weak"


def _app_css() -> None:
    st.markdown(
        """
        <style>
            .stApp {
                background:
                    radial-gradient(circle at top left, rgba(17, 94, 89, 0.10), transparent 28%),
                    radial-gradient(circle at top right, rgba(245, 158, 11, 0.10), transparent 24%),
                    linear-gradient(180deg, #f7fbff 0%, #fbfcfe 55%, #ffffff 100%);
            }
            .hp-shell {
                border: 1px solid rgba(15, 23, 42, 0.08);
                border-radius: 18px;
                background: rgba(255, 255, 255, 0.82);
                box-shadow: 0 12px 36px rgba(15, 23, 42, 0.06);
                padding: 1rem 1rem 0.85rem 1rem;
                margin-bottom: 1rem;
            }
            .hp-hero {
                padding: 1.2rem 1.2rem 0.8rem 1.2rem;
                border-radius: 22px;
                background: linear-gradient(135deg, #0f172a 0%, #0f766e 52%, #1d4ed8 100%);
                color: #ffffff;
                box-shadow: 0 16px 40px rgba(15, 23, 42, 0.20);
                margin-bottom: 1rem;
            }
            .hp-hero h1 {
                margin: 0;
                font-size: 2.15rem;
                letter-spacing: -0.03em;
            }
            .hp-hero p {
                margin: 0.35rem 0 0 0;
                opacity: 0.92;
                font-size: 1rem;
            }
            .hp-subtle {
                color: #475569;
                font-size: 0.93rem;
            }
            .hp-card {
                border: 1px solid rgba(15, 23, 42, 0.09);
                border-radius: 16px;
                background: white;
                padding: 1rem;
                box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04);
            }
            .hp-card-title {
                font-size: 0.78rem;
                letter-spacing: 0.12em;
                text-transform: uppercase;
                color: #64748b;
                margin-bottom: 0.45rem;
            }
            .hp-metric {
                font-size: 1.9rem;
                font-weight: 700;
                line-height: 1.1;
                color: #0f172a;
            }
            .hp-muted {
                color: #64748b;
                font-size: 0.9rem;
            }
            .hp-row {
                display: flex;
                gap: 0.8rem;
                flex-wrap: wrap;
                align-items: stretch;
            }
            .hp-pill {
                display: inline-flex;
                align-items: center;
                border-radius: 999px;
                padding: 0.3rem 0.65rem;
                font-size: 0.78rem;
                font-weight: 700;
                background: #eff6ff;
                color: #1d4ed8;
            }
            .hp-pill.good { background: #ecfdf3; color: #067647; }
            .hp-pill.watch { background: #fffbeb; color: #b45309; }
            .hp-pill.bad { background: #fef2f2; color: #b42318; }
            .hp-memo-item {
                border: 1px solid rgba(15, 23, 42, 0.10);
                border-radius: 14px;
                padding: 0.85rem 0.95rem;
                background: #ffffff;
                margin-bottom: 0.6rem;
            }
            .hp-memo-grid {
                display: grid;
                grid-template-columns: 1.4fr 0.7fr 0.7fr 0.8fr 0.6fr;
                gap: 0.75rem;
                align-items: center;
            }
            .hp-memo-title {
                font-weight: 700;
                color: #0f172a;
                margin-bottom: 0.15rem;
            }
            .hp-memo-meta {
                color: #64748b;
                font-size: 0.88rem;
            }
            .hp-gauge {
                width: 100%;
                height: 16px;
                border-radius: 999px;
                background: #e2e8f0;
                overflow: hidden;
                margin-top: 0.35rem;
                margin-bottom: 0.15rem;
            }
            .hp-gauge > div {
                height: 100%;
                border-radius: 999px;
            }
            .hp-section {
                margin-top: 1rem;
            }
            .hp-small {
                font-size: 0.88rem;
                color: #475569;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _memo_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS memo_index (
            memo_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            project_name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            recommendation TEXT NOT NULL,
            viability_score REAL NOT NULL,
            memo_path TEXT NOT NULL,
            state_path TEXT NOT NULL,
            memo_content TEXT NOT NULL,
            project_json TEXT NOT NULL,
            auditor_json TEXT NOT NULL,
            skeptic_json TEXT NOT NULL,
            source_updated_at TEXT NOT NULL
        )
        """
    )


def _memo_header_value(pattern: str, text: str, default: str = "") -> str:
    match = re.search(pattern, text, flags=re.MULTILINE)
    if not match:
        return default
    return match.group(1).strip()


def _parse_memo_file(memo_path: Path) -> dict[str, Any]:
    content = memo_path.read_text(encoding="utf-8")
    stat = memo_path.stat()
    fallback_date = datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat().replace("+00:00", "Z")
    return {
        "memo_id": _memo_header_value(r"\*\*Memo ID:\*\*\s*(.+)", content, memo_path.stem.upper()),
        "project_name": _memo_header_value(r"\*\*Project:\*\*\s*(.+)", content, "Unknown"),
        "created_at": _memo_header_value(r"\*\*Date:\*\*\s*(.+)", content, fallback_date),
        "viability_score": _coerce_float(_memo_header_value(r"\*\*Viability Score:\*\*\s*(.+?)\s*/\s*100", content, "0")),
        "recommendation": _memo_header_value(r"\*\*Recommendation:\*\*\s*(.+)", content, "N/A"),
        "memo_content": content,
    }


def _artifact_pairs(output_dir: Path) -> list[tuple[Path, Path | None]]:
    pairs: list[tuple[Path, Path | None]] = []
    for memo_path in sorted(output_dir.glob("investment_memo_*.md"), reverse=True):
        suffix = memo_path.stem.replace("investment_memo_", "")
        state_path = output_dir / f"workflow_state_{suffix}.json"
        pairs.append((memo_path, state_path if state_path.exists() else None))
    return pairs


def _sync_memo_index() -> None:
    _ensure_dirs()
    with sqlite3.connect(DB_PATH) as connection:
        _memo_schema(connection)

        for memo_path, state_path in _artifact_pairs(OUTPUT_DIR):
            parsed = _parse_memo_file(memo_path)
            state_data = _safe_json_loads(state_path.read_text(encoding="utf-8") if state_path else None)
            memo_data = state_data.get("investment_memo") or {}
            project_data = state_data.get("project") or {}
            auditor_data = state_data.get("auditor_findings") or {}
            skeptic_data = state_data.get("skeptic_findings") or {}

            memo_id = str(memo_data.get("memo_id") or parsed["memo_id"])
            project_name = str(project_data.get("project_name") or parsed["project_name"] or "Unknown")
            project_id = str(state_data.get("project_id") or project_data.get("project_id") or "Unknown")
            viability_score = _coerce_float(memo_data.get("viability_score"), parsed["viability_score"])
            recommendation = str(memo_data.get("recommendation") or parsed["recommendation"] or "N/A")

            payload = (
                memo_id,
                project_id,
                project_name,
                str(parsed["created_at"]),
                recommendation,
                viability_score,
                str(memo_path),
                str(state_path) if state_path else "",
                parsed["memo_content"],
                json.dumps(project_data, ensure_ascii=False),
                json.dumps(auditor_data, ensure_ascii=False),
                json.dumps(skeptic_data, ensure_ascii=False),
                _utc_now_iso(),
            )

            connection.execute(
                """
                INSERT INTO memo_index (
                    memo_id,
                    project_id,
                    project_name,
                    created_at,
                    recommendation,
                    viability_score,
                    memo_path,
                    state_path,
                    memo_content,
                    project_json,
                    auditor_json,
                    skeptic_json,
                    source_updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(memo_id) DO UPDATE SET
                    project_id = excluded.project_id,
                    project_name = excluded.project_name,
                    created_at = excluded.created_at,
                    recommendation = excluded.recommendation,
                    viability_score = excluded.viability_score,
                    memo_path = excluded.memo_path,
                    state_path = excluded.state_path,
                    memo_content = excluded.memo_content,
                    project_json = excluded.project_json,
                    auditor_json = excluded.auditor_json,
                    skeptic_json = excluded.skeptic_json,
                    source_updated_at = excluded.source_updated_at
                """,
                payload,
            )

        connection.commit()


def _load_memo_records() -> list[MemoRecord]:
    _sync_memo_index()
    with sqlite3.connect(DB_PATH) as connection:
        _memo_schema(connection)
        rows = connection.execute(
            """
            SELECT
                memo_id,
                project_id,
                project_name,
                created_at,
                viability_score,
                recommendation,
                memo_path,
                state_path,
                memo_content,
                project_json,
                auditor_json,
                skeptic_json
            FROM memo_index
            ORDER BY datetime(created_at) DESC, memo_id DESC
            """
        ).fetchall()

    return [
        MemoRecord(
            memo_id=str(row[0]),
            project_id=str(row[1]),
            project_name=str(row[2]),
            created_at=str(row[3]),
            viability_score=_coerce_float(row[4]),
            recommendation=str(row[5]),
            memo_path=str(row[6]),
            state_path=str(row[7]),
            memo_content=str(row[8]),
            project_json=str(row[9]),
            auditor_json=str(row[10]),
            skeptic_json=str(row[11]),
        )
        for row in rows
    ]


def _load_projects() -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()

    refresh_promoter_metrics(DB_PATH)
    with sqlite3.connect(DB_PATH) as connection:
        ensure_investment_projects_view(connection)
        rows = connection.execute(
            """
            SELECT
                project_id,
                project_name,
                location,
                license_type,
                issued_date,
                authority,
                license_number,
                source_url,
                metadata_json,
                first_seen_at,
                last_seen_at
            FROM investment_projects
            ORDER BY last_seen_at DESC
            """
        ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        metadata = _safe_json_loads(row[8])
        promoter = metadata.get("promoter") or metadata.get("Promoter") or "Unknown"
        capacity = _coerce_float(metadata.get("capacity_mw") or metadata.get("Capacity (MW)") or metadata.get("column_2"))
        project_stage = (
            metadata.get("project_stage")
            or metadata.get("stage")
            or metadata.get("status")
            or "unknown"
        )
        items.append(
            {
                "project_id": row[0],
                "project_name": row[1],
                "location": row[2],
                "license_type": row[3],
                "issued_date": row[4],
                "authority": row[5],
                "license_number": row[6],
                "source_url": row[7],
                "metadata_json": row[8],
                "first_seen_at": row[9],
                "last_seen_at": row[10],
                "promoter": promoter,
                "capacity_mw": capacity,
                "project_stage": project_stage,
                "status": metadata.get("status") or "active",
                "latitude": _coerce_float(metadata.get("latitude_decimal")),
                "longitude": _coerce_float(metadata.get("longitude_decimal")),
            }
        )

    df = pd.DataFrame(items)
    if not df.empty:
        df["first_seen_at"] = pd.to_datetime(df["first_seen_at"], errors="coerce", utc=True)
        df["last_seen_at"] = pd.to_datetime(df["last_seen_at"], errors="coerce", utc=True)
    return df


def _load_leaderboard() -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()

    refresh_promoter_metrics(DB_PATH)
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute(
            """
            SELECT
                promoter_name,
                normalized_promoter,
                total_projects,
                completed_projects,
                total_licensed_mw,
                completed_mw,
                delayed_construction_projects,
                success_rate,
                refreshed_at
            FROM PromoterProfile
            ORDER BY success_rate DESC, total_licensed_mw DESC
            """
        ).fetchall()

    if not rows:
        return pd.DataFrame()

    leaderboard = pd.DataFrame(
        rows,
        columns=[
            "promoter_name",
            "normalized_promoter",
            "total_projects",
            "completed_projects",
            "total_licensed_mw",
            "completed_mw",
            "delayed_construction_projects",
            "success_rate",
            "refreshed_at",
        ],
    )
    leaderboard["reliability_score"] = leaderboard.apply(
        lambda row: build_reliability_score(
            success_rate=float(row["success_rate"] or 0),
            delayed_construction_projects=int(row["delayed_construction_projects"] or 0),
            total_projects=int(row["total_projects"] or 0),
        ),
        axis=1,
    )
    leaderboard["success_rate_pct"] = leaderboard["success_rate"].astype(float) * 100
    leaderboard["reliability_pct"] = leaderboard["reliability_score"].astype(float) * 100
    return leaderboard.sort_values(["reliability_score", "total_licensed_mw"], ascending=[False, False])


def _memo_gauge(score: float) -> None:
    width = max(0.0, min(100.0, score))
    color = _score_color(score)
    st.markdown(
        f"""
        <div class="hp-card">
            <div class="hp-card-title">Viability</div>
            <div style="font-size: 2rem; font-weight: 800; line-height: 1;">{score:.1f}/100</div>
            <div class="hp-gauge"><div style="width:{width}%; background:{color};"></div></div>
            <div class="hp-small">{_score_label(score)} decision posture</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_waterfall_breakdown(breakdown: dict[str, Any]) -> None:
    """Render a compact waterfall-style visual bar showing score components."""
    fin_pts = breakdown.get("financial_points", 0)
    prom_pts = breakdown.get("promoter_points", 0)
    risk_pts = breakdown.get("risk_points", 0)
    pre_penalty = breakdown.get("pre_penalty_score", 0)
    penalty_applied = breakdown.get("penalty_applied", False)
    penalty_mult = breakdown.get("penalty_multiplier", 1.0)
    final_score = breakdown.get("display_score", 0)

    # Calculate proportions for visualization (max is 100 for easy normalization)
    max_score = 100
    fin_pct = min((fin_pts / max_score) * 100, 100) if max_score else 0
    prom_pct = min((prom_pts / max_score) * 100, 100) if max_score else 0
    risk_pct = min((risk_pts / max_score) * 100, 100) if max_score else 0

    # Penalty reduction visualization (only if penalty applied)
    penalty_reduction = pre_penalty - final_score if penalty_applied else 0
    penalty_pct = min((penalty_reduction / max_score) * 100, 100) if max_score and penalty_applied else 0

    # Build stacked bar HTML
    html = """
    <div style=\"margin-top: 1rem; margin-bottom: 1rem;\">
        <div style=\"display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem;\">
            <div style=\"flex: 1; display: flex; height: 2rem; border-radius: 0.25rem; overflow: hidden; background: #f0f0f0; border: 1px solid #ddd;\">
    """

    # Financial segment
    if fin_pct > 0:
        html += f"""
                <div style=\"width: {fin_pct}%; background: linear-gradient(90deg, #1f77b4, #0d47a1); display: flex; align-items: center; justify-content: center; color: white; font-size: 0.75rem; font-weight: 600; transition: all 0.2s;\">
                    {fin_pct:.0f}%
                </div>
        """

    # Promoter segment
    if prom_pct > 0:
        html += f"""
                <div style=\"width: {prom_pct}%; background: linear-gradient(90deg, #2ca02c, #1b5e1b); display: flex; align-items: center; justify-content: center; color: white; font-size: 0.75rem; font-weight: 600; transition: all 0.2s;\">
                    {prom_pct:.0f}%
                </div>
        """

    # Risk segment
    if risk_pct > 0:
        html += f"""
                <div style=\"width: {risk_pct}%; background: linear-gradient(90deg, #ff7f0e, #cc6600); display: flex; align-items: center; justify-content: center; color: white; font-size: 0.75rem; font-weight: 600; transition: all 0.2s;\">
                    {risk_pct:.0f}%
                </div>
        """

    # Penalty segment (red, shown as reduction)
    if penalty_pct > 0:
        html += f"""
                <div style=\"width: {penalty_pct}%; background: linear-gradient(90deg, #d62728, #990000); display: flex; align-items: center; justify-content: center; color: white; font-size: 0.75rem; font-weight: 600; transition: all 0.2s;\">
                    -{penalty_pct:.0f}%
                </div>
        """

    html += """
            </div>
            <div style=\"font-size: 0.9rem; font-weight: 700; min-width: 3rem; text-align: right;\">
                {:.1f}/100
            </div>
        </div>
        <div style=\"display: flex; gap: 1.5rem; font-size: 0.8rem; margin-top: 0.5rem;\">
    """.format(final_score)

    # Legend
    html += '<div style=\"display: flex; align-items: center; gap: 0.35rem;\"><div style=\"width: 0.75rem; height: 0.75rem; background: #1f77b4; border-radius: 0.125rem;\"></div><span>Financial</span></div>'
    html += '<div style=\"display: flex; align-items: center; gap: 0.35rem;\"><div style=\"width: 0.75rem; height: 0.75rem; background: #2ca02c; border-radius: 0.125rem;\"></div><span>Promoter</span></div>'
    html += '<div style=\"display: flex; align-items: center; gap: 0.35rem;\"><div style=\"width: 0.75rem; height: 0.75rem; background: #ff7f0e; border-radius: 0.125rem;\"></div><span>Risk</span></div>'
    if penalty_applied:
        html += '<div style=\"display: flex; align-items: center; gap: 0.35rem;\"><div style=\"width: 0.75rem; height: 0.75rem; background: #d62728; border-radius: 0.125rem;\"></div><span>Penalty</span></div>'
    html += """
        </div>
    </div>
    """

    components.html(html, height=120)


def _viability_breakdown(auditor_data: dict[str, Any], skeptic_data: dict[str, Any], final_score: float) -> dict[str, Any]:
    financial_score = _coerce_float(auditor_data.get("financial_score"), 0.5)
    track_record = _coerce_float(auditor_data.get("track_record_score"), 0.5)
    reliability = _coerce_float(auditor_data.get("promoter_reliability_score"), track_record)
    overall_risk_score = _coerce_float(skeptic_data.get("overall_risk_score"), 0.5)

    promoter_score = (track_record * 0.6) + (reliability * 0.4)
    risk_component = 1 - overall_risk_score

    financial_points = financial_score * 0.40 * 100
    promoter_points = promoter_score * 0.30 * 100
    risk_points = risk_component * 0.30 * 100
    pre_penalty_score = financial_points + promoter_points + risk_points

    penalty_applied = overall_risk_score > 0.75
    penalty_multiplier = 0.85 if penalty_applied else 1.0
    post_penalty_score = pre_penalty_score * penalty_multiplier

    return {
        "financial_points": financial_points,
        "promoter_points": promoter_points,
        "risk_points": risk_points,
        "pre_penalty_score": pre_penalty_score,
        "post_penalty_score": post_penalty_score,
        "penalty_applied": penalty_applied,
        "penalty_multiplier": penalty_multiplier,
        "overall_risk_score": overall_risk_score,
        "track_record": track_record,
        "reliability": reliability,
        "promoter_score": promoter_score,
        "display_score": final_score,
    }


def _risk_breakdown(skeptic_data: dict[str, Any]) -> None:
    risk_categories = skeptic_data.get("risk_categories") or {}
    if not risk_categories:
        st.info("No structured risk breakdown found for this memo.")
        return

    st.markdown("### Risk Breakdown")
    for category, details in risk_categories.items():
        raw_score = _coerce_float(details.get("score"))
        score = raw_score * 100 if raw_score <= 1 else raw_score
        severity = str(details.get("severity") or "unknown").title()
        issues = details.get("issues") or []
        with st.container(border=True):
            left, right = st.columns([0.75, 0.25])
            with left:
                st.markdown(f"**{category.replace('_', ' ').title()}**")
                st.caption(", ".join(str(issue) for issue in issues) if issues else "No issues listed.")
            with right:
                st.markdown(
                    f"<div class='hp-pill {('good' if severity.lower() == 'low' else 'watch' if severity.lower() == 'medium' else 'bad')}'>{severity}</div>",
                    unsafe_allow_html=True,
                )
                st.metric("Score", f"{score:.0f}/100")


def _render_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hp-hero">
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _nav_page() -> str:
    default = st.session_state.get("nav_page", PAGE_OPTIONS[0])
    if default not in PAGE_OPTIONS:
        default = PAGE_OPTIONS[0]
    return st.sidebar.selectbox("Navigate", PAGE_OPTIONS, index=PAGE_OPTIONS.index(default), key="nav_page")


def _render_sidebar() -> None:
    with st.sidebar:
        st.markdown("## HydroPulse")
        st.caption("Data management console for DoED intelligence and investment memos.")
        st.markdown("---")
        st.text_input("SQLite DB", value=str(DB_PATH), disabled=True)
        st.text_input("Output Folder", value=str(OUTPUT_DIR), disabled=True)
        if st.button("Refresh memo cache", use_container_width=True):
            _sync_memo_index()
            st.success("Memo cache refreshed.")
        st.markdown("---")


def _normalize_project_snapshot(project_data: dict[str, Any] | None, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    project_data = project_data or {}
    fallback = fallback or {}
    return {
        "project_name": str(project_data.get("project_name") or fallback.get("project_name") or "Unknown project"),
        "location": str(project_data.get("location") or fallback.get("location") or "Unknown location"),
        "promoter": str(project_data.get("promoter") or fallback.get("promoter") or "Unknown promoter"),
        "capacity_mw": _coerce_float(project_data.get("capacity_mw"), _coerce_float(fallback.get("capacity_mw"))),
        "project_stage": str(project_data.get("project_stage") or fallback.get("project_stage") or "unknown"),
    }


def _extract_project_snapshot_from_memo(memo_content: str) -> dict[str, Any]:
    def field_value(label: str, default: str = "") -> str:
        patterns = (
            rf"^-\s*\*\*{re.escape(label)}:\*\*\s*(.+)$",
            rf"^-\s*{re.escape(label)}:\s*(.+)$",
        )
        for pattern in patterns:
            match = re.search(pattern, memo_content, flags=re.IGNORECASE | re.MULTILINE)
            if match:
                return match.group(1).strip()
        return default

    return {
        "project_name": field_value("Name", "Unknown project"),
        "location": field_value("Location", "Unknown location"),
        "promoter": field_value("Promoter", "Unknown promoter"),
        "capacity_mw": _coerce_float(field_value("Capacity", "0")),
        "project_stage": field_value("Stage", "unknown"),
    }


def _run_pipeline_page() -> None:
    _render_header("HydroPulse", "Nepal hydropower investment intelligence with a pipeline-first workflow.")
    st.markdown(
        "<div class='hp-shell'>Run the latest DoED project through Scout, Auditor, Skeptic, and GP in one pass.</div>",
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.1, 0.9])
    with left:
        st.subheader("Pipeline Control")
        st.caption("This uses the live SQLite-backed DoED signal store and exports a markdown memo plus workflow JSON.")
        if st.button("Run Pipeline on Latest DoED Project", type="primary", use_container_width=True):
            with st.status("Running pipeline...", expanded=True) as status:
                try:
                    orchestrator = HydroPulseOrchestrator()
                    state: dict[str, Any] = {
                        "project": {},
                        "project_id": "",
                        "auditor_findings": None,
                        "skeptic_findings": None,
                        "investment_memo": None,
                        "source_signal_id": None,
                        "error": None,
                    }

                    st.write("Scout scanning DoED and syncing new licenses...")
                    state = orchestrator._node_scout(state)
                    scout_error = state.get("error")
                    if scout_error:
                        status.update(label="No new DoED signal", state="complete")
                        if scout_error == "No pending DoED signals in SQLite store":
                            st.info("No new DoED signals are pending right now. The latest memo is already up to date.")
                        else:
                            st.error(f"Scout failed: {scout_error}")
                        return

                    project = state.get("project") or {}
                    st.write(f"Scout complete: {project.get('project_name', 'Unknown project')}")

                    st.write("Auditor reviewing promoter financials and track record...")
                    state = orchestrator._node_auditor(state)
                    if state.get("error"):
                        status.update(label="Pipeline failed", state="error")
                        st.error(f"Auditor failed: {state['error']}")
                        return
                    st.write("Auditor complete")

                    st.write("Skeptic red-teaming geological, political, and supply-chain risks...")
                    state = orchestrator._node_skeptic(state)
                    if state.get("error"):
                        status.update(label="Pipeline failed", state="error")
                        st.error(f"Skeptic failed: {state['error']}")
                        return
                    st.write("Skeptic complete")

                    st.write("GP synthesizing the investment memo...")
                    state = orchestrator._node_gp(state)
                    if state.get("error"):
                        status.update(label="Pipeline failed", state="error")
                        st.error(f"GP failed: {state['error']}")
                        return
                    st.write("GP memo generated")

                    results = orchestrator.export_results(state, output_dir=str(OUTPUT_DIR))
                    _sync_memo_index()
                    st.session_state["latest_pipeline_result"] = state
                    memo = state.get("investment_memo") or {}
                    memo_id = str(memo.get("memo_id") or "")
                    if memo_id:
                        st.session_state["latest_pipeline_memo_id"] = memo_id
                        st.session_state["selected_memo_id"] = memo_id
                    st.session_state["nav_page"] = "📋 Memos"
                    status.update(label="Pipeline complete", state="complete")
                    st.success(f"Pipeline finished. Memo exported to {results.get('memo')}")
                    st.rerun()
                except Exception as exc:
                    status.update(label="Pipeline failed", state="error")
                    st.error(f"Pipeline failed: {exc}")

    with right:
        st.subheader("What happens")
        st.markdown(
            """
            <div class="hp-card">
                <div class="hp-card-title">Flow</div>
                <div class="hp-row">
                    <span class="hp-pill">Scout</span>
                    <span class="hp-pill">Auditor</span>
                    <span class="hp-pill">Skeptic</span>
                    <span class="hp-pill">GP</span>
                </div>
                <p class="hp-muted" style="margin-top:0.85rem;">
                    Scout syncs the latest DoED signal into SQLite, Auditor scores the promoter,
                    Skeptic stress-tests the risks, and GP writes the final memo.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="hp-card">
                <div class="hp-card-title">Output</div>
                <div class="hp-muted">Each successful run produces:</div>
                <ul class="hp-small">
                    <li>Markdown memo in <code>output/</code></li>
                    <li>Workflow state JSON in <code>output/</code></li>
                    <li>SQLite memo index for browsing in this app</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _memo_card(record: MemoRecord) -> None:
    score = float(record.viability_score or 0)
    color = _score_color(score)
    pill_class = "good" if score >= 70 else "watch" if score >= 50 else "bad"
    col1, col2, col3, col4, col5 = st.columns([1.5, 0.9, 0.9, 0.9, 0.6])
    with col1:
        st.markdown(
            f"""
            <div class="hp-memo-title">{record.project_name}</div>
            <div class="hp-memo-meta">{record.memo_id} | {record.project_id}</div>
            """,
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(f"<div class='hp-pill {pill_class}'>{record.recommendation}</div>", unsafe_allow_html=True)
    with col3:
        st.markdown(f"<div class='hp-small'><strong>{score:.1f}/100</strong></div>", unsafe_allow_html=True)
    with col4:
        st.markdown(f"<div class='hp-small'>{record.created_at}</div>", unsafe_allow_html=True)
    with col5:
        if st.button("Open", key=f"open_{record.memo_id}", use_container_width=True):
            st.session_state["selected_memo_id"] = record.memo_id
            st.session_state["memo_selectbox"] = record.memo_id
            st.rerun()
    st.markdown(f"<div class='hp-gauge'><div style='width:{score:.1f}%; background:{color};'></div></div>", unsafe_allow_html=True)


def _memo_detail(record: MemoRecord) -> None:
    project_data = _safe_json_loads(record.project_json)
    auditor_data = _safe_json_loads(record.auditor_json)
    skeptic_data = _safe_json_loads(record.skeptic_json)
    latest_state = st.session_state.get("latest_pipeline_result") or {}
    latest_project = latest_state.get("project") if isinstance(latest_state, dict) else {}
    latest_memo_id = st.session_state.get("latest_pipeline_memo_id")
    memo_fallback = _extract_project_snapshot_from_memo(record.memo_content)
    score = float(record.viability_score or 0)
    breakdown = _viability_breakdown(auditor_data, skeptic_data, score)

    if latest_memo_id == record.memo_id or not project_data:
        project_data = _normalize_project_snapshot(project_data, latest_project or memo_fallback)
    else:
        project_data = _normalize_project_snapshot(project_data, memo_fallback)

    score_color = _score_color(score)
    st.markdown(f"## {record.project_name}")
    st.caption(f"{record.memo_id}  |  Created {record.created_at}")

    k1, k2, k3 = st.columns(3)
    k1.metric("Viability Score", f"{score:.1f}/100")
    k2.metric("Recommendation", record.recommendation)
    k3.metric("Project ID", record.project_id)

    st.markdown(
        f"""
        <div class="hp-card">
            <div class="hp-card-title">Decision Gauge</div>
            <div style="font-size: 2.2rem; font-weight: 800; line-height: 1;">{score:.1f}</div>
            <div class="hp-gauge"><div style="width:{score:.1f}%; background:{score_color};"></div></div>
            <div class="hp-small">{_score_label(score)} investment posture</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    memo_side, risk_side = st.columns([1.15, 0.85])
    with memo_side:
        st.markdown("### Memo Preview")
        st.markdown(record.memo_content)
        st.download_button(
            "Download memo as .md",
            data=record.memo_content,
            file_name=Path(record.memo_path).name,
            mime="text/markdown",
            use_container_width=True,
        )

    with risk_side:
        st.markdown("### Project Snapshot")
        st.markdown(
            f"""
            <div class="hp-card">
                <div class="hp-card-title">Project</div>
                <div class="hp-muted">{project_data.get('location', 'Unknown location')}</div>
                <div style="font-size: 1.15rem; font-weight: 700; margin-top: 0.35rem;">{project_data.get('promoter', 'Unknown promoter')}</div>
                <div class="hp-small" style="margin-top: 0.5rem;">Capacity: {_coerce_float(project_data.get('capacity_mw')):,.2f} MW</div>
                <div class="hp-small">Project stage: {project_data.get('project_stage', 'unknown')}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if auditor_data:
            st.markdown("### Auditor Summary")
            st.markdown(
                f"""
                <div class="hp-card">
                    <div class="hp-small">Financial score</div>
                    <div style="font-size: 1.4rem; font-weight: 700;">{_coerce_float(auditor_data.get('financial_score')):.2f}</div>
                    <div class="hp-small">Track record score: {_coerce_float(auditor_data.get('track_record_score')):.3f}</div>
                    <div class="hp-small">Confidence: {_coerce_float(auditor_data.get('confidence')):.2f}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("### Score Breakdown")
        penalty_note = (
            f"High-risk penalty applied (x{breakdown['penalty_multiplier']:.2f})"
            if breakdown["penalty_applied"]
            else "No high-risk penalty"
        )
        
        # Render waterfall visualization
        _render_waterfall_breakdown(breakdown)
        
        st.markdown(
            f"""
            <div class="hp-card">
                <div class="hp-small">Financial contribution</div>
                <div style="font-size: 1.1rem; font-weight: 700;">{breakdown['financial_points']:.2f} pts</div>
                <div class="hp-small" style="margin-top: 0.35rem;">Promoter contribution</div>
                <div style="font-size: 1.1rem; font-weight: 700;">{breakdown['promoter_points']:.2f} pts</div>
                <div class="hp-small" style="margin-top: 0.35rem;">Risk contribution</div>
                <div style="font-size: 1.1rem; font-weight: 700;">{breakdown['risk_points']:.2f} pts</div>
                <div class="hp-small" style="margin-top: 0.5rem;">Pre-penalty score: {breakdown['pre_penalty_score']:.2f}</div>
                <div class="hp-small">{penalty_note}</div>
                <div class="hp-small">Risk score: {breakdown['overall_risk_score']:.2f}</div>
                <div class="hp-small">Displayed score: {breakdown['display_score']:.1f}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        _risk_breakdown(skeptic_data)


def _memos_page() -> None:
    _render_header("Investment Memos", "A browsable archive of LP-ready memo outputs stored in SQLite and the output folder.")

    records = _load_memo_records()
    if not records:
        st.info("No memos found yet. Run the pipeline first.")
        return

    default_memo_id = st.session_state.get("selected_memo_id", records[0].memo_id)
    memo_ids = [record.memo_id for record in records]
    if default_memo_id not in memo_ids:
        default_memo_id = memo_ids[0]

    st.markdown("### Recent Memos")
    recent_limit = 2
    recent_records = records[:recent_limit]
    older_records = records[recent_limit:]
    for record in recent_records:
        with st.container(border=True):
            _memo_card(record)

    if older_records:
        with st.expander(f"Show {len(older_records)} more memos"):
            for record in older_records:
                with st.container(border=True):
                    _memo_card(record)

    st.markdown("---")
    selected_memo_id = st.selectbox(
        "Open memo",
        memo_ids,
        index=memo_ids.index(default_memo_id),
        format_func=lambda memo_id: next(
            f"{record.project_name} | {record.recommendation} | {record.viability_score:.1f}/100"
            for record in records
            if record.memo_id == memo_id
        ),
        key="memo_selectbox",
    )
    st.session_state["selected_memo_id"] = selected_memo_id

    selected = next(record for record in records if record.memo_id == selected_memo_id)
    _memo_detail(selected)


def _project_intelligence_page() -> None:
    _render_header("Project Intelligence", "Live DoED inventory, project filters, and promoter reliability ranking.")

    df = _load_projects()
    leaderboard = _load_leaderboard()

    if df.empty:
        st.warning("No project records found in SQLite yet. Run the pipeline or sync DoED data first.")
        return

    top1, top2, top3, top4 = st.columns(4)
    top1.metric("Projects", len(df))
    top2.metric("Unique Promoters", int(df["promoter"].fillna("").replace("", pd.NA).dropna().nunique()))
    top3.metric("With Coordinates", int((df["latitude"].notna() & df["longitude"].notna()).sum()))
    top4.metric("Total Capacity (MW)", f"{float(df['capacity_mw'].fillna(0).sum()):,.2f}")

    with st.sidebar:
        st.markdown("### Project Filters")
        max_capacity = float(df["capacity_mw"].fillna(0).max()) if not df.empty else 1.0
        capacity_range = st.slider(
            "Capacity (MW)",
            min_value=0.0,
            max_value=max(1.0, max_capacity),
            value=(0.0, max(1.0, max_capacity)),
        )
        stages = ["All"] + sorted(x for x in df["project_stage"].fillna("unknown").astype(str).unique().tolist())
        locations = ["All"] + sorted(x for x in df["location"].fillna("Unknown").astype(str).unique().tolist())
        selected_stage = st.selectbox("Stage", stages)
        selected_location = st.selectbox("Location", locations)
        promoter_query = st.text_input("Search promoter")

    filtered = df.copy()
    filtered = filtered[filtered["capacity_mw"].fillna(0).between(capacity_range[0], capacity_range[1])]
    if selected_stage != "All":
        filtered = filtered[filtered["project_stage"].astype(str) == selected_stage]
    if selected_location != "All":
        filtered = filtered[filtered["location"].astype(str) == selected_location]
    if promoter_query.strip():
        q = promoter_query.strip().lower()
        mask = (
            filtered["project_name"].fillna("").str.lower().str.contains(q)
            | filtered["promoter"].fillna("").str.lower().str.contains(q)
            | filtered["location"].fillna("").str.lower().str.contains(q)
        )
        filtered = filtered[mask]

    st.markdown("### DoED Project Table")
    st.dataframe(
        filtered[
            [
                "project_id",
                "project_name",
                "promoter",
                "location",
                "project_stage",
                "capacity_mw",
                "license_type",
                "status",
                "last_seen_at",
                "source_url",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "source_url": st.column_config.LinkColumn("Source URL"),
            "capacity_mw": st.column_config.NumberColumn("Capacity (MW)", format="%.3f"),
        },
    )

    st.download_button(
        "Download filtered projects as CSV",
        data=filtered.to_csv(index=False).encode("utf-8"),
        file_name="hydropulse_projects_filtered.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.markdown("### Promoter Reliability Leaderboard")
    if leaderboard.empty:
        st.info("No promoter metrics available yet.")
    else:
        st.dataframe(
            leaderboard[
                [
                    "promoter_name",
                    "total_projects",
                    "completed_projects",
                    "total_licensed_mw",
                    "completed_mw",
                    "success_rate_pct",
                    "reliability_pct",
                    "delayed_construction_projects",
                ]
            ],
            width="stretch",
            hide_index=True,
            column_config={
                "success_rate_pct": st.column_config.NumberColumn("Success Rate (%)", format="%.2f"),
                "reliability_pct": st.column_config.NumberColumn("Reliability (%)", format="%.2f"),
                "total_licensed_mw": st.column_config.NumberColumn("Total Licensed MW", format="%.2f"),
                "completed_mw": st.column_config.NumberColumn("Completed MW", format="%.2f"),
            },
        )


def main() -> None:
    _ensure_dirs()
    st.set_page_config(page_title="HydroPulse", page_icon="⚡", layout="wide")
    _app_css()
    _render_sidebar()
    page = _nav_page()

    if page == "🏠 Run Pipeline":
        _run_pipeline_page()
    elif page == "📋 Memos":
        _memos_page()
    else:
        _project_intelligence_page()


if __name__ == "__main__":
    main()