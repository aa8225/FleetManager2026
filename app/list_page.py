# app/list_page.py

from __future__ import annotations
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QFileDialog,
    QTableWidget, QTableWidgetItem, QMessageBox, QHeaderView, QLabel
)
from PySide6.QtCore import Qt, QTimer, QEvent, QRect
from PySide6.QtGui import QColor, QBrush, QPainter, QFont, QFontMetricsF, QPen
import pandas as pd

from .model import (
    parse_any_date, to_dmy_str, date_class,
    save_json, FLEET_DB_PATH, rebuild_index,
    load_json, VOR_DB_PATH
)


# ----------------------------------------------------------------------
# MarqueeBanner: robust, painter-based, pixel-smooth scrolling text
# ----------------------------------------------------------------------
class MarqueeBanner(QWidget):
    """
    A robust, DPI-safe marquee that draws text with QPainter and scrolls it.
    This avoids QLabel sizing/eliding issues and guarantees full text visibility.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._text = ""
        self._gap = 80   # pixels between repeated text blocks
        self._speed = 1  # px per tick
        self._offset = 0  # current x-offset where text begins
        self._text_w = 0
        self._font = QFont(self.font())
        self._font.setPointSize(14)
        self._font.setBold(True)
        self._pen = QPen(QColor("#533f03"))  # text color
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(35)  # ~28 FPS

    def set_speed(self, px_per_tick: int):
        self._speed = max(1, int(px_per_tick))

    def set_gap(self, gap_px: int):
        self._gap = max(10, int(gap_px))

    def set_text(self, text: str):
        # Normalise whitespace to keep it single-line
        text = (text or "").replace("\r\n", " ").replace("\n", " ").replace("\r", " ").replace("\t", " ")
        text = " ".join(text.split())
        # Add a touch of padding at both ends (looks nicer when entering/exiting)
        if text:
            text = f"  {text}  "
        self._text = text
        self._recompute_metrics()
        # Restart from far right so it travels the full width
        self._offset = self.width()
        self.update()

    def set_text_color(self, qcolor: QColor | str):
        self._pen = QPen(QColor(qcolor))
        self.update()

    def set_banner_font(self, qfont: QFont):
        self._font = QFont(qfont)
        self._recompute_metrics()
        self._offset = self.width()
        self.update()

    def _recompute_metrics(self):
        fm = QFontMetricsF(self._font)
        if self._text:
            rect = fm.boundingRect(self._text)
            # ceil + a little slack so the tail is never clipped
            self._text_w = int(rect.width() + 1.0) + 24
        else:
            self._text_w = 0

    def resizeEvent(self, event):
        # When resized, start again from the far right
        self._offset = self.width()
        super().resizeEvent(event)

    def _tick(self):
        if not self._text_w:
            return
        self._offset -= self._speed
        # When the whole block has scrolled past, reset by one full block (text_w + gap)
        if self._offset <= -(self._text_w + self._gap):
            self._offset += (self._text_w + self._gap)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setPen(self._pen)
        painter.setFont(self._font)

        if not self._text_w:
            return

        # Baseline vertical centering
        fm = QFontMetricsF(self._font)
        baseline_y = int((self.height() + fm.ascent() - fm.descent()) / 2.0)

        # Start drawing from current offset; draw enough copies to fill the width
        x = self._offset
        full_block = self._text_w + self._gap
        width_limit = self.width()

        # Draw the first copy
        painter.drawText(int(x), baseline_y, self._text)

        # Draw extra copies to the right as needed
        while x + self._text_w < width_limit:
            x += full_block
            painter.drawText(int(x), baseline_y, self._text)

        # Also ensure one copy to the left to avoid hollow gaps when offset > 0
        x = self._offset - full_block
        while x + self._text_w > 0:
            painter.drawText(int(x), baseline_y, self._text)
            x -= full_block


class ListPage(QWidget):

    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self.by_reg = rebuild_index(self.state["fleet"])

        # --- Flash State (amber <-> light red when open VORs exist) ---
        self._flash_on = False

        # Timers (create BEFORE refresh calls)
        self._flash_timer = QTimer(self)
        self._flash_timer.timeout.connect(self._tick_flash)
        self._flash_timer.setInterval(600)

        self._build_ui()

        # Initial content
        self.refresh_table()
        self.refresh_vor_banner()

    def connect_vor_updates(self, vor_page):
        """Connect VOR Entry Page so banner refreshes instantly."""
        if hasattr(vor_page, "vor_updated"):
            vor_page.vor_updated.connect(self.refresh_vor_banner)

    # --------------------- BUILD UI -------------------------
    def _build_ui(self):
        layout = QVBoxLayout(self)

        # ---------------- MARQUEE BANNER CONTAINER ----------------
        self.vor_container = QWidget()
        self.vor_container.setObjectName("vorBannerContainer")
        self._apply_container_style(amber=True)  # default state
        self.vor_container.setFixedHeight(40)
        self.vor_container.installEventFilter(self)

        # The painter-based marquee widget
        self.marquee = MarqueeBanner(self.vor_container)
        self.marquee.setObjectName("vorMarquee")
        self.marquee.set_text_color("#533f03")
        self.marquee.set_speed(1)
        self.marquee.set_gap(80)

        # Manual layout: make the marquee fill the container
        def _position_marquee():
            self.marquee.setGeometry(QRect(0, 0, self.vor_container.width(), self.vor_container.height()))
        self.vor_container.resizeEvent = lambda e: ( _position_marquee(), QWidget.resizeEvent(self.vor_container, e) )

        layout.addWidget(self.vor_container)

        # ---------- Top Bar ----------
        top = QHBoxLayout()
        self.search = QLineEdit(placeholderText="Search registration (e.g. DA19 YBW)")
        btn_import = QPushButton("Import CSV")
        btn_export = QPushButton("Export CSV")
        btn_refresh = QPushButton("Refresh")
        top.addWidget(self.search)
        top.addWidget(btn_import)
        top.addWidget(btn_export)
        top.addWidget(btn_refresh)
        layout.addLayout(top)

        # ---------- Table ----------
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels([
            "REG", "DEPT", "MOT DUE", "LAST PMI",
            "LAST BRK", "NEXT PMI", "NEXT BRK", "LOLER EXP"
        ])
        hdr = self.table.horizontalHeader()
        for c in range(8):
            hdr.setSectionResizeMode(c, QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        layout.addWidget(self.table)

        # ---------- Wire events ----------
        self.search.textChanged.connect(self.refresh_table)
        btn_import.clicked.connect(self.import_csv)
        btn_export.clicked.connect(self.export_csv)
        btn_refresh.clicked.connect(self.refresh_table)

        self.setLayout(layout)

    # Banner container styles
    def _apply_container_style(self, amber=False, red=False):
        if amber:
            self.vor_container.setStyleSheet("""
                QWidget#vorBannerContainer {
                    background: #fff3cd; /* amber */
                    border: 1px solid #ffe08a;
                }
            """)
        elif red:
            self.vor_container.setStyleSheet("""
                QWidget#vorBannerContainer {
                    background: #ffeaea; /* light red */
                    border: 1px solid #f5b5b5;
                }
            """)

    # Flash ticker when any open VORs exist
    def _tick_flash(self):
        self._flash_on = not self._flash_on
        self._apply_container_style(red=self._flash_on, amber=not self._flash_on)

    # --------------------------------------------------------
    def eventFilter(self, obj, event):
        return super().eventFilter(obj, event)

    # --------------------------------------------------------
    def _mk_item(self, text, tooltip=None):
        it = QTableWidgetItem(text)
        if tooltip:
            it.setToolTip(tooltip)
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        return it

    # -------------------- REFRESH TABLE ---------------------
    def refresh_table(self):
        q = (self.search.text() or "").upper().strip()
        rows = []

        for v in self.state["fleet"]:
            reg = (v.get("Vehicle Registration", "") or "").upper()
            if q and q not in reg:
                continue
            rows.append({
                "REG": reg,
                "DEPT": v.get("Department", ""),
                "MOT DUE": parse_any_date(v.get("MOT Date")),
                "LAST PMI": to_dmy_str(v.get("Last 6 Weekly")),
                "LAST BRK": to_dmy_str(v.get("Last Brake Test")),
                "NEXT PMI": parse_any_date(v.get("Next PMI")),
                "NEXT BRK": parse_any_date(v.get("Next Brake Test")),
                "LOLER EXP": parse_any_date(v.get("LOLER Expiry")),
            })

        self.table.setRowCount(len(rows))

        for r, row in enumerate(rows):
            self.table.setItem(r, 0, self._mk_item(row["REG"], row["REG"]))
            self.table.setItem(r, 1, self._mk_item(row["DEPT"], row["DEPT"]))

            def put(col, val):
                txt = to_dmy_str(val) if val else ""
                item = self._mk_item(txt, txt)
                st = date_class(val) if val else ""
                if st == "crit":
                    item.setBackground(QBrush(QColor("#e12d39")))
                    item.setForeground(QBrush(QColor("#ffffff")))
                elif st == "warn":
                    item.setBackground(QBrush(QColor("#ffd166")))
                    item.setForeground(QBrush(QColor("#111111")))
                self.table.setItem(r, col, item)

            put(2, row["MOT DUE"])
            self.table.setItem(r, 3, self._mk_item(row["LAST PMI"] or "", row["LAST PMI"] or ""))
            self.table.setItem(r, 4, self._mk_item(row["LAST BRK"] or "", row["LAST BRK"] or ""))
            put(5, row["NEXT PMI"])
            put(6, row["NEXT BRK"])
            put(7, row["LOLER EXP"])

        self.refresh_vor_banner()

    # -------------------- IMPORT CSV ------------------------
    def import_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import CSV", filter="CSV files (*.csv)")
        if not path:
            return
        try:
            df = pandas_read_csv_safely(path)
            if "Vehicle Registration" not in df.columns:
                QMessageBox.warning(self, "Import failed",
                    'CSV must include "Vehicle Registration" column.')
                return

            fleet = self.state["fleet"]
            byreg = { (v.get("Vehicle Registration","") or "").upper(): i
                      for i, v in enumerate(fleet) }

            updated = 0
            added = 0

            for _, r in df.iterrows():
                reg = str(r.get("Vehicle Registration","")).upper().strip()
                if not reg:
                    continue
                row = { c: ("" if pd.isna(r[c]) else str(r[c])) for c in df.columns }
                if reg in byreg:
                    fleet[byreg[reg]] = row
                    updated += 1
                else:
                    fleet.append(row)
                    added += 1

            save_json(FLEET_DB_PATH, fleet)
            self.state["fleet"] = fleet
            self.by_reg = rebuild_index(fleet)

            QMessageBox.information(self, "Import complete",
                                    f"Updated: {updated}, Added: {added}")
            self.refresh_table()

        except Exception as e:
            QMessageBox.critical(self, "Import failed", str(e))

    # -------------------- EXPORT CSV ------------------------
    def export_csv(self):
        if not self.state["fleet"]:
            QMessageBox.information(self, "Export", "No data to export.")
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "Export CSV", "fleet_export.csv", "CSV files (*.csv)"
        )
        if not path:
            return

        try:
            keys = set([
                "Vehicle Registration", "Department", "MOT Date", "Last 6 Weekly",
                "Last Brake Test", "Next PMI", "Next Brake Test", "LOLER Expiry",
                "Tachograph Calibration Due", "Model", "Chassis Number", "VIN",
                "Gross Vehicle Wight (Kg)", "Tyre Front", "Tyre Rear"
            ])
            for v in self.state["fleet"]:
                keys.update(v.keys())

            df = pd.DataFrame(self.state["fleet"]).reindex(columns=list(keys))
            df.to_csv(path, index=False)
            QMessageBox.information(self, "Export", "Exported successfully.")

        except Exception as e:
            QMessageBox.critical(self, "Export failed", str(e))

    # ===========================================================
    #                   VOR MARQUEE (OPEN ONLY)
    #   Format: VOR: REG • REASON • Start: dd/mm/yyyy
    #   Also starts/stops flashing red when any open VOR exists.
    # ===========================================================
    def refresh_vor_banner(self):
        try:
            entries = load_json(VOR_DB_PATH, [])
            open_ones = [e for e in entries if not (e.get("rtsDate") or "").strip()]

            parts = []
            for e in open_ones:
                reg = (e.get("reg") or "").upper().strip()
                reason = (e.get("reason") or "")
                # Normalize reason to single line
                reason = (
                    reason.replace("\r\n"," ").replace("\n"," ")
                          .replace("\r"," ").replace("\t"," ")
                )
                reason = " ".join(reason.split())
                start_txt = to_dmy_str(e.get("startDate")) or "?"
                if reg:
                    parts.append(f"VOR: {reg} • {reason} • Start: {start_txt}")

            line = " *** ".join(parts).strip()
            self.marquee.set_text(line)

            # Flash if any open, else amber steady
            if open_ones:
                if not self._flash_timer.isActive():
                    self._flash_on = False
                    self._flash_timer.start()
            else:
                if self._flash_timer.isActive():
                    self._flash_timer.stop()
                self._apply_container_style(amber=True)

        except Exception:
            self.marquee.set_text("")
            if self._flash_timer.isActive():
                self._flash_timer.stop()
            self._apply_container_style(amber=True)


# ---------------------------------------------------------
def pandas_read_csv_safely(path: str) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])