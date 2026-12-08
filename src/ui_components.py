"""Reusable Flet 1.x UI components for the TIRTHA water monitoring platform."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

import flet as ft

from tirtha_core import (
    MonitoringNode,
    PipelineConnection,
    SuspectedSegment,
    ThresholdConfig,
    evaluate_node_status,
)

# Visual identity: Navy blue, water blue, cyan, light blue-grey surface
NAVY = "#0B2545"
WATER_BLUE = "#0077B6"
CYAN = "#00A8E8"
CYAN_TINT = "#E0F4FC"
BG = "#F2F6FA"
SURFACE = "#FFFFFF"
LINE = "#D6E2EE"
TRACK = "#E3ECF4"
INK = "#0F172A"
MUTED = "#52657A"

STATUS_COLORS: Dict[str, Tuple[str, str]] = {
    "Normal": ("#16A34A", "#FFFFFF"),
    "Attention Required": ("#EAB308", "#0F172A"),
    "Warning": ("#EAB308", "#0F172A"),
    "Abnormal Reading": ("#DC2626", "#FFFFFF"),
    "Critical": ("#DC2626", "#FFFFFF"),
    "Data Unavailable": ("#64748B", "#FFFFFF"),
    "Offline": ("#64748B", "#FFFFFF"),
}


def card(content: ft.Control, padding: int = 16, border_color: str = LINE) -> ft.Container:
    """Standard rounded TIRTHA card container."""
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=SURFACE,
        border_radius=16,
        border=ft.Border.all(1, border_color),
    )


def status_pill(label: str) -> ft.Container:
    """Color-coded status badge for node or sensor state."""
    bg, fg = STATUS_COLORS.get(label, ("#64748B", "#FFFFFF"))
    return ft.Container(
        content=ft.Text(label, size=11, weight=ft.FontWeight.W_600, color=fg),
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border_radius=14,
        bgcolor=bg,
    )


def kpi_chip(label: str, value: str, color: str = WATER_BLUE) -> ft.Container:
    """Compact metric chip for Engineer/Admin summary strips."""
    return ft.Container(
        expand=True,
        padding=12,
        bgcolor=SURFACE,
        border_radius=14,
        border=ft.Border.all(1, LINE),
        content=ft.Column(
            [
                ft.Text(label, size=11, color=MUTED),
                ft.Text(value, size=20, weight=ft.FontWeight.W_700, color=color),
            ],
            spacing=2,
        ),
    )


def sensor_card(
    icon,
    label: str,
    value_text: str,
    unit: str,
    status: str,
    progress: float = 0.0,
) -> ft.Container:
    """Live sensor card showing value (0 when disconnected), unit, and status."""
    bg, _ = STATUS_COLORS.get(status, ("#64748B", "#FFFFFF"))
    return ft.Container(
        expand=True,
        padding=14,
        bgcolor=SURFACE,
        border_radius=16,
        border=ft.Border.all(1, LINE),
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Row(
                            [ft.Icon(icon, color=WATER_BLUE, size=18), ft.Text(label, size=13, color=MUTED)],
                            spacing=6,
                        ),
                        status_pill(status),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row(
                    [
                        ft.Text(value_text, size=26, weight=ft.FontWeight.W_700, color=INK),
                        ft.Text(unit, size=12, color=MUTED),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.END,
                ),
                ft.ProgressBar(value=max(0.0, min(1.0, progress)), color=bg, bgcolor=TRACK),
            ],
            spacing=8,
        ),
    )


def bar_chart_card(
    title: str,
    subtitle: str,
    points: List[Tuple[str, float]],
    empty_message: str = "No live readings (nodes disconnected — values are 0)",
) -> ft.Container:
    """Responsive column bar chart for hourly/daily/weekly/monthly trends."""
    if not points:
        body: List[ft.Control] = [
            ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=INK),
            ft.Text(subtitle, size=12, color=MUTED),
            ft.Container(
                height=96,
                alignment=ft.Alignment(0, 0),
                bgcolor=BG,
                border_radius=12,
                content=ft.Text(empty_message, size=12, color=MUTED, text_align=ft.TextAlign.CENTER),
            ),
        ]
        return card(ft.Column(body, spacing=8))

    values = [v for _, v in points]
    top = max(5.0, max(values) * 1.15)
    bars: List[ft.Control] = []
    for label, val in points:
        bar_color = "#16A34A" if val <= 1.5 else "#EAB308" if val <= 5.0 else "#DC2626"
        bars.append(
            ft.Column(
                [
                    ft.Container(
                        height=max(6.0, (val / top) * 86.0),
                        bgcolor=bar_color,
                        border_radius=4,
                        tooltip=f"{label}: {val:.2f}",
                    ),
                    ft.Text(label, size=9, color=MUTED, text_align=ft.TextAlign.CENTER),
                ],
                expand=True,
                spacing=3,
                alignment=ft.MainAxisAlignment.END,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )

    return card(
        ft.Column(
            [
                ft.Text(title, size=15, weight=ft.FontWeight.W_600, color=INK),
                ft.Text(subtitle, size=12, color=MUTED),
                ft.Row(bars, height=112, spacing=4, vertical_alignment=ft.CrossAxisAlignment.END),
                ft.Row(
                    [
                        ft.Text(f"Min {min(values):.2f}", size=12, color=INK),
                        ft.Text(f"Avg {sum(values) / len(values):.2f}", size=12, color=INK),
                        ft.Text(f"Max {max(values):.2f}", size=12, color=INK),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
            ],
            spacing=8,
        )
    )


def pipeline_topology_card(
    nodes: List[MonitoringNode],
    connections: List[PipelineConnection],
    suspected: List[SuspectedSegment],
    cfg: ThresholdConfig,
    selected_node_id: Optional[str],
    on_select_node: Callable[[str], None],
) -> ft.Container:
    """Interactive pipeline network map showing nodes, direction, and suspected segments."""
    suspected_pairs = {(s.upstream_node_id, s.downstream_node_id): s for s in suspected}
    node_map = {n.node_id: n for n in nodes}

    node_buttons: List[ft.Control] = []
    for node in nodes:
        status = evaluate_node_status(node, cfg)
        bg, fg = STATUS_COLORS.get(status, ("#64748B", "#FFFFFF"))
        is_selected = node.node_id == selected_node_id
        r = node.reading_or_zero()
        node_buttons.append(
            ft.Container(
                padding=10,
                bgcolor=CYAN_TINT if is_selected else BG,
                border_radius=12,
                border=ft.Border.all(2 if is_selected else 1, WATER_BLUE if is_selected else LINE),
                on_click=lambda e, nid=node.node_id: on_select_node(nid),
                content=ft.Row(
                    [
                        ft.Container(width=12, height=12, border_radius=6, bgcolor=bg),
                        ft.Column(
                            [
                                ft.Text(f"{node.node_id} · {node.name}", size=13, weight=ft.FontWeight.W_600, color=INK),
                                ft.Text(
                                    f"{node.zone_id} ({node.latitude:.4f}, {node.longitude:.4f}) · "
                                    f"pH {r.ph:.1f} | {r.turbidity:.1f} NTU | {r.flow_rate:.1f} L/m",
                                    size=11,
                                    color=MUTED,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                        status_pill(status),
                    ],
                    spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )
        )

    pipe_rows: List[ft.Control] = []
    for conn in connections:
        up = node_map.get(conn.from_node_id)
        down = node_map.get(conn.to_node_id)
        if not up or not down:
            continue
        seg = suspected_pairs.get((conn.from_node_id, conn.to_node_id))
        if seg:
            pipe_bg, pipe_border = "#FEF2F2", "#DC2626"
            badge = f"SUSPECTED ({seg.confidence} conf.)"
            badge_color = "#DC2626"
        else:
            pipe_bg, pipe_border = BG, LINE
            badge = f"{conn.length_m:.0f}m · Ø{conn.diameter_mm}mm"
            badge_color = MUTED

        pipe_rows.append(
            ft.Container(
                padding=8,
                bgcolor=pipe_bg,
                border_radius=10,
                border=ft.Border.all(1, pipe_border),
                content=ft.Row(
                    [
                        ft.Icon(
                            ft.Icons.WARNING_AMBER if seg else ft.Icons.ALT_ROUTE,
                            size=16,
                            color="#DC2626" if seg else WATER_BLUE,
                        ),
                        ft.Text(
                            f"{conn.pipeline_name}: {conn.from_node_id} → {conn.to_node_id}",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=INK,
                            expand=True,
                        ),
                        ft.Text(badge, size=11, weight=ft.FontWeight.W_600, color=badge_color),
                    ],
                    spacing=8,
                ),
            )
        )

    return card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Row([ft.Icon(ft.Icons.MAP, color=NAVY, size=20), ft.Text("Pipeline Topology & GIS Map", size=16, weight=ft.FontWeight.W_700, color=INK)], spacing=8),
                        ft.Text("Tap any node to inspect", size=11, color=MUTED),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Text("Upstream → Downstream Pipeline Segments", size=12, weight=ft.FontWeight.W_600, color=MUTED),
                ft.Column(pipe_rows or [ft.Text("No pipelines configured in assigned zone.", size=12, color=MUTED)], spacing=6),
                ft.Text("Monitoring Nodes (Configured Coordinates)", size=12, weight=ft.FontWeight.W_600, color=MUTED),
                ft.Column(node_buttons, spacing=6),
            ],
            spacing=10,
        )
    )
