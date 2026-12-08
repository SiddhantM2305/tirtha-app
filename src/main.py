"""TIRTHA – Intelligent Water Monitoring System (Flet Frontend App).

Supports Household User, Water Department Engineer, and Administrator roles.
When ESP32 nodes are not connected, all live readings cleanly display 0
("Data Unavailable / Offline"). A clearly labeled Demonstration Mode can be
toggled for testing and project presentations.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Optional

import flet as ft

from tirtha_core import (
    INCIDENT_STATUSES,
    SAFETY_DISCLAIMER,
    TirthaStore,
    UserAccount,
    evaluate_node_status,
    evaluate_parameter_status,
)
from ui_components import (
    BG,
    CYAN,
    CYAN_TINT,
    INK,
    LINE,
    MUTED,
    NAVY,
    SURFACE,
    WATER_BLUE,
    bar_chart_card,
    card,
    kpi_chip,
    pipeline_topology_card,
    sensor_card,
    status_pill,
)


async def main(page: ft.Page):
    page.title = "TIRTHA – Water Monitoring"
    page.bgcolor = BG
    page.padding = 0
    page.theme_mode = ft.ThemeMode.LIGHT
    page.theme = ft.Theme(color_scheme_seed=WATER_BLUE)

    store = TirthaStore()
    state = {
        "user": None,          # type: Optional[UserAccount]
        "tab": "overview",     # active tab per role
        "window": "Hourly",    # household chart window
        "selected_node": None, # engineer map selected node_id
        "banner": "",          # transient feedback message
    }

    root_col = ft.Column(spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

    def show_banner(msg: str) -> None:
        state["banner"] = msg
        render_app()

    # ------------------------------------------------------------------------
    # Login View
    # ------------------------------------------------------------------------
    user_field = ft.TextField(
        label="Username",
        hint_text="household1 / engineer1 / admin",
        prefix_icon=ft.Icons.PERSON,
        dense=True,
        border_radius=12,
        border_color=LINE,
        focused_border_color=WATER_BLUE,
    )
    pass_field = ft.TextField(
        label="Password",
        hint_text="Enter password",
        prefix_icon=ft.Icons.LOCK_OUTLINE,
        password=True,
        can_reveal_password=True,
        dense=True,
        border_radius=12,
        border_color=LINE,
        focused_border_color=WATER_BLUE,
    )
    login_error = ft.Text("", size=12, color="#DC2626")

    def attempt_login(e=None) -> None:
        account = store.authenticate(user_field.value or "", pass_field.value or "")
        if account is None:
            login_error.value = "Invalid or disabled credentials."
            page.update()
            return
        login_error.value = ""
        state["user"] = account
        state["banner"] = ""
        if account.role == "household":
            state["tab"] = "overview"
        elif account.role == "engineer":
            state["tab"] = "network"
            vis = store.get_visible_nodes(account)
            state["selected_node"] = vis[0].node_id if vis else None
        else:
            state["tab"] = "nodes"
        render_app()

    def quick_fill(username: str, password: str) -> None:
        user_field.value = username
        pass_field.value = password
        attempt_login()

    pass_field.on_submit = attempt_login

    def build_login_view() -> ft.Control:
        mode_label = (
            "DEMO MODE (Sample Network Data)"
            if store.demo_mode
            else "DISCONNECTED MODE (Nodes Offline -> Readings = 0)"
        )
        return ft.Column(
            [
                ft.Container(
                    padding=20,
                    bgcolor=NAVY,
                    border_radius=18,
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.WATER_DROP, color=CYAN, size=32),
                                    ft.Column(
                                        [
                                            ft.Text("TIRTHA", size=24, weight=ft.FontWeight.W_700, color="#FFFFFF"),
                                            ft.Text(
                                                "Intelligent Water Monitoring & Pipeline Localization",
                                                size=12,
                                                color="#CBD5E1",
                                            ),
                                        ],
                                        spacing=2,
                                        expand=True,
                                    ),
                                ],
                                spacing=12,
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                border_radius=10,
                                bgcolor="#163A66",
                                content=ft.Text(mode_label, size=11, color="#E0F4FC"),
                            ),
                        ],
                        spacing=10,
                    ),
                ),
                card(
                    ft.Column(
                        [
                            ft.Text("Sign in", size=18, weight=ft.FontWeight.W_700, color=INK),
                            ft.Text("Role-based access for Households, Engineers, and Administrators.", size=12, color=MUTED),
                            user_field,
                            pass_field,
                            login_error,
                            ft.Button(
                                "Login to TIRTHA",
                                bgcolor=WATER_BLUE,
                                color="#FFFFFF",
                                on_click=attempt_login,
                            ),
                        ],
                        spacing=10,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    )
                ),
                card(
                    ft.Column(
                        [
                            ft.Text("Quick Role Access (Project Presentation)", size=14, weight=ft.FontWeight.W_600, color=INK),
                            ft.Text(
                                "Default state keeps all ESP32 nodes disconnected (0 readings). "
                                "You can enable Demo Mode inside any dashboard.",
                                size=12,
                                color=MUTED,
                            ),
                            ft.Row(
                                [
                                    ft.Button(
                                        "Household",
                                        bgcolor=CYAN_TINT,
                                        color=NAVY,
                                        on_click=lambda e: quick_fill("household1", "tirtha123"),
                                    ),
                                    ft.Button(
                                        "Engineer",
                                        bgcolor=CYAN_TINT,
                                        color=NAVY,
                                        on_click=lambda e: quick_fill("engineer1", "eng123"),
                                    ),
                                    ft.Button(
                                        "Admin",
                                        bgcolor=CYAN_TINT,
                                        color=NAVY,
                                        on_click=lambda e: quick_fill("admin", "admin123"),
                                    ),
                                ],
                                spacing=8,
                            ),
                        ],
                        spacing=8,
                    )
                ),
            ],
            spacing=12,
        )

    # ------------------------------------------------------------------------
    # Shared Header & Mode Switcher
    # ------------------------------------------------------------------------
    def on_demo_toggle(e) -> None:
        if bool(e.control.value):
            store.enable_demo_mode()
            state["banner"] = "Demo Mode enabled: showing clearly labeled sample multi-node readings."
        else:
            store.apply_disconnected_state()
            state["banner"] = "Nodes disconnected: all ESP32 sensor readings reset to 0."
        render_app()

    def on_logout(e=None) -> None:
        state["user"] = None
        state["banner"] = ""
        render_app()

    def build_topbar(user: UserAccount) -> ft.Control:
        role_labels = {
            "household": "Household Portal",
            "engineer": "Engineer Portal",
            "admin": "Admin Console",
        }
        return ft.Container(
            padding=14,
            bgcolor=NAVY,
            border_radius=16,
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.WATER_DROP, color=CYAN, size=24),
                                    ft.Column(
                                        [
                                            ft.Text("TIRTHA", size=18, weight=ft.FontWeight.W_700, color="#FFFFFF"),
                                            ft.Text(
                                                f"{user.display_name} · {role_labels.get(user.role, user.role)}",
                                                size=11,
                                                color="#CBD5E1",
                                            ),
                                        ],
                                        spacing=1,
                                    ),
                                ],
                                spacing=8,
                                expand=True,
                            ),
                            ft.Container(
                                padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                                border_radius=10,
                                bgcolor="#163A66",
                                on_click=on_logout,
                                content=ft.Row(
                                    [
                                        ft.Icon(ft.Icons.LOGOUT, color="#FFFFFF", size=14),
                                        ft.Text("Logout", size=11, color="#FFFFFF"),
                                    ],
                                    spacing=4,
                                ),
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Container(
                        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
                        border_radius=10,
                        bgcolor="#163A66",
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(
                                            "DEMO MODE ACTIVE (Sample Data)"
                                            if store.demo_mode
                                            else "ESP32 DISCONNECTED (Readings = 0)",
                                            size=11,
                                            weight=ft.FontWeight.W_600,
                                            color="#38BDF8" if store.demo_mode else "#FDE047",
                                        ),
                                        ft.Text(
                                            "Toggle on to preview live multi-node analytics; off keeps nodes at 0.",
                                            size=10,
                                            color="#CBD5E1",
                                        ),
                                    ],
                                    spacing=1,
                                    expand=True,
                                ),
                                ft.Switch(
                                    value=store.demo_mode,
                                    active_color=CYAN,
                                    on_change=on_demo_toggle,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                    ),
                ],
                spacing=8,
            ),
        )

    def build_tabs(items: list[tuple[str, str]]) -> ft.Control:
        buttons = []
        for key, label in items:
            active = state["tab"] == key
            buttons.append(
                ft.Container(
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=8, vertical=9),
                    border_radius=12,
                    bgcolor=WATER_BLUE if active else SURFACE,
                    border=ft.Border.all(1, WATER_BLUE if active else LINE),
                    alignment=ft.Alignment(0, 0),
                    on_click=lambda e, k=key: _switch_tab(k),
                    content=ft.Text(
                        label,
                        size=12,
                        weight=ft.FontWeight.W_600,
                        color="#FFFFFF" if active else INK,
                        text_align=ft.TextAlign.CENTER,
                    ),
                )
            )
        return ft.Row(buttons, spacing=8)

    def _switch_tab(tab_key: str) -> None:
        state["tab"] = tab_key
        render_app()

    # ------------------------------------------------------------------------
    # 1. Household User Dashboard
    # ------------------------------------------------------------------------
    comp_cat = ft.TextField(
        label="Issue type",
        value="Cloudy / Turbid Water",
        dense=True,
        border_radius=10,
        border_color=LINE,
    )
    comp_desc = ft.TextField(
        label="Describe the issue",
        hint_text="e.g. Unusual odor or turbidity observed at kitchen tap",
        multiline=True,
        dense=True,
        border_radius=10,
        border_color=LINE,
    )
    comp_photo = ft.TextField(
        label="Optional photo filename",
        hint_text="e.g. tap_water_photo.jpg",
        dense=True,
        border_radius=10,
        border_color=LINE,
    )

    def build_household_dashboard(user: UserAccount) -> list[ft.Control]:
        hh = store.get_household_for_user(user)
        nodes = store.get_visible_nodes(user)
        node = nodes[0] if nodes else None
        tabs = build_tabs([
            ("overview", "Overview & Sensors"),
            ("supply", "Supply & Graphs"),
            ("complaints", "Reports & Complaints"),
        ])

        if hh is None or node is None:
            return [tabs, card(ft.Text("No household node assigned.", color=MUTED))]

        r = node.reading_or_zero()
        connected = node.connected
        node_status = evaluate_node_status(node, store.thresholds)
        ph_st = evaluate_parameter_status("ph", r.ph, connected, store.thresholds)
        turb_st = evaluate_parameter_status("turbidity", r.turbidity, connected, store.thresholds)
        temp_st = evaluate_parameter_status("temperature", r.temperature, connected, store.thresholds)
        flow_st = evaluate_parameter_status("flow_rate", r.flow_rate, connected, store.thresholds)

        controls: list[ft.Control] = [tabs]

        if state["tab"] == "overview":
            supply_status = "Active Supply" if (connected and r.flow_rate > 0.5) else "No Supply / Disconnected"
            last_upd = node.last_seen.strftime("%Y-%m-%d %H:%M:%S") if node.last_seen else "Not connected (0)"
            controls.extend([
                card(
                    ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Column(
                                        [
                                            ft.Text(hh.name, size=17, weight=ft.FontWeight.W_700, color=INK),
                                            ft.Text(f"ID: {hh.household_id} · Node: {node.node_id}", size=12, color=MUTED),
                                            ft.Text(hh.address, size=11, color=MUTED),
                                        ],
                                        spacing=2,
                                        expand=True,
                                    ),
                                    status_pill(node_status),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                            ft.Row(
                                [
                                    ft.Text(f"Supply: {supply_status}", size=12, weight=ft.FontWeight.W_600, color=WATER_BLUE),
                                    ft.Text(f"Updated: {last_upd}", size=11, color=MUTED),
                                ],
                                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            ),
                        ],
                        spacing=8,
                    )
                ),
                ft.Row(
                    [
                        sensor_card(
                            ft.Icons.SCIENCE, "pH", f"{r.ph:.2f}" if connected else "0",
                            store.units["ph"], ph_st, (r.ph / 14.0) if connected else 0.0,
                        ),
                        sensor_card(
                            ft.Icons.WATER_DROP, "Turbidity", f"{r.turbidity:.2f}" if connected else "0",
                            store.units["turbidity"], turb_st, (r.turbidity / 10.0) if connected else 0.0,
                        ),
                    ],
                    spacing=10,
                ),
                ft.Row(
                    [
                        sensor_card(
                            ft.Icons.THERMOSTAT, "Temperature", f"{r.temperature:.1f}" if connected else "0",
                            store.units["temperature"], temp_st, (r.temperature / 50.0) if connected else 0.0,
                        ),
                        sensor_card(
                            ft.Icons.SPEED, "Flow Rate", f"{r.flow_rate:.1f}" if connected else "0",
                            store.units["flow_rate"], flow_st, (r.flow_rate / 25.0) if connected else 0.0,
                        ),
                    ],
                    spacing=10,
                ),
                card(
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.INFO_OUTLINE, color=WATER_BLUE, size=20),
                            ft.Text(SAFETY_DISCLAIMER, size=11, color=INK, expand=True),
                        ],
                        spacing=10,
                    ),
                    border_color=CYAN,
                ),
            ])

        elif state["tab"] == "supply":
            win_btns = []
            for w in ("Hourly", "Daily", "Weekly", "Monthly"):
                active = state["window"] == w
                win_btns.append(
                    ft.Container(
                        expand=True,
                        padding=ft.Padding.symmetric(vertical=7),
                        border_radius=10,
                        bgcolor=WATER_BLUE if active else SURFACE,
                        border=ft.Border.all(1, WATER_BLUE if active else LINE),
                        alignment=ft.Alignment(0, 0),
                        on_click=lambda e, win=w: _set_window(win),
                        content=ft.Text(w, size=11, color="#FFFFFF" if active else INK, weight=ft.FontWeight.W_600),
                    )
                )
            series = store.get_history_series(node.node_id, state["window"])
            est_liters = round(r.flow_rate * 45.0, 1) if connected else 0.0
            notifs = [
                n for n in store.notifications
                if n.target_role in ("all", "household") and (n.household_id in (None, hh.household_id))
            ]
            controls.extend([
                ft.Row(win_btns, spacing=6),
                bar_chart_card(
                    f"{state['window']} Turbidity Trend ({store.units['turbidity']})",
                    f"Assigned node {node.node_id}",
                    series,
                ),
                card(
                    ft.Column(
                        [
                            ft.Text("Water Supply & Consumption", size=15, weight=ft.FontWeight.W_600, color=INK),
                            ft.Row(
                                [
                                    kpi_chip("Availability", "Online" if connected else "0 (Offline)"),
                                    kpi_chip("Supply Duration", "4h 15m" if connected else "0 min"),
                                    kpi_chip("Est. Usage", f"{est_liters:.0f} L"),
                                ],
                                spacing=8,
                            ),
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [ft.Text("Notifications & Advisories", size=15, weight=ft.FontWeight.W_600, color=INK)]
                        + [
                            ft.Container(
                                padding=10,
                                bgcolor=BG,
                                border_radius=10,
                                content=ft.Column(
                                    [
                                        ft.Text(n.title, size=12, weight=ft.FontWeight.W_600, color=INK),
                                        ft.Text(n.message, size=11, color=MUTED),
                                    ],
                                    spacing=2,
                                ),
                            )
                            for n in notifs[:5]
                        ],
                        spacing=8,
                    )
                ),
            ])

        else:  # complaints & reports
            def export_hh(e) -> None:
                path = store.export_report_csv(user)
                show_banner(f"Exported household report: {path}")

            def send_complaint(e) -> None:
                comp = store.submit_complaint(
                    user, comp_cat.value or "", comp_desc.value or "", comp_photo.value or ""
                )
                if comp is None:
                    show_banner("Please enter a complaint description before submitting.")
                    return
                comp_desc.value = ""
                comp_photo.value = ""
                show_banner(f"Complaint {comp.complaint_id} submitted to Zone Engineer.")

            my_complaints = [c for c in store.complaints if c.household_id == hh.household_id]
            controls.extend([
                card(
                    ft.Column(
                        [
                            ft.Text("Household Water Quality Report", size=15, weight=ft.FontWeight.W_600, color=INK),
                            ft.Text(
                                "Download a timestamped CSV report of your node readings and potability disclaimer.",
                                size=12,
                                color=MUTED,
                            ),
                            ft.Button(
                                "Export CSV Report",
                                bgcolor=NAVY,
                                color="#FFFFFF",
                                on_click=export_hh,
                            ),
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [
                            ft.Text("Submit a Water-Quality Complaint", size=15, weight=ft.FontWeight.W_600, color=INK),
                            comp_cat,
                            comp_desc,
                            comp_photo,
                            ft.Button("Submit Complaint", bgcolor=WATER_BLUE, color="#FFFFFF", on_click=send_complaint),
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [ft.Text("Submitted Complaints", size=15, weight=ft.FontWeight.W_600, color=INK)]
                        + [
                            ft.Container(
                                padding=10,
                                bgcolor=BG,
                                border_radius=10,
                                content=ft.Column(
                                    [
                                        ft.Row(
                                            [
                                                ft.Text(f"{c.complaint_id} · {c.category}", size=12, weight=ft.FontWeight.W_600, color=INK),
                                                status_pill(c.status if c.status in ("Normal", "Warning") else "Attention Required"),
                                            ],
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        ),
                                        ft.Text(c.description, size=11, color=MUTED),
                                        ft.Text(f"Status: {c.status}", size=11, color=WATER_BLUE),
                                    ],
                                    spacing=3,
                                ),
                            )
                            for c in my_complaints
                        ],
                        spacing=8,
                    )
                ),
            ])

        return controls

    def _set_window(win: str) -> None:
        state["window"] = win
        render_app()

    # ------------------------------------------------------------------------
    # 2. Water Department Engineer Dashboard
    # ------------------------------------------------------------------------
    eng_cause = ft.TextField(label="Suspected cause", dense=True, border_radius=10, border_color=LINE)
    eng_notes = ft.TextField(label="Inspection notes", dense=True, border_radius=10, border_color=LINE)
    eng_repair = ft.TextField(label="Repair details", dense=True, border_radius=10, border_color=LINE)

    def build_engineer_dashboard(user: UserAccount) -> list[ft.Control]:
        nodes = store.get_visible_nodes(user)
        conns = store.get_visible_connections(user)
        findings = store.get_differential_findings(user)
        alerts = store.get_visible_alerts(user)
        incidents = store.get_visible_incidents(user)

        statuses = [evaluate_node_status(n, store.thresholds) for n in nodes]
        online_cnt = sum(1 for n in nodes if n.connected)
        offline_cnt = len(nodes) - online_cnt
        normal_cnt = sum(1 for s in statuses if s == "Normal")
        warn_cnt = sum(1 for s in statuses if s == "Warning")
        crit_cnt = sum(1 for s in statuses if s == "Critical")
        active_inc = sum(1 for i in incidents if i.status not in ("Resolved", "Verified"))
        resolved_inc = len(incidents) - active_inc

        tabs = build_tabs([
            ("network", "Map & Nodes"),
            ("analysis", "Differential Engine"),
            ("incidents", "Alerts & Incidents"),
        ])

        controls: list[ft.Control] = [
            tabs,
            ft.Row(
                [
                    kpi_chip("Total Nodes", str(len(nodes)), NAVY),
                    kpi_chip("Online", str(online_cnt), "#16A34A"),
                    kpi_chip("Offline", str(offline_cnt), "#64748B"),
                    kpi_chip("Critical", str(crit_cnt), "#DC2626"),
                ],
                spacing=8,
            ),
            ft.Row(
                [
                    kpi_chip("Normal", str(normal_cnt), "#16A34A"),
                    kpi_chip("Warning", str(warn_cnt), "#CA8A04"),
                    kpi_chip("Active Inc.", str(active_inc), WATER_BLUE),
                    kpi_chip("Resolved", str(resolved_inc), "#16A34A"),
                ],
                spacing=8,
            ),
        ]

        if state["tab"] == "network":
            def select_node(nid: str) -> None:
                state["selected_node"] = nid
                render_app()

            controls.append(
                pipeline_topology_card(
                    nodes, conns, findings, store.thresholds, state["selected_node"], select_node
                )
            )
            sel = store.nodes.get(state["selected_node"] or "")
            if sel:
                sr = sel.reading_or_zero()
                neighbors = [
                    f"{c.from_node_id} → {c.to_node_id} ({c.pipeline_name})"
                    for c in conns if sel.node_id in (c.from_node_id, c.to_node_id)
                ]
                controls.append(
                    card(
                        ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(f"Node Inspector: {sel.node_id}", size=16, weight=ft.FontWeight.W_700, color=INK),
                                        status_pill(evaluate_node_status(sel, store.thresholds)),
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                                ft.Text(f"{sel.name} · Zone {sel.zone_id} · ({sel.latitude:.4f}, {sel.longitude:.4f})", size=12, color=MUTED),
                                ft.Text(
                                    f"pH: {sr.ph:.2f} | Turbidity: {sr.turbidity:.2f} NTU | Temp: {sr.temperature:.1f} °C | Flow: {sr.flow_rate:.1f} L/min",
                                    size=13,
                                    weight=ft.FontWeight.W_600,
                                    color=INK,
                                ),
                                ft.Text(f"Sensor health: {sel.sensor_health} · Cal due: {sel.calibration_due}", size=11, color=MUTED),
                                ft.Text("Connected links: " + (", ".join(neighbors) or "None"), size=11, color=MUTED),
                                ft.Button(
                                    "Disconnect Node (Reset to 0)" if sel.connected else "Simulate Node Online",
                                    bgcolor="#DC2626" if sel.connected else WATER_BLUE,
                                    color="#FFFFFF",
                                    on_click=lambda e, nid=sel.node_id, nxt=not sel.connected: _toggle_node(nid, nxt, user.username),
                                ),
                            ],
                            spacing=6,
                        )
                    )
                )

        elif state["tab"] == "analysis":
            if not findings:
                msg = (
                    "All nodes are currently offline (readings = 0). Enable Demo Mode or connect ESP32 nodes to run multi-node differential analysis."
                    if online_cnt == 0
                    else "No abnormal upstream-to-downstream differential shifts detected across active segments."
                )
                controls.append(card(ft.Text(msg, size=13, color=MUTED)))
            else:
                for seg in findings:
                    controls.append(
                        card(
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            ft.Text(
                                                f"Suspected Segment: {seg.upstream_node_id} → {seg.downstream_node_id}",
                                                size=15,
                                                weight=ft.FontWeight.W_700,
                                                color="#DC2626",
                                                expand=True,
                                            ),
                                            status_pill(seg.severity),
                                        ],
                                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                    ),
                                    ft.Text(
                                        f"Pipeline: {seg.pipeline_name} · Confidence: {seg.confidence} · Parameters: {', '.join(seg.affected_parameters)}",
                                        size=12,
                                        weight=ft.FontWeight.W_600,
                                        color=NAVY,
                                    ),
                                    ft.Text(seg.reasoning, size=12, color=INK),
                                    ft.Text(f"Recommended action: {seg.recommended_action}", size=12, color=WATER_BLUE),
                                ],
                                spacing=6,
                            ),
                            border_color="#DC2626",
                        )
                    )

        else:  # alerts & incidents
            controls.append(
                card(
                    ft.Column(
                        [ft.Text("Classified Alerts", size=15, weight=ft.FontWeight.W_700, color=INK)]
                        + [
                            ft.Container(
                                padding=10,
                                bgcolor=BG,
                                border_radius=12,
                                content=ft.Column(
                                    [
                                        ft.Row(
                                            [
                                                ft.Text(f"{a.alert_id} · {a.target_label}", size=12, weight=ft.FontWeight.W_600, color=INK, expand=True),
                                                status_pill(a.severity),
                                            ],
                                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                        ),
                                        ft.Text(f"{a.parameter}: {a.observed_value} (Expected: {a.baseline_or_threshold})", size=11, color=MUTED),
                                        ft.Text(f"Confidence: {a.confidence} · Action: {a.recommended_action}", size=11, color=MUTED),
                                        ft.Button(
                                            "Acknowledged" if a.acknowledged else "Acknowledge Alert",
                                            bgcolor="#16A34A" if a.acknowledged else WATER_BLUE,
                                            color="#FFFFFF",
                                            on_click=lambda e, aid=a.alert_id: _ack_alert(user, aid),
                                        ),
                                    ],
                                    spacing=4,
                                ),
                            )
                            for a in alerts[:6]
                        ],
                        spacing=8,
                    )
                )
            )
            controls.append(
                card(
                    ft.Column(
                        [
                            ft.Text("Incident & Maintenance Workflow", size=15, weight=ft.FontWeight.W_700, color=INK),
                            eng_cause,
                            eng_notes,
                            eng_repair,
                        ]
                        + (
                            [
                                ft.Container(
                                    padding=10,
                                    bgcolor=BG,
                                    border_radius=12,
                                    content=ft.Column(
                                        [
                                            ft.Text(f"{inc.incident_id}: {inc.title} [{inc.status}]", size=13, weight=ft.FontWeight.W_600, color=INK),
                                            ft.Text(f"Target: {inc.node_or_segment} · Severity: {inc.severity}", size=11, color=MUTED),
                                            ft.Text(f"Before: {inc.before_summary or 'N/A'}", size=11, color=MUTED),
                                            ft.Text(f"After: {inc.after_summary or 'Pending repair verification'}", size=11, color=WATER_BLUE),
                                            ft.Row(
                                                [
                                                    ft.Button(
                                                        st,
                                                        bgcolor=NAVY if inc.status == st else CYAN_TINT,
                                                        color="#FFFFFF" if inc.status == st else NAVY,
                                                        on_click=lambda e, iid=inc.incident_id, s=st: _advance_incident(user, iid, s),
                                                    )
                                                    for st in ("Under Inspection", "Repair in Progress", "Verified")
                                                ],
                                                spacing=6,
                                            ),
                                        ],
                                        spacing=5,
                                    ),
                                )
                                for inc in incidents[:4]
                            ]
                            or [ft.Text("No active incidents in your assigned zone.", size=12, color=MUTED)]
                        ),
                        spacing=8,
                    )
                )
            )

        return controls

    def _toggle_node(node_id: str, connected: bool, actor: str) -> None:
        store.set_node_connected(node_id, connected, actor)
        show_banner(f"Node {node_id} set to {'online' if connected else 'offline (readings = 0)'}.")

    def _ack_alert(user: UserAccount, alert_id: str) -> None:
        store.acknowledge_alert(user, alert_id)
        show_banner(f"Alert {alert_id} acknowledged.")

    def _advance_incident(user: UserAccount, incident_id: str, status: str) -> None:
        store.update_incident(
            user, incident_id, status,
            eng_cause.value or "", eng_notes.value or "", eng_repair.value or "",
        )
        show_banner(f"Incident {incident_id} updated to {status}.")

    # ------------------------------------------------------------------------
    # 3. Administrator Dashboard
    # ------------------------------------------------------------------------
    new_node_id = ft.TextField(label="New Node ID", hint_text="TIRTHA_N007", dense=True, border_radius=10, border_color=LINE)
    new_node_name = ft.TextField(label="Location Name", hint_text="South Booster Valve", dense=True, border_radius=10, border_color=LINE)
    new_node_zone = ft.TextField(label="Zone ID", value="ZONE_A", dense=True, border_radius=10, border_color=LINE)

    ph_min_f = ft.TextField(label="pH Min", value=str(store.thresholds.ph_min), dense=True, border_radius=10, border_color=LINE, expand=True)
    ph_max_f = ft.TextField(label="pH Max", value=str(store.thresholds.ph_max), dense=True, border_radius=10, border_color=LINE, expand=True)
    turb_max_f = ft.TextField(label="Turbidity Warn Max (NTU)", value=str(store.thresholds.turbidity_warn_max), dense=True, border_radius=10, border_color=LINE, expand=True)

    def build_admin_dashboard(user: UserAccount) -> list[ft.Control]:
        tabs = build_tabs([
            ("nodes", "Nodes & MQTT"),
            ("users", "Users & Zones"),
            ("config", "Thresholds & Audit"),
        ])
        controls: list[ft.Control] = [tabs]

        if state["tab"] == "nodes":
            def register_node(e) -> None:
                ok, msg = store.admin_register_node(
                    user, new_node_id.value or "", new_node_name.value or "",
                    new_node_zone.value or "ZONE_A", "junction",
                )
                if ok:
                    new_node_id.value = ""
                    new_node_name.value = ""
                show_banner(msg)

            controls.extend([
                card(
                    ft.Column(
                        [
                            ft.Text("Register ESP32 Monitoring Node", size=15, weight=ft.FontWeight.W_700, color=INK),
                            ft.Text(f"MQTT Topic Contract: {store.mqtt_topic_prefix} (Broker: {store.mqtt_broker})", size=11, color=MUTED),
                            new_node_id,
                            new_node_name,
                            new_node_zone,
                            ft.Button("Register Node", bgcolor=WATER_BLUE, color="#FFFFFF", on_click=register_node),
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [ft.Text("Device Connectivity & Readings", size=15, weight=ft.FontWeight.W_700, color=INK)]
                        + [
                            ft.Container(
                                padding=10,
                                bgcolor=BG,
                                border_radius=10,
                                content=ft.Row(
                                    [
                                        ft.Column(
                                            [
                                                ft.Text(f"{n.node_id} · {n.name}", size=12, weight=ft.FontWeight.W_600, color=INK),
                                                ft.Text(
                                                    f"Zone {n.zone_id} · pH {n.reading_or_zero().ph:.1f} | "
                                                    f"Turb {n.reading_or_zero().turbidity:.1f} | Flow {n.reading_or_zero().flow_rate:.1f}",
                                                    size=11,
                                                    color=MUTED,
                                                ),
                                            ],
                                            spacing=2,
                                            expand=True,
                                        ),
                                        ft.Switch(
                                            value=n.connected,
                                            active_color=WATER_BLUE,
                                            on_change=lambda e, nid=n.node_id: _toggle_node(nid, bool(e.control.value), user.username),
                                        ),
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                            )
                            for n in store.nodes.values()
                        ],
                        spacing=8,
                    )
                ),
            ])

        elif state["tab"] == "users":
            controls.extend([
                card(
                    ft.Column(
                        [ft.Text("User Accounts & Role Assignments", size=15, weight=ft.FontWeight.W_700, color=INK)]
                        + [
                            ft.Container(
                                padding=10,
                                bgcolor=BG,
                                border_radius=10,
                                content=ft.Row(
                                    [
                                        ft.Column(
                                            [
                                                ft.Text(f"{u.display_name} ({u.username})", size=12, weight=ft.FontWeight.W_600, color=INK),
                                                ft.Text(f"Role: {u.role} · Zones: {', '.join(u.assigned_zone_ids) or u.household_id or 'All'}", size=11, color=MUTED),
                                            ],
                                            spacing=2,
                                            expand=True,
                                        ),
                                        ft.Button(
                                            "Active" if u.active else "Disabled",
                                            bgcolor="#16A34A" if u.active else "#64748B",
                                            color="#FFFFFF",
                                            on_click=lambda e, uname=u.username: _toggle_user(user, uname),
                                        ),
                                    ],
                                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                ),
                            )
                            for u in store.users.values()
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [ft.Text("Zones & Pipeline Topology", size=15, weight=ft.FontWeight.W_700, color=INK)]
                        + [
                            ft.Text(f"• {z.zone_id}: {z.name} — {z.description}", size=12, color=INK)
                            for z in store.zones.values()
                        ]
                        + [
                            ft.Text(f"• {c.pipeline_name}: {c.from_node_id} → {c.to_node_id} ({c.length_m:.0f}m)", size=11, color=MUTED)
                            for c in store.connections
                        ],
                        spacing=6,
                    )
                ),
            ])

        else:  # thresholds & audit
            def save_thresh(e) -> None:
                try:
                    ok = store.admin_update_thresholds(
                        user, float(ph_min_f.value or 6.5), float(ph_max_f.value or 8.5), float(turb_max_f.value or 5.0)
                    )
                    show_banner("Thresholds updated." if ok else "Failed to update thresholds.")
                except ValueError:
                    show_banner("Enter valid numeric threshold values.")

            def export_all(e) -> None:
                path = store.export_report_csv(user)
                show_banner(f"System CSV exported: {path}")

            controls.extend([
                card(
                    ft.Column(
                        [
                            ft.Text("Alert Threshold Configuration", size=15, weight=ft.FontWeight.W_700, color=INK),
                            ft.Row([ph_min_f, ph_max_f, turb_max_f], spacing=8),
                            ft.Row(
                                [
                                    ft.Button("Save Thresholds", bgcolor=WATER_BLUE, color="#FFFFFF", on_click=save_thresh),
                                    ft.Button("Export System CSV", bgcolor=NAVY, color="#FFFFFF", on_click=export_all),
                                ],
                                spacing=8,
                            ),
                        ],
                        spacing=8,
                    )
                ),
                card(
                    ft.Column(
                        [ft.Text("Audit Logs", size=15, weight=ft.FontWeight.W_700, color=INK)]
                        + [
                            ft.Text(
                                f"[{a.timestamp:%H:%M:%S}] {a.actor} ({a.role}) · {a.action}: {a.details}",
                                size=11,
                                color=MUTED,
                            )
                            for a in store.audit_logs[:12]
                        ],
                        spacing=5,
                    )
                ),
            ])

        return controls

    def _toggle_user(admin_user: UserAccount, target_username: str) -> None:
        if store.admin_toggle_user(admin_user, target_username):
            show_banner(f"Updated account status for {target_username}.")
        else:
            show_banner("Cannot disable your own active admin session.")

    # ------------------------------------------------------------------------
    # Root Render & Background Demo Refresh
    # ------------------------------------------------------------------------
    def render_app() -> None:
        controls: list[ft.Control] = []
        user = state["user"]
        if user is None:
            controls.append(build_login_view())
        else:
            controls.append(build_topbar(user))
            if state["banner"]:
                controls.append(
                    card(
                        ft.Text(state["banner"], size=12, weight=ft.FontWeight.W_600, color=NAVY),
                        padding=10,
                        border_color=CYAN,
                    )
                )
            if user.role == "household":
                controls.extend(build_household_dashboard(user))
            elif user.role == "engineer":
                controls.extend(build_engineer_dashboard(user))
            else:
                controls.extend(build_admin_dashboard(user))

        root_col.controls = controls
        page.update()

    async def demo_loop():
        while True:
            await asyncio.sleep(4)
            if store.demo_mode and state["user"] is not None:
                store.step_demo_tick()
                render_app()

    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Column(
                expand=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[ft.Container(padding=14, content=root_col)],
            ),
        )
    )
    render_app()
    page.run_task(demo_loop)


if __name__ == "__main__":
    ft.run(main)
