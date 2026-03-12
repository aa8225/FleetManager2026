# app/audit_pages.py
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Dict

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QPushButton, QMessageBox, QListWidget, QListWidgetItem, QHBoxLayout,
    QCheckBox, QWidget as Qw, QGridLayout
)

from .model import load_json, save_json, AUDITS_DB_PATH

AUDIT_COLUMNS = [
    "Vehicle Registration",
    "Tax",
    "Plating Cert",           # bool
    "MOT",
    "Tacho Cal",
    "Last SVC",
    "Last Brake",
    "LOLER",
    "Tyre WS",                # bool
    "Defects"                 # bool
]

BOOL_COL_IDS = {AUDIT_COLUMNS.index("Plating Cert"),
                AUDIT_COLUMNS.index("Tyre WS"),
                AUDIT_COLUMNS.index("Defects")}

class AuditPage(QWidget):
    """
    PAGE 401 – Audit editor
    - Pre-populates one row per registration from state['fleet'] on open
    - Enter a snapshot (dates as dd/mm/yyyy strings; booleans via checkboxes)
    - Saves to audits_db.json as a new snapshot
    """
    snapshot_saved = Signal()

    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()
        self.refresh_from_state()   # populate immediately

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("PAGE 401 – VEHICLE FILE AUDIT"))

        self.tbl = QTableWidget(0, len(AUDIT_COLUMNS))
        self.tbl.setHorizontalHeaderLabels(AUDIT_COLUMNS)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setAlternatingRowColors(True)
        layout.addWidget(self.tbl)

        # Buttons
        btns = QHBoxLayout()
        self.btn_save = QPushButton("Save Audit Snapshot")
        self.btn_refresh = QPushButton("Refresh")
        btns.addWidget(self.btn_save)
        btns.addWidget(self.btn_refresh)
        btns.addStretch(1)
        layout.addLayout(btns)

        self.btn_save.clicked.connect(self.save_snapshot)
        self.btn_refresh.clicked.connect(self.refresh_from_state)

        # High-contrast checkbox styling (works for real QCheckBox widgets)
        self.setStyleSheet("""
            QCheckBox::indicator {
                width: 16px; height: 16px;
                border: 1px solid #c0cde0;
                background: #0a2548;
            }
            QCheckBox::indicator:checked {
                border: 1px solid #ffd84d;
                background: #ffd84d;
            }
        """)

    def _set_checkbox_cell(self, row: int, col: int, checked: bool = False):
        cb = QCheckBox()
        cb.setChecked(checked)
        # Center the checkbox using a container + layout
        container = Qw()
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(cb, 0, 0, alignment=Qt.AlignCenter)
        self.tbl.setCellWidget(row, col, container)

    def refresh_from_state(self):
        # Build rows from the current fleet list
        regs = [(v.get("Vehicle Registration", "") or "").upper()
                for v in self.state["fleet"] if v.get("Vehicle Registration")]
        regs = sorted(regs)

        self.tbl.clearContents()
        self.tbl.setRowCount(len(regs))

        for r, reg in enumerate(regs):
            for c, col in enumerate(AUDIT_COLUMNS):
                if c == 0:  # REG column (read-only text)
                    it = QTableWidgetItem(reg)
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.tbl.setItem(r, c, it)
                elif c in BOOL_COL_IDS:
                    self._set_checkbox_cell(r, c, checked=False)
                else:
                    it = QTableWidgetItem("")         # user can type text (e.g., dd/mm/yyyy)
                    self.tbl.setItem(r, c, it)

    def save_snapshot(self):
        rows: List[Dict] = []
        for r in range(self.tbl.rowCount()):
            row = {}
            for c, col in enumerate(AUDIT_COLUMNS):
                if c in BOOL_COL_IDS:
                    # Read from the QCheckBox cell widget
                    container = self.tbl.cellWidget(r, c)
                    if container is not None:
                        cb = container.findChild(QCheckBox)
                        row[col] = bool(cb.isChecked()) if cb else False
                    else:
                        row[col] = False
                else:
                    it = self.tbl.item(r, c)
                    row[col] = (it.text().strip() if it else "")
            rows.append(row)

        if not rows:
            QMessageBox.warning(self, "Audit", "Nothing to save. Add vehicles first.")
            return

        audits = load_json(AUDITS_DB_PATH, [])
        snapshot = {
            "id": "AUD" + uuid.uuid4().hex[:8].upper(),
            "takenAt": datetime.now().isoformat(),
            "rows": rows
        }
        audits.append(snapshot)
        save_json(AUDITS_DB_PATH, audits)
        QMessageBox.information(self, "Audit", "✔ AUDIT SAVED SUCCESSFULLY")
        self.snapshot_saved.emit()


class AuditHistoryPage(QWidget):
    """
    PAGE 402 – Audit history viewer
    - Lists saved snapshots (newest first)
    - Displays rows in read-only table for the selected snapshot
    """
    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()
        self.reload()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("PAGE 402 – AUDIT HISTORY"))
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self.load_selected)
        layout.addWidget(self.list)
        self.tbl = QTableWidget(0, 0)
        self.tbl.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tbl)

    def reload(self):
        self.audits = list(load_json(AUDITS_DB_PATH, []))
        # newest first
        self.audits.sort(key=lambda a: a.get("takenAt", ""), reverse=True)
        self.list.clear()
        for a in self.audits:
            lbl = f"Audit – {a.get('takenAt','')[:16].replace('T',' ')}"
            self.list.addItem(QListWidgetItem(lbl))
        if self.audits:
            self.list.setCurrentRow(0)
            self.load_selected(0)
        else:
            self.tbl.setRowCount(0)
            self.tbl.setColumnCount(0)

    def load_selected(self, idx: int):
        if idx < 0 or idx >= len(self.audits):
            return
        rows = self.audits[idx].get("rows", [])
        # determine columns as union of keys, with preferred order
        cols = list(AUDIT_COLUMNS)
        for r in rows:
            for k in r.keys():
                if k not in cols:
                    cols.append(k)

        self.tbl.setColumnCount(len(cols))
        self.tbl.setHorizontalHeaderLabels(cols)
        self.tbl.setRowCount(len(rows))

        for r_i, r in enumerate(rows):
            for c_i, col in enumerate(cols):
                val = r.get(col, "")
                if isinstance(val, bool):
                    # Read-only checkbox look (✓/blank)
                    txt = "✓" if val else ""
                    it = QTableWidgetItem(txt)
                    it.setTextAlignment(Qt.AlignCenter)
                else:
                    it = QTableWidgetItem(str(val))
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.tbl.setItem(r_i, c_i, it)