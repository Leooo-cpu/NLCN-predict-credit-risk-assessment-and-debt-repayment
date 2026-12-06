from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from io import BytesIO
import os
from pathlib import Path
from xml.sax.saxutils import escape

import xlsxwriter
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.core.exceptions import AppError

FEATURE_LABELS = {
    "AMT_CREDIT": "Số tiền vay",
    "AMT_ANNUITY": "Số tiền trả theo kỳ",
    "DAYS_BIRTH": "Số ngày tuổi",
    "DAYS_EMPLOYED": "Thời gian đã làm việc (ngày)",
    "NAME_CONTRACT_TYPE": "Loại hợp đồng",
    "OCCUPATION_TYPE": "Nghề nghiệp",
}
FEATURE_UNITS = {
    "AMT_CREDIT": "Thang đo gốc Home Credit",
    "AMT_ANNUITY": "Thang đo gốc Home Credit",
    "DAYS_BIRTH": "Ngày tuổi khi nộp hồ sơ",
    "DAYS_EMPLOYED": "Ngày làm việc khi nộp hồ sơ",
    "NAME_CONTRACT_TYPE": "Danh mục Home Credit",
    "OCCUPATION_TYPE": "Danh mục Home Credit",
}
ALGORITHMS = {"XGBoost": "XGBoost", "RandomForest": "Random Forest", "LogisticRegression": "Logistic Regression"}
CONTRACTS = {"Cash loans": "Vay tiền mặt", "Revolving loans": "Vay theo hạn mức quay vòng"}
CASE_SOURCES = {"excel_import": "Nhập từ Excel/CSV", "user_supplied": "Hồ sơ nhập trực tiếp"}
LIMITATION = (
    "Kết quả hỗ trợ đánh giá tín dụng. Xác suất ước lượng sự kiện TARGET=1 theo định nghĩa Home Credit. "
    "Kết quả không thay thế quyết định cấp tín dụng hoặc bảo đảm khoản vay được trả đầy đủ."
)
AMOUNT_NOTE = "Số tiền theo thang đo gốc Home Credit. Nguồn dữ liệu chưa công bố loại tiền tệ."
ZONE = timezone(timedelta(hours=7))
INK = colors.HexColor("#17324D")
TEAL = colors.HexColor("#0B766C")
ROSE = colors.HexColor("#AA304C")


def report_time(value):
    return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(ZONE)


def case_code(case):
    return str(case.external_code or case.source_application_id or case.id)


def classification(prediction):
    return "Lớp 1 · Gặp khó khăn thanh toán" if prediction.predicted_payment_difficulty else "Lớp 0 · Thuộc nhóm còn lại"


def feature_value(inputs, field):
    value = inputs.get(field)
    if value in (None, "XNA", "Unknown") or (field == "DAYS_EMPLOYED" and value == 365243):
        return "Không rõ"
    if value == "XAP":
        return "Không áp dụng"
    if field in ("DAYS_BIRTH", "DAYS_EMPLOYED"):
        if type(value) is not int or value > 0 or (value == 0 and field == "DAYS_BIRTH"):
            return "Giá trị đã lưu không hợp lệ"
        return -value
    return CONTRACTS.get(value, value) if field == "NAME_CONTRACT_TYPE" else value


def percent(value):
    return f"{float(value) * 100:.4f}%".replace(".", ",")


@lru_cache(maxsize=1)
def _fonts():
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    linux = Path("/usr/share/fonts/truetype/dejavu")
    for regular, bold in [(linux / "DejaVuSans.ttf", linux / "DejaVuSans-Bold.ttf"),
                          (windows / "arial.ttf", windows / "arialbd.ttf")]:
        if regular.is_file() and bold.is_file():
            pdfmetrics.registerFont(TTFont("CreditReport", str(regular)))
            pdfmetrics.registerFont(TTFont("CreditReportBold", str(bold)))
            return
    raise AppError("Chưa có phông chữ Unicode hỗ trợ báo cáo PDF. Vui lòng liên hệ quản trị viên.", 503)


def _chart(explanation):
    entries = sorted(explanation["contributions"], key=lambda entry: abs(entry["value"]), reverse=True)
    width = 490
    height = 18 + len(entries) * 21
    chart = Drawing(width, height)
    center = 348
    chart.add(Line(center, 4, center, height - 5, strokeColor=colors.HexColor("#B6C6D4")))
    scale = max((abs(entry["value"]) for entry in entries), default=0) or 1
    for index, entry in enumerate(entries):
        field, value = entry["feature"], entry["value"]
        y = height - 17 - index * 21
        extent = 66 * abs(value) / scale
        color = ROSE if value > 0 else TEAL
        chart.add(String(0, y, FEATURE_LABELS.get(field, field), fontName="CreditReport", fontSize=8, fillColor=INK))
        if extent:
            chart.add(Rect(center if value > 0 else center - extent, y - 1, extent, 9, strokeColor=None, fillColor=color))
        chart.add(String(425, y, f"{value * 100:+.3f}".replace(".", ","), fontName="CreditReportBold", fontSize=8, fillColor=color))
    return chart


def create_pdf(prediction, case, author):
    _fonts()
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4, leftMargin=43, rightMargin=43,
                                 topMargin=40, bottomMargin=47, title="Báo cáo đánh giá rủi ro tín dụng")
    body = ParagraphStyle("Report", fontName="CreditReport", fontSize=9, leading=14, textColor=INK)
    section = ParagraphStyle("Section", parent=body, fontName="CreditReportBold", fontSize=12, leading=17, spaceBefore=12, spaceAfter=6, keepWithNext=True)
    title = ParagraphStyle("Title", parent=section, fontSize=21, leading=26, spaceBefore=0)

    def para(value, style=body):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)

    def table(rows, widths):
        data = [[para(cell) for cell in row] for row in rows]
        result = LongTable(data, colWidths=widths, hAlign="LEFT", repeatRows=1)
        result.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DFEBF4")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7E3EC")),
        ]))
        return result

    probability = prediction.payment_difficulty_probability
    rows = [
        ("Thông tin", "Giá trị đã lưu"),
        ("Mã và tên hồ sơ", f"{case_code(case)} · {case.display_name}"),
        ("Lượt đánh giá / phiên bản đầu vào", f"#{prediction.id} / {prediction.input_revision}"),
        ("Xác suất gặp khó khăn thanh toán", percent(probability)),
        ("Kết quả phân loại", classification(prediction)),
        ("Ngưỡng phân loại", percent(prediction.classification_threshold)),
        ("Mô hình", f"{ALGORITHMS.get(prediction.algorithm, prediction.algorithm)} · {prediction.model_version}"),
        ("Thời gian đánh giá", report_time(prediction.created_at).strftime("%d/%m/%Y %H:%M:%S (UTC+07:00)")),
        ("Người thực hiện", author or "Không có thông tin"),
        ("Nguồn hồ sơ", CASE_SOURCES.get(case.source, case.source)),
        ("Nguồn huấn luyện", prediction.data_source),
    ]
    story = [para("Báo cáo đánh giá rủi ro tín dụng", title), Spacer(1, 8),
             table(rows, [180, 323]), para("Đầu vào đã dùng khi đánh giá", section)]
    inputs = prediction.inputs_snapshot
    story.append(table(
        [("Trường dữ liệu", "Giá trị", "Đơn vị")]
        + [(label, feature_value(inputs, field), FEATURE_UNITS[field]) for field, label in FEATURE_LABELS.items()],
        [253, 120, 130],
    ))
    story.extend([Spacer(1, 6), para(AMOUNT_NOTE)])
    explanation = prediction.response_json.get("explanation")
    if explanation and explanation.get("status") == "available" and explanation.get("output") == "payment_difficulty_probability":
        story.append(KeepTogether([
            para("Giải thích SHAP", section),
            para(f"Xác suất tham chiếu {percent(explanation['baseline_probability'])} từ {explanation['background_size']} dòng Training. "
                 "Đóng góp tính bằng điểm phần trăm. Giá trị dương làm tăng xác suất dự đoán và giá trị âm làm giảm xác suất dự đoán."),
            _chart(explanation),
            para("Giải thích mô tả hành vi của mô hình và không xác lập quan hệ nhân quả."),
        ]))
    else:
        story.extend([para("Giải thích SHAP", section), para("Lượt đánh giá này chưa lưu giải thích SHAP trên thang xác suất.")])
    story.extend([Spacer(1, 8), para(LIMITATION)])

    def footer(canvas, doc):
        canvas.setFont("CreditReport", 8)
        canvas.setFillColor(INK)
        canvas.drawRightString(A4[0] - 43, 28, f"Trang {doc.page}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


HEADERS = [
    "Mã hồ sơ", "Tên hồ sơ", "Mã dự đoán", "Phiên bản đầu vào", "Thời gian đánh giá (UTC+07:00)",
    "Người thực hiện", "Xác suất gặp khó khăn thanh toán", "Kết quả phân loại", "Ngưỡng phân loại",
    "Tên mô hình", "Phiên bản mô hình", "Nguồn hồ sơ", "Nguồn huấn luyện", *FEATURE_LABELS.values(),
]


def _excel_values(prediction, case, author):
    return [
        case_code(case), case.display_name, prediction.id, prediction.input_revision,
        report_time(prediction.created_at).replace(tzinfo=None), author or "Không có thông tin",
        prediction.payment_difficulty_probability, classification(prediction), prediction.classification_threshold,
        ALGORITHMS.get(prediction.algorithm, prediction.algorithm), prediction.model_version,
        CASE_SOURCES.get(case.source, case.source), prediction.data_source,
        *(feature_value(prediction.inputs_snapshot, field) for field in FEATURE_LABELS),
    ]


def create_excel(output, rows):
    count = 0
    max_rows = 1_048_575
    with xlsxwriter.Workbook(output, {"constant_memory": True, "strings_to_formulas": False, "strings_to_urls": False}) as workbook:
        header = workbook.add_format({"bold": True, "bg_color": "#17324D", "font_color": "#FFFFFF", "text_wrap": True, "valign": "vcenter"})
        text_style = workbook.add_format({"text_wrap": True, "valign": "top"})
        date_style = workbook.add_format({"num_format": "dd/mm/yyyy hh:mm:ss"})
        percent_style = workbook.add_format({"num_format": "0.0000%"})
        amount_style = workbook.add_format({"num_format": "#,##0.00"})

        def start_sheet(number):
            sheet = workbook.add_worksheet(f"Kết quả {number}")
            sheet.set_row(0, 32)
            sheet.write_row(0, 0, HEADERS, header)
            sheet.freeze_panes(1, 2)
            return sheet, [len(name) + 3 for name in HEADERS]

        def finish_sheet(sheet, widths, row):
            for col, width in enumerate(widths):
                sheet.set_column(col, col, min(max(width, 12), 48))
            sheet.autofilter(0, 0, row, len(HEADERS) - 1)

        sheet, widths = start_sheet(1)
        offset = 0
        for prediction, case, author in rows:
            if offset == max_rows:
                finish_sheet(sheet, widths, offset)
                sheet, widths = start_sheet(count // max_rows + 1)
                offset = 0
            count += 1
            offset += 1
            for col, value in enumerate(_excel_values(prediction, case, author)):
                widths[col] = max(widths[col], len(str(value)) + 2)
                if isinstance(value, str):
                    sheet.write_string(offset, col, value, text_style)
                elif isinstance(value, datetime):
                    sheet.write_datetime(offset, col, value, date_style)
                elif isinstance(value, Decimal):
                    sheet.write_number(offset, col, value, percent_style)
                else:
                    sheet.write_number(offset, col, value, amount_style if col in (13, 14) else None)
        finish_sheet(sheet, widths, offset)
        notes = workbook.add_worksheet("Đơn vị và giới hạn")
        notes.set_column(0, 0, 96)
        for index, note in enumerate((AMOUNT_NOTE, "Tuổi và thời gian làm việc tính theo số ngày tại thời điểm nộp hồ sơ.", LIMITATION)):
            notes.set_row(index, 32)
            notes.write_string(index, 0, note, text_style)
    return count
