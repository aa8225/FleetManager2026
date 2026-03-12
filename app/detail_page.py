# app/detail_page.py
from __future__ import annotations
from datetime import date, timedelta
import pandas as pd
from PySide6.QtCore import QDate, Signal, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QComboBox, QLineEdit, QDateEdit,
    QPushButton, QMessageBox, QHBoxLayout, QLabel, QFrame, QGridLayout,
    QGraphicsDropShadowEffect
)
from .model import save_json, FLEET_DB_PATH, rebuild_index, parse_any_date, to_dmy_str, to_iso

SENTINEL_EMPTY = QDate(1900, 1, 1)

# -------- helpers --------
def qdate_to_py(d: QDate | None):
    if not d or not d.isValid():
        return None
    if d <= SENTINEL_EMPTY:
        return None
    return date(d.year(), d.month(), d.day())

def to_qdate(dlike):
    d = parse_any_date(dlike)
    if not d:
        return SENTINEL_EMPTY
    return QDate(d.year, d.month, d.day)

def plus_days(d: date, n: int) -> date: return d + timedelta(days=n)
def plus_months(d: date, m: int) -> date: return (pd.Timestamp(d) + pd.DateOffset(months=m)).date()
def plus_years(d: date, y: int) -> date: return (pd.Timestamp(d) + pd.DateOffset(years=y)).date()

# --------- Card (bordered frame + card-style header) ----------
class Card(QFrame):
    """
    Card container with:
    • subtle border + rounded corners + drop shadow
    • a title area that looks like a section header (inside the card)
    • a padded body area for content

    Usage:
        card = Card("Current values (read-only)")
        body = card.body_layout
        body.addLayout(...)
    """
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")

        # Soft shadow for a true "card" look
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(16)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 45))  # semi-transparent shadow
        self.setGraphicsEffect(shadow)

        # Title label (section header)
        self.header = QLabel(title, self)
        self.header.setObjectName("CardHeader")
        self.header.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)

        # Layout structure
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)  # keep border clean; padding is inside wraps
        outer.setSpacing(0)

        # Header wrapper (sits inside the card, with divider below)
        header_wrap = QFrame(self)
        header_wrap.setObjectName("CardHeaderWrap")
        header_lay = QVBoxLayout(header_wrap)
        header_lay.setContentsMargins(16, 14, 16, 12)  # generous breathing room
        header_lay.setSpacing(0)
        header_lay.addWidget(self.header)
        outer.addWidget(header_wrap)

        # Body wrapper (where content goes)
        body_wrap = QFrame(self)
        body_wrap.setObjectName("CardBody")
        body_lay = QVBoxLayout(body_wrap)
        body_lay.setContentsMargins(16, 14, 16, 16)
        body_lay.setSpacing(10)
        outer.addWidget(body_wrap)

        self.body_layout: QVBoxLayout = body_lay


class DetailPage(QWidget):
    """
    • Read-only 'Current values'
    • 'Add New Event' (type, date, Save)
    • Emits data_changed after save so other pages refresh
    """
    data_changed = Signal()

    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()
        self.refresh_regs()

    # ----- UI helpers -----
    def _mk_ro(self):
        w = QLineEdit()
        w.setReadOnly(True)
        return w

    def _mk_date_input(self, placeholder="—"):
        """
        Date input: calendar popup + dd/MM/yyyy.
        Default = today (ready for quick entry); user can still type or pick.
        """
        w = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
        w.setMinimumDate(SENTINEL_EMPTY)
        w.setSpecialValueText(placeholder)
        w.setDate(QDate.currentDate())  # <-- default to today
        return w

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 12)
        root.setSpacing(12)

        # Registration selector
        top = QHBoxLayout()
        lbl = QLabel("Registration:")
        self.sel = QComboBox()
        self.sel.setMinimumWidth(260)
        top.addWidget(lbl)
        top.addWidget(self.sel, 1)
        top.addStretch()
        root.addLayout(top)

        # ===== Current values card =====
        card_current = Card("Current values (read-only)")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        form.setContentsMargins(0, 0, 0, 0)

        self.ro_mot = self._mk_ro()
        self.ro_l6w = self._mk_ro()
        self.ro_brk = self._mk_ro()
        self.ro_npmi = self._mk_ro()
        self.ro_nbrk = self._mk_ro()
        self.ro_loler = self._mk_ro()
        self.ro_tacho = self._mk_ro()

        form.addRow("MOT Due:", self.ro_mot)
        form.addRow("Last 6 Weekly (PMI):", self.ro_l6w)
        form.addRow("Last Brake Test:", self.ro_brk)
        form.addRow("Next PMI:", self.ro_npmi)
        form.addRow("Next Brake Test:", self.ro_nbrk)
        form.addRow("LOLER Expiry:", self.ro_loler)
        form.addRow("Tachograph Calibration Due:", self.ro_tacho)

        card_current.body_layout.addLayout(form)
        root.addWidget(card_current)

        # ===== Add New Event card =====
        card_event = Card("Add New Event")
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.cb_event = QComboBox()
        self.cb_event.addItems(["Select event...", "MOT", "PMI", "Brake Test", "LOLER", "Tachograph"])
        self.ev_date = self._mk_date_input()  # <-- defaults to today

        self.btn_save = QPushButton("Save")
        self.btn_save.setDefault(True)

        grid.addWidget(QLabel("Event"), 0, 0)
        grid.addWidget(self.cb_event, 0, 1)
        grid.addWidget(QLabel("Date"), 1, 0)
        grid.addWidget(self.ev_date, 1, 1)
        grid.addWidget(self.btn_save, 2, 0, 1, 2)

        card_event.body_layout.addLayout(grid)
        root.addWidget(card_event)
        root.addStretch(1)

        # Wire events
        self.sel.currentTextChanged.connect(self.load_selected)
        self.btn_save.clicked.connect(self.handle_save)

        # ===== Styles =====
        self.setStyleSheet("""
        /* Page base */
        QWidget {
            background: #eef3fa; /* light bluish app background */
            color: #0f172a; /* near-black text */
        }
        QLabel { font-weight: 600; }
        /* Inputs */
        QComboBox, QDateEdit, QLineEdit {
            border: 1px solid #cbd5e1; /* slate-300 */
            border-radius: 6px;
            background: #ffffff;
            padding: 6px 8px;
        }
        /* Read-only pills (values on the right) */
        QLineEdit[readOnly="true"] {
            background: #0b2f5f; /* deep navy */
            color: #ffffff;
            border: 1px solid #2a4161;
            border-radius: 6px;
            padding: 6px 8px;
        }
        /* Save button */
        QPushButton {
            background: #0a2c5a;
            color: #ffffff;
            border: 1px solid #2a4161;
            padding: 8px 12px;
            border-radius: 6px;
            font-weight: 700;
        }
        QPushButton:hover { background: #0d3366; }
        QPushButton:pressed { background: #0a274f; }

        /* ----- Card visuals ----- */
        #Card {
            background: #ffffff; /* card surface */
            border: 1px solid #e5e7eb; /* light border (stone-200) */
            border-radius: 10px;
        }
        #CardHeaderWrap {
            background: #ffffff; /* same as card surface */
            border-top-left-radius: 10px;
            border-top-right-radius: 10px;
            border-bottom: 1px solid #eef2f7; /* hairline divider */
        }
        #CardHeader {
            color: #0b2545; /* deep, slightly muted navy */
            font-size: 17px;
            font-weight: 800;
            letter-spacing: 0.3px;
        }
        #CardBody {
            background: #ffffff;
            border-bottom-left-radius: 10px;
            border-bottom-right-radius: 10px;
        }
        """)

    # ----- data helpers -----
    def refresh_regs(self):
        regs = sorted([(v.get('Vehicle Registration', '') or '').upper()
                       for v in self.state['fleet'] if v.get('Vehicle Registration')])
        self.sel.blockSignals(True)
        self.sel.clear()
        self.sel.addItems(regs)
        self.sel.blockSignals(False)
        if regs:
            self.load_selected(regs[0])

    def _find_vehicle(self, reg: str):
        return rebuild_index(self.state['fleet']).get(reg)

    def _set_ro(self, widget: QLineEdit, dlike):
        widget.setText(to_dmy_str(dlike) or "")

    def _refresh_current_fields(self, v):
        self._set_ro(self.ro_mot, v.get('MOT Date'))
        self._set_ro(self.ro_l6w, v.get('Last 6 Weekly'))
        self._set_ro(self.ro_brk, v.get('Last Brake Test'))
        self._set_ro(self.ro_npmi, v.get('Next PMI'))
        self._set_ro(self.ro_nbrk, v.get('Next Brake Test'))
        self._set_ro(self.ro_loler, v.get('LOLER Expiry'))
        self._set_ro(self.ro_tacho, v.get('Tachograph Calibration Due'))

    def load_selected(self, reg: str):
        v = self._find_vehicle(reg)
        if not v:
            return
        self._refresh_current_fields(v)
        self.cb_event.setCurrentIndex(0)
        # Default date for new event: today
        self.ev_date.setDate(QDate.currentDate())

    # ----- save logic -----
    def handle_save(self):
        reg = self.sel.currentText()
        v = self._find_vehicle(reg)
        if not v:
            return

        etype = self.cb_event.currentText()
        if etype not in {"MOT", "PMI", "Brake Test", "LOLER", "Tachograph"}:
            QMessageBox.warning(self, "Event", "Please choose an event type.")
            return

        d = qdate_to_py(self.ev_date.date())
        if not d:
            QMessageBox.warning(self, "Event", "Please pick a valid date.")
            return

        msg = ""
        if etype == "PMI":
            v["Last 6 Weekly"] = to_iso(d)
            due = plus_days(d, 42)
            v["Next PMI"] = to_iso(due)
            msg = f"PMI saved. Next PMI = {to_dmy_str(due)}"
        elif etype == "Brake Test":
            v["Last Brake Test"] = to_iso(d)
            due = plus_days(d, 42)
            v["Next Brake Test"] = to_iso(due)
            msg = f"Brake test saved. Next Brake = {to_dmy_str(due)}"
        elif etype == "MOT":
            due = plus_years(d, 1)
            v["MOT Date"] = to_iso(due)
            msg = f"MOT due set to {to_dmy_str(due)} (from test {to_dmy_str(d)})"
        elif etype == "LOLER":
            exp = plus_months(d, 6)
            v["LOLER Expiry"] = to_iso(exp)
            msg = f"LOLER expiry set to {to_dmy_str(exp)}"
        elif etype == "Tachograph":
            due = plus_years(d, 2)
            v["Tachograph Calibration Due"] = to_iso(due)
            msg = f"Tachograph due set to {to_dmy_str(due)}"

        save_json(FLEET_DB_PATH, self.state["fleet"])
        self._refresh_current_fields(v)

        # Reset controls ready for another quick entry (defaults to today)
        self.cb_event.setCurrentIndex(0)
        self.ev_date.setDate(QDate.currentDate())

        QMessageBox.information(self, "Saved", msg)
        self.data_changed.emit()