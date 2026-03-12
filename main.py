# main.py
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout,
    QListWidget, QListWidgetItem, QStackedWidget
)

# ----- Absolute imports from the app package -----
from app.model import load_all_state
from app.list_page import ListPage
from app.detail_page import DetailPage               # simplified “Add New Event” version (emits data_changed)
from app.reports_page import ReportsPage
from app.vor_pages import VorEntryPage, VorHistoryPage
from app.audit_pages import AuditPage, AuditHistoryPage
from app.planner_page import PlannerPage


APP_TITLE = "Fleet Manager (Native)"

NAV_LABELS = [
    "101 – LIST",
    "201 – DETAIL",
    "301 – VOR ENTRY",
    "302 – VOR HISTORY",
    "401 – AUDIT",
    "402 – AUDIT HISTORY",
    "501 – PLANNER",
    "601 – REPORTS",
]


# ---------- Resource resolution (works in dev and with PyInstaller one-file) ----------
def resource_path(*parts: str) -> Path:
    """
    Resolve resources whether running from source or a PyInstaller one-file bundle.
    """
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return base.joinpath(*parts)


# ---------- Theme loaders ----------
def apply_theme_from_file(qapp, qss_path: Path) -> bool:
    """
    Try to apply a QSS from file. Returns True if applied, False if file missing or unreadable.
    """
    try:
        if qss_path and qss_path.exists():
            qss = qss_path.read_text(encoding="utf-8")
            qapp.setStyleSheet(qss)
            return True
    except Exception:
        pass
    return False


def apply_theme_light(qapp):
    """
    Built-in fallback light theme (blue UI, yellow button text).
    """
    core = {
        "bg0": "#f6f9ff",   # app background (very light blue/grey)
        "bg1": "#eaf1ff",   # cards, group boxes, inputs (light)
        "bg2": "#dbe8ff",   # hover / raised
        "border": "#c5d5f2",
        "ink": "#1c2d44",   # primary text (dark blue-grey)
        "inkSoft": "#3d5270",
        "accent": "#ffd84d",    # YELLOW (brand) — used as button text
        "btnBlue": "#215ca8",   # BUTTON BLUE (normal)
        "btnBlueHi": "#2c6fca", # BUTTON BLUE (hover)
        "btnBlueLo": "#1a4b92", # BUTTON BLUE (pressed)
        "headerBlue": "#d4e3ff",
        "tableAlt": "#f0f6ff",
        "focus": "#ffcc33"
    }

    qss = f"""
    /* -------- Global -------- */
    QWidget {{
        background: {core['bg0']};
        color: {core['ink']};
        font: 11pt "Segoe UI";
    }}

    /* -------- Group boxes & titles -------- */
    QGroupBox {{
        font-weight: 700;
        border: 1px solid {core['border']};
        border-radius: 8px;
        margin-top: 10px;
        background: {core['bg1']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin; left: 12px; top: -3px;
        padding: 0 6px;
        color: {core['ink']};
        background: transparent;
    }}

    /* -------- Buttons (uniform) -------- */
    QPushButton {{
        background: {core['btnBlue']};
        color: {core['accent']};
        border: 1px solid {core['btnBlue']};
        border-radius: 6px;
        padding: 6px 12px;
        font-weight: 700;
    }}
    QPushButton:hover {{
        background: {core['btnBlueHi']};
        border-color: {core['btnBlueHi']};
    }}
    QPushButton:pressed {{
        background: {core['btnBlueLo']};
        border-color: {core['btnBlueLo']};
    }}
    QPushButton:disabled {{
        background: #a3b9dd;
        color: #f3f3f3;
        border-color: #a3b9dd;
    }}
    QPushButton:focus {{
        outline: none;
        border: 2px solid {core['focus']};
    }}

    /* -------- LineEdits / DateEdits / ComboBoxes -------- */
    QLineEdit, QDateEdit, QComboBox {{
        background: {core['bg1']};
        color: {core['ink']};
        border: 1px solid {core['border']};
        border-radius: 6px;
        padding: 5px 8px;
        selection-background-color: {core['btnBlueHi']};
        selection-color: white;
    }}
    QLineEdit[readOnly="true"] {{
        background: #f0f6ff;
        color: {core['inkSoft']};
    }}
    QDateEdit::drop-down, QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 22px;
        border-left: 1px solid {core['border']};
        background: {core['bg2']};
    }}
    QComboBox QAbstractItemView {{
        background: {core['bg1']};
        color: {core['ink']};
        selection-background-color: {core['btnBlueHi']};
        selection-color: white;
        border: 1px solid {core['border']};
    }}
    QToolTip {{
        background: {core['bg1']};
        color: {core['ink']};
        border: 1px solid {core['border']};
    }}

    /* -------- Lists & Tables -------- */
    QListWidget, QTableWidget {{
        background: white;
        color: {core['ink']};
        border: 1px solid {core['border']};
        outline: none;
        alternate-background-color: {core['tableAlt']};
    }}
    QHeaderView::section {{
        background: {core['headerBlue']};
        color: {core['ink']};
        border: 1px solid {core['border']};
        padding: 4px 6px;
        font-weight: 700;
    }}
    QTableWidget::item {{
        padding: 4px 6px;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background: {core['btnBlueHi']};
        color: white;
    }}
    QTableWidget::item:focus, QListWidget::item:focus {{
        outline: none;
        border: 1px solid {core['focus']};
    }}

    /* -------- ScrollBars (subtle) -------- */
    QScrollBar:vertical {{
        background: transparent;
        width: 12px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: #c9d9f7;
        min-height: 24px;
        border-radius: 6px;
        border: 1px solid {core['border']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: none; }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 12px;
        margin: 0;
    }}
    QScrollBar::handle:horizontal {{
        background: #c9d9f7;
        min-width: 24px;
        border-radius: 6px;
        border: 1px solid {core['border']};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: none; }}

    /* -------- Checkboxes in Audit (high contrast in light theme) -------- */
    QCheckBox::indicator {{
        width: 16px; height: 16px;
        border: 1px solid #7aa1db;
        background: #ffffff;
        border-radius: 3px;
    }}
    QCheckBox::indicator:checked {{
        border: 1px solid {core['btnBlue']};
        background: {core['btnBlue']};
        image: none;
    }}
    """
    qapp.setStyleSheet(qss)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)

        # Prefer green icon, fallback to fleet.ico
        for icon_name in ("fleet_green.ico", "fleet.ico"):
            icon_path = resource_path("assets", icon_name)
            if icon_path.exists():
                self.setWindowIcon(QIcon(str(icon_path)))
                break

        self.resize(1280, 800)

        # Shared state dict: {'fleet': [...], 'archive': [...], 'vor': [...], 'audits': [...]}
        self.state = load_all_state()

        # ----- Root layout: left nav + stacked pages -----
        central = QWidget()
        root = QHBoxLayout(central)
        self.setCentralWidget(central)

        # Left navigation
        self.nav = QListWidget()
        self.nav.setFixedWidth(220)
        for label in NAV_LABELS:
            item = QListWidgetItem(label)
            item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            self.nav.addItem(item)
        self.nav.setCurrentRow(0)
        root.addWidget(self.nav)

        # Stacked pages
        self.stack = QStackedWidget()
        root.addWidget(self.stack)

        # Instantiate pages (all share self.state)
        self.page_list    = ListPage(self.state)         # index 0
        self.page_detail  = DetailPage(self.state)       # index 1 (emits data_changed on save)
        self.page_vor_e   = VorEntryPage(self.state)     # index 2
        self.page_vor_h   = VorHistoryPage(self.state)   # index 3
        self.page_audit   = AuditPage(self.state)        # index 4
        self.page_audit_h = AuditHistoryPage(self.state) # index 5
        self.page_plan    = PlannerPage(self.state)      # index 6
        self.page_reports = ReportsPage(self.state)      # index 7

        # Add to stack in same order as NAV_LABELS
        for w in [
            self.page_list, self.page_detail, self.page_vor_e, self.page_vor_h,
            self.page_audit, self.page_audit_h, self.page_plan, self.page_reports
        ]:
            self.stack.addWidget(w)

        # Refresh pages on nav change
        self.nav.currentRowChanged.connect(self.on_nav_changed)
        self.stack.setCurrentIndex(0)

        # When 201 saves, refresh 101 & 601
        if hasattr(self.page_detail, "data_changed"):
            self.page_detail.data_changed.connect(self.on_data_changed)

        # When a snapshot is saved on 401, refresh 402 automatically
        if hasattr(self.page_audit, "snapshot_saved"):
            self.page_audit.snapshot_saved.connect(self.page_audit_h.reload)

    # ----- Handlers -----
    def on_nav_changed(self, index: int):
        """
        Keep pages in sync when the user navigates.
        """
        # 0 = LIST, 1 = DETAIL, 2 = VOR ENTRY, 3 = VOR HISTORY,
        # 4 = AUDIT, 5 = AUDIT HISTORY, 6 = PLANNER, 7 = REPORTS
        if index == 1 and hasattr(self.page_detail, "refresh_regs"):
            self.page_detail.refresh_regs()

        elif index == 2:
            # Rebuild registrations combo in VOR Entry page
            regs = sorted([
                (v.get("Vehicle Registration", "") or "").upper()
                for v in self.state["fleet"] if v.get("Vehicle Registration")
            ])
            if hasattr(self.page_vor_e, "sel_reg"):
                self.page_vor_e.sel_reg.clear()
                self.page_vor_e.sel_reg.addItems(regs)

        elif index == 3 and hasattr(self.page_vor_h, "reload"):
            self.page_vor_h.reload()

        elif index == 4 and hasattr(self.page_audit, "refresh_from_state"):
            self.page_audit.refresh_from_state()     # ensure fresh rows every time

        elif index == 5 and hasattr(self.page_audit_h, "reload"):
            self.page_audit_h.reload()

        elif index == 6 and hasattr(self.page_plan, "rebuild_table"):
            self.page_plan.rebuild_table()

        elif index == 7 and hasattr(self.page_reports, "reload_regs"):
            self.page_reports.reload_regs()

        self.stack.setCurrentIndex(index)

    def on_data_changed(self):
        """
        Called after any 'Save' action on 201 – Detail.
        Refresh 101 – List and 601 – Reports so due dates reflect the change.
        """
        if hasattr(self.page_list, "refresh_table"):
            self.page_list.refresh_table()
        if hasattr(self.page_reports, "reload_regs"):
            self.page_reports.reload_regs()


if __name__ == "__main__":
    # Run from the project root:  python .\main.py
    # Ensure app/__init__.py exists so Python treats 'app' as a package.
    app = QApplication(sys.argv)

    # Try to apply external theme first; fallback to built-in light theme if not found
    theme_file = resource_path("assets", "theme_light.qss")
    if not apply_theme_from_file(app, theme_file):
        apply_theme_light(app)

    w = MainWindow()
    w.show()
    sys.exit(app.exec())