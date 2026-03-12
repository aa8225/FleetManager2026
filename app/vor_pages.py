# app/vor_pages.py

from __future__ import annotations
from datetime import date

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QComboBox, QDateEdit, QLineEdit,
    QPushButton, QMessageBox, QListWidget, QListWidgetItem, QLabel,
    QHBoxLayout, QScrollArea, QSizePolicy
)

from .model import (
    save_json, load_json, VOR_DB_PATH,
    parse_any_date, to_iso, to_dmy_str
)

# ---------------------- helpers ----------------------
def to_qdate(dlike):
    d = parse_any_date(dlike)
    if not d:
        return QDate()
    return QDate(d.year, d.month, d.day)


# ======================================================
#                 VOR ENTRY PAGE (301)
# ======================================================
class VorEntryPage(QWidget):
    """
    - Start & RTS are QDateEdit (dd/MM/yyyy, calendarPopup, typable).
    - Both default to today for new records.
    - Sticky bottom bar keeps 'Save VOR' visible on resize.
    - Emits vor_updated after every save so List banner & History refresh.
    """
    vor_updated = Signal()

    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # -------- Scrollable content (Save bar remains visible) --------
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        form_host = QWidget()
        host_layout = QVBoxLayout(form_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(10)

        # --- Top row: vehicle + existing + New ---
        top = QHBoxLayout()
        regs = sorted([
            (v.get('Vehicle Registration', '') or '').upper()
            for v in self.state['fleet'] if v.get('Vehicle Registration')
        ])
        self.sel_reg = QComboBox()
        self.sel_reg.addItems(regs)
        self.sel_reg.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

        self.sel_existing = QComboBox()
        self.sel_existing.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)

        self.btn_new = QPushButton("New record")

        top.addWidget(QLabel("Vehicle"))
        top.addWidget(self.sel_reg, 2)
        top.addSpacing(8)
        top.addWidget(QLabel("Records"))
        top.addWidget(self.sel_existing, 2)
        top.addSpacing(8)
        top.addWidget(self.btn_new, 0)
        host_layout.addLayout(top)

        # --- Main form ---
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        form.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)

        # Start date (today by default)
        self.d_start = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
        self.d_start.setDate(QDate.currentDate())
        self.d_start.setToolTip("VOR start date (dd/MM/yyyy). Type or pick from calendar.")

        # Reason
        self.f_reason = QLineEdit()
        self.f_reason.setPlaceholderText("Enter reason for VOR...")

        # RTS date (identical to Start; today by default)
        self.d_rts = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
        self.d_rts.setDate(QDate.currentDate())
        self.d_rts.setToolTip("Return to service (dd/MM/yyyy). Type or pick from calendar.")

        form.addRow("VOR start date", self.d_start)
        form.addRow("Reason for VOR", self.f_reason)
        form.addRow("Return to service (RTS)", self.d_rts)

        host_layout.addLayout(form)
        host_layout.addStretch(1)

        scroll.setWidget(form_host)
        root.addWidget(scroll, 1)   # stretch=1 → scroll area takes flexible space

        # -------- Sticky bottom bar with Save (always visible) --------
        bottom = QHBoxLayout()
        bottom.setContentsMargins(8, 8, 8, 8)
        bottom.addStretch(1)

        self.btn_save = QPushButton("Save VOR")
        self.btn_save.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        bottom.addWidget(self.btn_save, 0, Qt.AlignRight)

        root.addLayout(bottom, 0)   # stretch=0 → stays visible

        # Wiring
        self.btn_save.clicked.connect(self.save_vor)
        self.btn_new.clicked.connect(self._start_new_record)
        self.sel_reg.currentTextChanged.connect(self._reload_existing_for_vehicle)
        self.sel_existing.currentIndexChanged.connect(self._load_selected_existing)
        self.d_start.dateChanged.connect(self._try_prefill_for_key)

        # Initial load
        self._reload_existing_for_vehicle()

    # ---------- helpers ----------
    def _current_key(self):
        reg = self.sel_reg.currentText()
        s = self.d_start.date()
        start_iso = to_iso(date(s.year(), s.month(), s.day())) if s.isValid() else ''
        return reg, start_iso

    def _load_by_key(self, reg: str, start_iso: str):
        entries = load_json(VOR_DB_PATH, [])
        return next(
            (x for x in entries
             if x.get('reg', '').upper() == reg.upper()
             and x.get('startDate', '') == start_iso),
            None
        )

    def _reload_existing_for_vehicle(self):
        self.sel_existing.blockSignals(True)
        self.sel_existing.clear()
        reg = self.sel_reg.currentText()
        if reg:
            entries = load_json(VOR_DB_PATH, [])
            mine = [e for e in entries if e.get('reg', '').upper() == reg.upper()]
            mine.sort(key=lambda x: parse_any_date(x.get('startDate')) or date(1970, 1, 1), reverse=True)
            for e in mine:
                start = to_dmy_str(e.get('startDate')) or "?"
                status = "OPEN" if not e.get('rtsDate') else "CLOSED"
                self.sel_existing.addItem(f"{start} • {status}", e.get('startDate'))
        self.sel_existing.blockSignals(False)
        self._start_new_record()

    def _load_selected_existing(self, _index: int):
        start_iso = self.sel_existing.currentData()
        reg = self.sel_reg.currentText()
        if not reg or not start_iso:
            self._start_new_record()
            return

        existing = self._load_by_key(reg, start_iso)
        if existing:
            self.d_start.setDate(to_qdate(existing.get('startDate')) or QDate.currentDate())
            self.f_reason.setText(existing.get('reason', ''))
            rts_qd = to_qdate(existing.get('rtsDate'))
            self.d_rts.setDate(rts_qd if rts_qd.isValid() else QDate.currentDate())
        else:
            self._start_new_record()

    def _start_new_record(self):
        today = QDate.currentDate()
        self.d_start.setDate(today)
        self.d_rts.setDate(today)
        self.f_reason.clear()
        self.sel_existing.setCurrentIndex(-1)

    def _try_prefill_for_key(self, *_):
        reg, start_iso = self._current_key()
        if not reg or not start_iso:
            return
        existing = self._load_by_key(reg, start_iso)
        if existing:
            self.f_reason.setText(existing.get('reason', ''))
            rts_qd = to_qdate(existing.get('rtsDate'))
            self.d_rts.setDate(rts_qd if rts_qd.isValid() else QDate.currentDate())

    # ---------- save ----------
    def save_vor(self):
        reg, start_iso = self._current_key()
        if not reg:
            QMessageBox.warning(self, "VOR", "Pick a registration.")
            return
        if not start_iso:
            QMessageBox.warning(self, "VOR", "Pick a valid start date.")
            return

        rts = self.d_rts.date()
        rts_iso = ''
        if rts and rts.isValid():
            rts_iso = to_iso(date(rts.year(), rts.month(), rts.day()))

        # RTS >= Start when present
        if rts_iso:
            s_dt = parse_any_date(start_iso)
            r_dt = parse_any_date(rts_iso)
            if r_dt and s_dt and r_dt < s_dt:
                QMessageBox.warning(self, "VOR", "RTS date cannot be before the start date.")
                return

        payload = {
            'reg': reg,
            'startDate': start_iso,
            'reason': self.f_reason.text().strip(),
            'rtsDate': rts_iso,
            'status': 'closed' if rts_iso else 'open',
            'updatedAt': to_iso(date.today())
        }

        current = load_json(VOR_DB_PATH, [])
        idx = next((i for i, x in enumerate(current)
                    if x.get('reg', '').upper() == reg.upper()
                    and x.get('startDate', '') == start_iso), -1)
        if idx >= 0:
            current[idx] = payload
        else:
            current.append(payload)

        save_json(VOR_DB_PATH, current)
        QMessageBox.information(self, "VOR", "VOR saved.")

        self.vor_updated.emit()
        self._reload_existing_for_vehicle()
        self._select_record_in_dropdown(start_iso)

    def _select_record_in_dropdown(self, start_iso: str):
        for i in range(self.sel_existing.count()):
            if self.sel_existing.itemData(i) == start_iso:
                self.sel_existing.setCurrentIndex(i)
                return


# ======================================================
#                VOR HISTORY PAGE (302)
# ======================================================
class VorHistoryPage(QWidget):
    """
    Minimal history list:
    - Open = light red, Closed = light green
    - Double-click/Enter emits open_record_requested(reg, start_iso)
    """
    open_record_requested = Signal(str, str)

    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()
        self.reload()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        header.addWidget(QLabel("VOR History"), 0, Qt.AlignLeft)
        header.addStretch(1)
        layout.addLayout(header)

        self.list = QListWidget()
        self.list.itemActivated.connect(self._on_item_activated)
        self.list.itemDoubleClicked.connect(self._on_item_activated)
        layout.addWidget(self.list)

    def reload(self):
        self.list.clear()
        entries = load_json(VOR_DB_PATH, [])

        def last_activity(e):
            return parse_any_date(e.get('rtsDate')) or parse_any_date(e.get('startDate')) or date(1970, 1, 1)

        entries.sort(key=last_activity, reverse=True)

        for e in entries:
            reg = (e.get('reg', '') or '').upper()
            start_iso = e.get('startDate', '') or ''
            start = to_dmy_str(start_iso) or "?"
            reason = e.get('reason', '') or ''
            rts = to_dmy_str(e.get('rtsDate')) or '—'
            is_closed = bool(e.get('rtsDate'))
            status_tag = "CLOSED" if is_closed else "OPEN"

            txt = f"{reg} • Start: {start} • Reason: {reason} • RTS: {rts} • {status_tag}"
            item = QListWidgetItem(txt)

            if is_closed:
                item.setBackground(QBrush(QColor("#e6ffed")))
                item.setForeground(QBrush(QColor("#0b3d0b")))
            else:
                item.setBackground(QBrush(QColor("#ffeaea")))
                item.setForeground(QBrush(QColor("#5c0000")))

            item.setData(Qt.UserRole, (reg, start_iso))
            self.list.addItem(item)

    def _on_item_activated(self, item: QListWidgetItem):
        data = item.data(Qt.UserRole) if item else None
        if data and isinstance(data, tuple) and len(data) == 2:
            reg, start_iso = data
            self.open_record_requested.emit(reg, start_iso)