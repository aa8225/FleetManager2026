# app/planner_page.py
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import List, Dict, Tuple

from PySide6.QtCore import (
    Qt, QRectF, QRect, QSize, QPointF, QPoint, QDate, QStandardPaths,
    QFileInfo, QDir, QFile, QIODevice, QUrl
)
from PySide6.QtGui import (
    QPainter, QColor, QFont, QPen, QBrush, QPdfWriter, QPageLayout, QPageSize,
    QDesktopServices, QFontMetrics
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox, QDateEdit, QPushButton, QFrame,
    QSizePolicy, QTableWidget, QTableWidgetItem, QHeaderView, QStyledItemDelegate,
    QApplication, QStyle, QStyleOptionViewItem, QFileDialog, QMessageBox
)

from .model import parse_any_date

# ----------------- UI constants -----------------
MONTHS = ["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]

# Recurrence
PMI_INTERVAL_DAYS   = 42   # PMI every ~6 weeks
BRAKE_INTERVAL_DAYS = 84   # Brake test every ~12 weeks

# Colours (legend + pills)
COL_MOT   = "#e12d39"  # red
COL_PMI   = "#2f80ed"  # blue
COL_BRAKE = "#2ecc71"  # green
COL_TACHO = "#ffd166"  # yellow
COL_LOLER = "#f39c12"  # orange

LETTER_COLOURS: Dict[str, str] = {
    "M": COL_MOT,
    "P": COL_PMI,
    "B": COL_BRAKE,
    "T": COL_TACHO,
    "L": COL_LOLER,
}
LETTER_TEXT_COLOURS: Dict[str, str] = {
    "M": "#ffffff",
    "P": "#ffffff",
    "B": "#ffffff",
    "T": "#111111",  # on yellow
    "L": "#111111",  # on orange
}

# Table theme (header) to match your dark blue style
HEADER_BG = QColor("#0b2a55")
HEADER_FG = QColor("#ffffff")
GRID_COLOUR = QColor("#2a4161")
SEP_COLOUR  = QColor("#cfcfcf")


# ===========================
# Utility: date helpers
# ===========================
def recur_within_year(start_like, interval_days: int, target_year: int) -> List[date]:
    d = parse_any_date(start_like)
    if not d:
        return []
    while d.year < target_year:
        d += timedelta(days=interval_days)
    out: List[date] = []
    while d.year == target_year:
        out.append(d)
        d += timedelta(days=interval_days)
    return out

def mark_if_in_year(date_like, target_year: int):
    d = parse_any_date(date_like)
    return d if (d and d.year == target_year) else None


# ===========================
# ON‑SCREEN PILLS (uniform, wrap if needed)
# with sizeHint() so rows are always tall enough
# ===========================
class LegendTextDelegate(QStyledItemDelegate):
    """
    Uniform coloured pills with perfectly centred letters.
    - One pill width/height for the whole view (no per‑cell scaling).
    - Wrap to two lines if needed (never shrink).
    - sizeHint() returns the required height so rows aren’t clipped.
    """
    TOKEN_SET = ("M","P","B","T","L")

    # Shared cache so all cells have identical sizing
    _cache_ready = False
    _pill_w = 0.0
    _pill_h = 0.0
    _gap_x  = 8.0
    _gap_y  = 4.0
    _radius = 8.0
    _side_pad = 8.0
    _letter_font: QFont | None = None
    _metrics: QFontMetrics | None = None

    @classmethod
    def _ensure_cache(cls, base_font: QFont):
        if cls._cache_ready:
            return
        f = QFont(base_font)
        f.setBold(True)
        cls._letter_font = f
        fm = QFontMetrics(f)
        cls._metrics = fm
        widest = max(fm.horizontalAdvance(t) for t in cls.TOKEN_SET)
        vpad = 4  # px
        hpad = 6  # px
        cls._pill_w = float(widest + 2*hpad)
        cls._pill_h = float(fm.height() + 2*vpad)  # tall enough for all glyphs
        cls._gap_x  = 8.0
        cls._gap_y  = 3.0
        cls._radius = 8.0
        cls._side_pad = 8.0
        cls._cache_ready = True

    # --- internal helpers ---
    def _parse_tokens(self, index) -> List[str]:
        raw = (index.data() or "").strip()
        return [t for t in raw.split() if t in self.TOKEN_SET]

    def _layout_lines(self, tokens: List[str], avail_w: float) -> List[List[str]]:
        """Return 1 or 2 lines (greedy) at uniform pill size."""
        pill_w, gap_x = self._pill_w, self._gap_x
        if not tokens:
            return []
        one_w = len(tokens)*pill_w + (len(tokens)-1)*gap_x
        if one_w <= avail_w:
            return [tokens]
        line1: List[str] = []
        used = 0.0
        for t in tokens:
            add = pill_w if not line1 else (gap_x + pill_w)
            if used + add <= avail_w or not line1:
                line1.append(t); used += add
            else:
                break
        line2 = tokens[len(line1):]
        return [line1, line2]

    # --- painting ---
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        # background / selection without text
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

        # REG column uses default painting
        if index.column() == 0:
            return

        # initialize cache for consistent sizing
        self._ensure_cache(painter.font())
        fm = self._metrics
        if fm is None:
            return

        tokens = self._parse_tokens(index)
        if not tokens:
            return

        # working rect
        r = option.rect.adjusted(int(self._side_pad), 0, -int(self._side_pad), 0)
        lines = self._layout_lines(tokens, r.width())
        pill_w, pill_h = self._pill_w, self._pill_h
        gap_x, gap_y = self._gap_x, self._gap_y

        total_h = len(lines)*pill_h + (len(lines)-1)*gap_y
        start_y = r.center().y() - total_h/2.0

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setFont(self._letter_font or painter.font())

        for li, line in enumerate(lines):
            row_w = len(line)*pill_w + (len(line)-1)*gap_x
            start_x = r.left() + (r.width() - row_w)/2.0
            y = start_y + li*(pill_h + gap_y)
            for i, tok in enumerate(line):
                bg = QColor(LETTER_COLOURS.get(tok, "#777"))
                fg = QColor(LETTER_TEXT_COLOURS.get(tok, "#fff"))
                x = start_x + i*(pill_w + gap_x)
                rect = QRectF(round(x), round(y), round(pill_w), round(pill_h))

                # pill
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(bg))
                painter.drawRoundedRect(rect, self._radius, self._radius)

                # letter (robust centring by Qt)
                painter.setPen(QPen(fg))
                painter.drawText(rect, Qt.AlignCenter, tok)
        painter.restore()

    # --- size hint so rows are tall enough for pills (1 or 2 lines) ---
    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        # ensure cache
        self._ensure_cache(QFont())
        tokens = self._parse_tokens(index)
        if not tokens:
            # fall back to a minimal row height (font height + a bit)
            fm = self._metrics or QFontMetrics(QFont())
            return QSize(int(self._pill_w), int(max(self._pill_h, fm.height() + 6)))

        # available width for pills in this cell
        # option.rect.width() may be 0 during initial layout; use live column width then
        avail_w = option.rect.width()
        if avail_w <= 1:
            tv = index.model().parent()  # QTableWidget
            try:
                avail_w = max(1, tv.columnWidth(index.column()) - 2*int(self._side_pad))
            except Exception:
                avail_w = 120  # safe fallback

        lines = self._layout_lines(tokens, avail_w)
        h = len(lines)*self._pill_h + (len(lines)-1)*self._gap_y
        # add a couple of pixels so grid lines never touch glyphs
        return QSize(int(self._pill_w), int(h + 3))


# ===========================
# PLANNER PAGE (UI + Safe Print)
# ===========================
class PlannerPage(QWidget):
    """
    PAGE 501 – Maintenance planner – FULL YEAR
      - P(=PMI) every 42 days from Next PMI
      - B(=Brake) every 84 days from Next Brake Test
      - M, T, L if they fall in selected year
      - On‑screen: legend + uniform pills (wrap when needed) with sizeHint-driven row heights
      - Print: custom "Safe Print" painter (titles → header → rows), whole‑row pagination
    """
    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()
        self.rebuild_table()

    def _build_ui(self):
        root = QVBoxLayout(self)

        # Header bar
        hdr = QHBoxLayout()
        title = QLabel("PAGE 501 – MAINTENANCE PLANNER – FULL YEAR")
        title.setStyleSheet("font-weight:600;")
        hdr.addWidget(title)
        hdr.addStretch(1)

        hdr.addWidget(QLabel("Year:"))
        self.spin_year = QSpinBox()
        self.spin_year.setRange(2000, 2100)
        self.spin_year.setValue(date.today().year)
        hdr.addWidget(self.spin_year)

        hdr.addSpacing(16)
        self.from_date = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
        self.to_date   = QDateEdit(calendarPopup=True, displayFormat="dd/MM/yyyy")
        for d in (self.from_date, self.to_date):
            d.setMinimumWidth(150); d.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self._reset_range_to_year(self.spin_year.value())

        hdr.addWidget(QLabel("From:")); hdr.addWidget(self.from_date)
        hdr.addSpacing(6)
        hdr.addWidget(QLabel("To:"));   hdr.addWidget(self.to_date)
        hdr.addSpacing(12)

        self.btn_print = QPushButton("Print")
        self.btn_print.setToolTip("Export planner to PDF for the selected date range")
        hdr.addWidget(self.btn_print)

        root.addLayout(hdr)

        # Legend
        legend = QHBoxLayout(); legend.setSpacing(10)
        legend.addWidget(self._legend_badge(COL_MOT,   "M • MOT"))
        legend.addWidget(self._legend_badge(COL_PMI,   "P • PMI"))
        legend.addWidget(self._legend_badge(COL_BRAKE, "B • Brake Test"))
        legend.addWidget(self._legend_badge(COL_TACHO, "T • Tachograph"))
        legend.addWidget(self._legend_badge(COL_LOLER, "L • LOLER"))
        legend.addStretch(1)
        root.addLayout(legend)

        # On‑screen table (REG + 12 months)
        self.tbl = QTableWidget(0, 13)
        self.tbl.setHorizontalHeaderLabels(["REG"] + MONTHS)
        hdrv: QHeaderView = self.tbl.horizontalHeader()
        hdrv.setStretchLastSection(False)
        hdrv.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        for c in range(1, 13):
            hdrv.setSectionResizeMode(c, QHeaderView.Stretch)

        # Delegate on month columns
        self.legend_delegate = LegendTextDelegate(self.tbl)
        for c in range(1, 13):
            self.tbl.setItemDelegateForColumn(c, self.legend_delegate)

        # Recompute row heights whenever columns are resized (affects wrapping)
        hdrv.sectionResized.connect(self._resize_rows_safely)

        root.addWidget(self.tbl)

        # Events
        self.spin_year.valueChanged.connect(self._on_year_changed)
        self.btn_print.clicked.connect(self._on_print_clicked)

        # Theme
        self.setStyleSheet("""
        QTableWidget { gridline-color: #2a4161; }
        QHeaderView::section { background: #0b2a55; color: #fff; }
        QTableWidget::item { padding: 2px 4px; }
        """)

    def _resize_rows_safely(self, *_):
        # Allow Qt to query delegate sizeHint and make rows tall enough
        self.tbl.resizeRowsToContents()

    def _legend_badge(self, color_hex: str, text: str) -> QWidget:
        box = QHBoxLayout(); box.setContentsMargins(0,0,0,0); box.setSpacing(8)
        swatch = QFrame(); swatch.setFixedSize(16,16)
        swatch.setStyleSheet(f"background:{color_hex}; border-radius:8px; border:1px solid rgba(0,0,0,0.15);")
        lbl = QLabel(text); lbl.setStyleSheet("color:#0b2a55;")
        wrap = QWidget(); wrap.setLayout(box)
        box.addWidget(swatch); box.addWidget(lbl)
        return wrap

    def _reset_range_to_year(self, yr: int):
        self.from_date.setDate(QDate(yr,1,1))
        self.to_date.setDate(QDate(yr,12,31))

    def _on_year_changed(self, yr: int):
        self._reset_range_to_year(yr)
        self.rebuild_table()

    # ------------- build on‑screen table data -------------
    def rebuild_table(self):
        yr = self.spin_year.value()
        fleet = list(self.state.get("fleet", []))

        records = []
        for v in fleet:
            reg = (v.get("Vehicle Registration","") or "").upper()
            if not reg: continue
            months: List[List[str]] = [[] for _ in range(12)]
            for d in recur_within_year(v.get("Next PMI"), PMI_INTERVAL_DAYS, yr):
                months[d.month-1].append("P")
            for d in recur_within_year(v.get("Next Brake Test"), BRAKE_INTERVAL_DAYS, yr):
                months[d.month-1].append("B")
            d_mot   = mark_if_in_year(v.get("MOT Date"), yr)
            d_tach  = mark_if_in_year(v.get("Tachograph Calibration Due"), yr)
            d_loler = mark_if_in_year(v.get("LOLER Expiry"), yr)
            if d_mot:   months[d_mot.month-1].append("M")
            if d_tach:  months[d_tach.month-1].append("T")
            if d_loler: months[d_loler.month-1].append("L")
            records.append((reg, months))

        # Fill
        self.tbl.setRowCount(len(records))
        order = ["P","B","M","T","L"]
        for r,(reg,months) in enumerate(records):
            it_reg = QTableWidgetItem(reg); it_reg.setFlags(it_reg.flags() & ~Qt.ItemIsEditable)
            self.tbl.setItem(r, 0, it_reg)
            for m in range(12):
                shown = [ch for ch in order if ch in set(months[m])]
                it = QTableWidgetItem(" ".join(shown)); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.tbl.setItem(r, m+1, it)

        # Let Qt ask our delegate for the required row height
        self.tbl.resizeRowsToContents()

    # ===========================
    # SAFE PRINT (custom painter)
    # ===========================
    @staticmethod
    def _mm_to_px(mm: float, dpi: int) -> float:
        return mm * dpi / 25.4

    def _collect_print_data(self, yr: int, start: QDate, end: QDate) -> Tuple[List[str], List[Tuple[str, List[List[str]]]]]:
        months_idx = list(range(start.month(), end.month()+1))
        labels = [MONTHS[i-1] for i in months_idx]
        rows = []
        fleet = list(self.state.get("fleet", []))
        for v in fleet:
            reg = (v.get("Vehicle Registration","") or "").upper()
            if not reg: continue
            per: List[List[str]] = [[] for _ in months_idx]
            for d in recur_within_year(v.get("Next PMI"), PMI_INTERVAL_DAYS, yr):
                if start.month() <= d.month <= end.month():
                    per[d.month - start.month()].append("P")
            for d in recur_within_year(v.get("Next Brake Test"), BRAKE_INTERVAL_DAYS, yr):
                if start.month() <= d.month <= end.month():
                    per[d.month - start.month()].append("B")
            d_m = mark_if_in_year(v.get("MOT Date"), yr)
            d_t = mark_if_in_year(v.get("Tachograph Calibration Due"), yr)
            d_l = mark_if_in_year(v.get("LOLER Expiry"), yr)
            if d_m and start.month() <= d_m.month <= end.month():
                per[d_m.month - start.month()].append("M")
            if d_t and start.month() <= d_t.month <= end.month():
                per[d_t.month - start.month()].append("T")
            if d_l and start.month() <= d_l.month <= end.month():
                per[d_l.month - start.month()].append("L")
            rows.append((reg, per))
        return labels, rows

    def _on_print_clicked(self):
        yr = self.spin_year.value()
        f = self.from_date.date()
        t = self.to_date.date()

        if not f.isValid() or not t.isValid() or f > t:
            QMessageBox.warning(self, "Export planner", "Please select a valid From/To date range.")
            return

        rng_start = QDate(yr, 1, 1) if f.year() < yr else f
        rng_end   = QDate(yr, 12, 31) if t.year() > yr else t
        if rng_start.year() != yr and rng_end.year() != yr:
            QMessageBox.information(self, "Export planner", "Selected range does not intersect the chosen year.")
            return

        labels, rows = self._collect_print_data(yr, rng_start, rng_end)
        if not labels:
            QMessageBox.information(self, "Export planner", "No months to print in the selected range.")
            return

        # Default to OneDrive\Downloads (fallback)
        downloads = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation) or ""
        if not downloads:
            downloads = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or ""
        suggested = f"{downloads}/Planner_{yr}_{f.toString('yyyyMMdd')}_{t.toString('yyyyMMdd')}.pdf"

        pdf_path, _ = QFileDialog.getSaveFileName(self, "Save planner as PDF", suggested, "PDF Files (*.pdf)")
        if not pdf_path: return
        if not pdf_path.lower().endswith(".pdf"):
            pdf_path += ".pdf"

        out_dir = QFileInfo(pdf_path).absolutePath()
        if out_dir and not QDir(out_dir).exists():
            if not QDir().mkpath(out_dir):
                QMessageBox.critical(self, "Export failed", f"Cannot create folder:\n{out_dir}")
                return
        probe = QFile(pdf_path)
        if not probe.open(QIODevice.WriteOnly | QIODevice.Truncate):
            QMessageBox.critical(self, "Export blocked",
                                 "Windows/OneDrive blocked this folder.\nTry saving to Documents or another local folder.")
            return
        probe.close(); QFile.remove(pdf_path)

        writer = QPdfWriter(pdf_path)
        writer.setPageSize(QPageSize(QPageSize.A4))
        writer.setPageOrientation(QPageLayout.Landscape)
        writer.setResolution(300)
        painter = QPainter(writer)

        try:
            dpi = writer.resolution() or 300
            left_m   = self._mm_to_px(12, dpi)
            right_m  = self._mm_to_px(12, dpi)
            top_m    = self._mm_to_px(12, dpi)
            bottom_m = self._mm_to_px(12, dpi)

            page_w = float(writer.width()); page_h = float(writer.height())
            content_x = left_m; content_y = top_m
            content_w = page_w - (left_m + right_m); content_h = page_h - (top_m + bottom_m)

            # Titles
            title_text = "Maintenance Planner - Olleco Southampton"
            dates_text = f"From {f.toString('dd/MM/yyyy')} to {t.toString('dd/MM/yyyy')}"
            title_font = QFont(painter.font()); title_font.setBold(True); title_font.setPointSize(title_font.pointSize()+4)
            dates_font = QFont(painter.font()); dates_font.setPointSize(dates_font.pointSize()+1)
            fm_title = QFontMetrics(title_font); fm_dates = QFontMetrics(dates_font)
            title_h = fm_title.height(); dates_h = fm_dates.height(); gap = self._mm_to_px(2, dpi)

            def draw_titles():
                painter.save(); painter.setFont(title_font)
                painter.drawText(QRectF(content_x, content_y, content_w, title_h), Qt.AlignLeft | Qt.AlignVCenter, title_text)
                painter.restore()
                painter.save(); painter.setFont(dates_font)
                painter.drawText(QRectF(content_x, content_y + title_h + gap, content_w, dates_h), Qt.AlignLeft | Qt.AlignVCenter, dates_text)
                painter.restore()

            titles_block_h = title_h + gap + dates_h
            grid_top = content_y + titles_block_h + self._mm_to_px(4, dpi)
            grid_bottom = content_y + content_h

            # Column widths
            base_font = QFont(painter.font()); base_font.setPointSize(base_font.pointSize()+1)
            fm = QFontMetrics(base_font)
            reg_w = max(fm.horizontalAdvance("REG"), *(fm.horizontalAdvance(r[0]) for r in rows)) + self._mm_to_px(6, dpi)
            reg_w = min(reg_w, content_w*0.25)
            months_n = len(labels)
            col_w = (content_w - reg_w) / months_n

            header_h = fm.height() + self._mm_to_px(6, dpi)

            # Pill baseline (fixed, uniform everywhere; slightly taller for safety)
            pill_font = QFont(base_font); pill_font.setBold(True)
            pill_fm = QFontMetrics(pill_font)
            widest = max(pill_fm.horizontalAdvance(t) for t in ("M","P","B","T","L"))
            pill_w = widest + self._mm_to_px(8, dpi)
            pill_h = pill_fm.height() + self._mm_to_px(8, dpi)
            gap_x  = self._mm_to_px(4, dpi)
            gap_y  = self._mm_to_px(3, dpi)

            def cell_lines(tokens: List[str], avail_w: float) -> List[List[str]]:
                toks = [t for t in tokens if t in ("M","P","B","T","L")]
                if not toks: return []
                one_w = len(toks)*pill_w + (len(toks)-1)*gap_x
                if one_w <= avail_w:
                    return [toks]
                l1: List[str] = []
                used = 0.0
                for tkn in toks:
                    add = pill_w if not l1 else (gap_x + pill_w)
                    if used + add <= avail_w or not l1:
                        l1.append(tkn); used += add
                    else:
                        break
                l2 = toks[len(l1):]
                return [l1, l2]

            def row_needed_height(per_month: List[List[str]]) -> float:
                max_lines = 1
                for toks in per_month:
                    lines = cell_lines(toks, col_w)
                    if len(lines) > max_lines: max_lines = len(lines)
                    if max_lines == 2: break
                return max(max_lines * pill_h + (max_lines-1) * gap_y, fm.height() + self._mm_to_px(8, dpi))

            body_available_h = (grid_bottom - grid_top) - header_h - self._mm_to_px(2, dpi)
            row_heights = [row_needed_height(per) for _, per in rows]

            # Pagination by whole rows
            slices = []
            i = 0
            while i < len(rows):
                used = 0.0
                j = i
                while j < len(rows) and (used + row_heights[j]) <= body_available_h:
                    used += row_heights[j]
                    j += 1
                if j == i:
                    j = i + 1
                slices.append((i, j))
                i = j

            total_pages = len(slices)
            for p_idx, (r0, r1) in enumerate(slices):
                if p_idx > 0: writer.newPage()
                draw_titles()

                # Header band (navy)
                painter.save()
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(HEADER_BG))
                painter.drawRect(QRectF(content_x, grid_top, content_w, header_h))
                painter.restore()

                # Header text
                painter.save()
                painter.setFont(base_font)
                painter.setPen(QPen(HEADER_FG))
                painter.drawText(QRectF(content_x, grid_top, reg_w, header_h), Qt.AlignCenter, "REG")
                for m_i, label in enumerate(labels):
                    cx = content_x + reg_w + m_i*col_w
                    painter.drawText(QRectF(cx, grid_top, col_w, header_h), Qt.AlignCenter, label)
                painter.restore()

                # Separator
                painter.save()
                painter.setPen(QPen(GRID_COLOUR))
                painter.drawLine(int(content_x), int(grid_top + header_h), int(content_x + content_w), int(grid_top + header_h))
                painter.restore()

                # Body rows
                y = grid_top + header_h + self._mm_to_px(2, dpi)
                painter.setFont(base_font)

                for ridx in range(r0, r1):
                    reg, per = rows[ridx]
                    rh = row_heights[ridx]

                    # Horizontal grid line (top of row)
                    painter.setPen(QPen(GRID_COLOUR))
                    painter.drawLine(int(content_x), int(y), int(content_x + content_w), int(y))

                    # REG cell
                    painter.setPen(QPen(Qt.black))
                    painter.drawText(QRectF(content_x + self._mm_to_px(2, dpi), y, reg_w - self._mm_to_px(4, dpi), rh),
                                     Qt.AlignVCenter | Qt.AlignLeft, reg)

                    # Month cells (uniform pills, wrap if needed)
                    painter.setFont(pill_font)
                    for m_i, toks in enumerate(per):
                        cx = content_x + reg_w + m_i*col_w
                        # vertical line
                        painter.setPen(QPen(GRID_COLOUR))
                        painter.drawLine(int(cx), int(y), int(cx), int(y + rh))

                        cell = QRectF(cx, y, col_w, rh)
                        lines = cell_lines(toks, col_w)
                        if not lines:
                            continue
                        total_h = len(lines)*pill_h + (len(lines)-1)*gap_y
                        yy = cell.top() + (cell.height() - total_h)/2.0

                        painter.setRenderHint(QPainter.Antialiasing, True)
                        painter.setRenderHint(QPainter.TextAntialiasing, True)

                        for li, line in enumerate(lines):
                            row_w = len(line)*pill_w + (len(line)-1)*gap_x
                            xx = cell.left() + (cell.width() - row_w)/2.0
                            for i2, tok in enumerate(line):
                                bg = QColor(LETTER_COLOURS.get(tok, "#777"))
                                fg = QColor(LETTER_TEXT_COLOURS.get(tok, "#fff"))
                                rect = QRectF(round(xx + i2*(pill_w+gap_x)), round(yy + li*(pill_h+gap_y)),
                                              round(pill_w), round(pill_h))
                                # pill
                                painter.setPen(Qt.NoPen); painter.setBrush(QBrush(bg))
                                painter.drawRoundedRect(rect, pill_h/2.2, pill_h/2.2)
                                # letter
                                painter.setPen(QPen(fg))
                                painter.drawText(rect, Qt.AlignCenter, tok)

                    # last vertical line at far right
                    painter.setPen(QPen(GRID_COLOUR))
                    painter.drawLine(int(content_x + content_w), int(y), int(content_x + content_w), int(y + rh))

                    y += rh

                # bottom line
                painter.setPen(QPen(GRID_COLOUR))
                painter.drawLine(int(content_x), int(y), int(content_x + content_w), int(y))

                # Footer page number
                painter.save()
                small = QFont(painter.font()); small.setPointSize(small.pointSize()-1)
                painter.setFont(small)
                painter.drawText(QRectF(content_x, content_y + content_h - self._mm_to_px(6, dpi),
                                        content_w, self._mm_to_px(6, dpi)),
                                 Qt.AlignRight | Qt.AlignVCenter, f"Page {p_idx+1}/{total_pages}")
                painter.restore()

        finally:
            painter.end()

        # Verify output
        info = QFileInfo(pdf_path)
        if not info.exists() or info.size() == 0:
            QMessageBox.critical(self, "Export failed",
                                 "The PDF appears to be empty.\nTry saving to Documents or another local folder.")
            return

        # Open
        msg = QMessageBox(self)
        msg.setWindowTitle("Exported")
        msg.setText(f"Planner exported to:\n{pdf_path}")
        open_file_btn = msg.addButton("Open file", QMessageBox.AcceptRole)
        open_folder_btn = msg.addButton("Open folder", QMessageBox.ActionRole)
        msg.addButton("Close", QMessageBox.RejectRole)
        msg.exec()
        if msg.clickedButton() is open_file_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path))
        elif msg.clickedButton() is open_folder_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(info.absolutePath()))

    # ----------
    def refresh(self):
        self.rebuild_table()