# app/reports_page.py
from __future__ import annotations
from PySide6.QtWidgets import QWidget, QVBoxLayout, QPushButton, QFileDialog, QMessageBox, QListWidget, QLabel, QAbstractItemView
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
import pandas as pd
from .model import to_dmy_str

class ReportsPage(QWidget):
    def __init__(self, state_ref):
        super().__init__()
        self.state = state_ref
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        self.info = QLabel("Select vehicles (Ctrl/Shift for multi) and generate reports.")
        layout.addWidget(self.info)

        self.list = QListWidget()
        # Enable multi-select; change to SingleSelection if you prefer
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        layout.addWidget(self.list)

        btn_info = QPushButton("Generate PDF – Vehicle Info")
        btn_summary = QPushButton("Generate PDF – Summary (Page 101)")
        layout.addWidget(btn_info)
        layout.addWidget(btn_summary)

        btn_info.clicked.connect(self.gen_vehicle_info)
        btn_summary.clicked.connect(self.gen_summary)

        self.reload_regs()  # initial fill

        # Subtle style for readability
        self.setStyleSheet("""
            QListWidget { border: 1px solid #2a4161; }
            QPushButton { background: #0a2c5a; color: white; border: 1px solid #2a4161; padding: 6px 10px; }
            QPushButton:hover { background: #0d3366; }
        """)

    def reload_regs(self):
        """Call this when entering the page, after imports, or after detail saves."""
        self.list.clear()
        regs = sorted([
            (v.get('Vehicle Registration','') or '').upper()
            for v in self.state['fleet'] if v.get('Vehicle Registration')
        ])
        self.list.addItems(regs)

    # ---- Reports ----
    def gen_vehicle_info(self):
        sel = [i.text() for i in self.list.selectedItems()]
        if not sel:
            QMessageBox.warning(self, "Reports", "Select at least one vehicle.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "vehicle_info.pdf", "PDF files (*.pdf)")
        if not path: return

        styles = getSampleStyleSheet()
        style_h = styles['Heading2']
        doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24, title='vehicle_info.pdf')
        story = [Paragraph('Vehicle Info', style_h), Spacer(1, 6)]

        by_reg = { (v.get('Vehicle Registration','') or '').upper(): v for v in self.state['fleet'] }
        for idx, reg in enumerate(sel):
            v = by_reg.get(reg)
            if not v: continue
            rows = [
                ['Registration', reg],
                ['Department', v.get('Department','')],
                ['Model', v.get('Model', v.get('Vehicle Model',''))],
                ['Chassis Number', v.get('Chassis Number', v.get('VIN', v.get('Chassis Number / VIN','')))],
                ['GVW (Kg)', v.get('Gross Vehicle Wight (Kg)', v.get('Gross Vehicle Weight', v.get('GVW','')))],
                ['MOT Date', to_dmy_str(v.get('MOT Date'))],
                ['Last 6 Weekly', to_dmy_str(v.get('Last 6 Weekly'))],
                ['Last Brake Test', to_dmy_str(v.get('Last Brake Test'))],
                ['Next PMI', to_dmy_str(v.get('Next PMI'))],
                ['Next Brake Test', to_dmy_str(v.get('Next Brake Test'))],
                ['LOLER Expiry', to_dmy_str(v.get('LOLER Expiry'))],
                ['Tacho Cal Due', to_dmy_str(v.get('Tachograph Calibration Due'))],
                ['Tyre Front', v.get('Tyre Front','')],
                ['Tyre Rear', v.get('Tyre Rear','')],
            ]
            tbl = Table([['Field','Value']] + rows, colWidths=[120, 380], repeatRows=1)
            tbl.setStyle(TableStyle([
                ('FONT', (0,0), (-1,-1), 'Helvetica'),
                ('FONTSIZE', (0,0), (-1,-1), 9),
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0b2a55')),
                ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
                ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
                ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.HexColor('#0d2a56'), colors.HexColor('#0a1c3a')]),
                ('TEXTCOLOR', (0,1), (-1,-1), colors.whitesmoke),
            ]))
            story.append(tbl); story.append(Spacer(1, 10))
        doc.build(story)
        QMessageBox.information(self, "Reports", "Vehicle Info PDF saved.")

    def gen_summary(self):
        if len(self.state['fleet']) == 0:
            QMessageBox.information(self, "Reports", "No vehicles loaded.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save PDF", "vehicle_summary.pdf", "PDF files (*.pdf)")
        if not path: return

        from reportlab.platypus import Paragraph, Spacer
        doc = SimpleDocTemplate(path, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24, title='vehicle_summary.pdf')
        styles = getSampleStyleSheet()

        data = [['REG','DEPT','MOT DUE','LAST PMI','LAST BRK','NEXT PMI','NEXT BRK','LOLER EXP']]
        for v in self.state['fleet']:
            reg = (v.get('Vehicle Registration','') or '').upper()
            data.append([
                reg,
                v.get('Department',''),
                to_dmy_str(v.get('MOT Date')),
                to_dmy_str(v.get('Last 6 Weekly')),
                to_dmy_str(v.get('Last Brake Test')),
                to_dmy_str(v.get('Next PMI')),
                to_dmy_str(v.get('Next Brake Test')),
                to_dmy_str(v.get('LOLER Expiry')),
            ])

        from reportlab.platypus import Table, TableStyle
        tbl = Table(data, colWidths=[70,80,70,70,70,70,70,80], repeatRows=1)
        tbl.setStyle(TableStyle([
            ('FONT', (0,0), (-1,-1), 'Helvetica'),
            ('FONTSIZE', (0,0), (-1,-1), 9),
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#0b2a55')),
            ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke),
            ('GRID', (0,0), (-1,-1), 0.25, colors.grey),
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.HexColor('#0d2a56'), colors.HexColor('#0a1c3a')]),
            ('TEXTCOLOR', (0,1), (-1,-1), colors.whitesmoke),
        ]))
        story = [Paragraph('Vehicle Summary (Page 101)', styles['Heading2']), Spacer(1, 6), tbl]
        doc.build(story)
        QMessageBox.information(self, "Reports", "Summary PDF saved.")