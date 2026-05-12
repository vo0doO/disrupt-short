import math, os, json
from fpdf import FPDF
from scoring import COMPETENCY_NAMES, COMPETENCY_KEYS, LEVEL_NAMES

FONT_DIR = "/usr/share/fonts/truetype/dejavu/"

# Colors
C_PRIMARY = (30, 39, 46)       # dark bg
C_ACCENT = (225, 112, 85)      # coral
C_GREEN = (0, 184, 148)        # teal
C_AMBER = (253, 203, 110)      # amber
C_RED = (214, 48, 49)          # red
C_GRAY = (99, 110, 114)        # gray
C_LIGHT = (223, 230, 233)      # light text


class ReportPDF(FPDF):
    def __init__(self):
        super().__init__()
        self.add_font("DejaVu", "", os.path.join(FONT_DIR, "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"))

    def header(self):
        if self.page_no() > 1:
            self.set_y(5)
            self.set_font("DejaVu", "", 8)
            self.set_text_color(*C_GRAY)
            self.cell(0, 6, "DISRUPT SIMULATION — CONFIDENTIAL", 0, 0, "R")
            self.set_draw_color(*C_ACCENT)
            self.set_line_width(0.5)
            self.line(10, 13, 200, 13)
            self.ln(10)

    def footer(self):
        self.set_y(-15)
        self.set_font("DejaVu", "", 8)
        self.set_text_color(*C_GRAY)
        self.cell(0, 10, f"Стр. {self.page_no()}", 0, 0, "C")

    def section_title(self, text):
        self.set_font("DejaVu", "B", 14)
        self.set_text_color(*C_ACCENT)
        self.cell(0, 10, text, 0, 1)
        self.set_draw_color(*C_ACCENT)
        self.set_line_width(0.8)
        self.line(10, self.get_y(), 80, self.get_y())
        self.ln(4)
        self.set_text_color(0, 0, 0)

    def subsection_title(self, text):
        self.set_font("DejaVu", "B", 11)
        self.set_text_color(50, 50, 50)
        self.cell(0, 8, text, 0, 1)
        self.set_text_color(0, 0, 0)

    def body_text(self, text):
        self.set_font("DejaVu", "", 10)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 5.5, text)
        self.ln(2)

    def label_value(self, label, value):
        self.set_font("DejaVu", "B", 10)
        self.set_text_color(*C_GRAY)
        self.cell(55, 6, label, 0, 0)
        self.set_font("DejaVu", "", 10)
        self.set_text_color(0, 0, 0)
        self.multi_cell(0, 6, str(value))


def _score_color(level):
    if level >= 4: return C_GREEN
    if level == 3: return C_AMBER
    return C_RED


def draw_radar(pdf, scores, cx, cy, radius):
    n = len(COMPETENCY_KEYS)
    angle_step = 2 * math.pi / n

    # Grid circles
    pdf.set_draw_color(200, 200, 200)
    pdf.set_line_width(0.2)
    for r_frac in [0.2, 0.4, 0.6, 0.8, 1.0]:
        r = radius * r_frac
        pts = []
        for i in range(n):
            a = -math.pi / 2 + i * angle_step
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        for i in range(n):
            pdf.line(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1])

    # Axes
    pdf.set_draw_color(180, 180, 180)
    for i in range(n):
        a = -math.pi / 2 + i * angle_step
        ex, ey = cx + radius * math.cos(a), cy + radius * math.sin(a)
        pdf.line(cx, cy, ex, ey)

    # Data polygon
    pdf.set_draw_color(*C_ACCENT)
    pdf.set_line_width(1.0)
    data_pts = []
    for i, key in enumerate(COMPETENCY_KEYS):
        val = scores.get(key, {}).get("level", 1) / 5.0
        a = -math.pi / 2 + i * angle_step
        r = radius * val
        data_pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    for i in range(n):
        pdf.line(data_pts[i][0], data_pts[i][1], data_pts[(i + 1) % n][0], data_pts[(i + 1) % n][1])

    # Labels
    pdf.set_font("DejaVu", "", 7)
    pdf.set_text_color(0, 0, 0)
    for i, key in enumerate(COMPETENCY_KEYS):
        a = -math.pi / 2 + i * angle_step
        lx = cx + (radius + 14) * math.cos(a)
        ly = cy + (radius + 14) * math.sin(a)
        name = COMPETENCY_NAMES[key]
        level = scores.get(key, {}).get("level", 1)
        pdf.set_xy(lx - 22, ly - 3)
        pdf.cell(44, 6, f"{name} ({level})", 0, 0, "C")


def draw_decision_heatmap(pdf, actions, start_y):
    """Draw a simple timeline heatmap of decisions by type."""
    pdf.set_y(start_y)
    pdf.subsection_title("Тепловая карта решений")
    
    y = pdf.get_y() + 2
    bar_h = 8
    total_w = 180
    n = len(actions)
    if n == 0:
        return
    
    cell_w = min(total_w / n, 12)
    x_start = 15
    
    type_colors = {
        "disruptive": (225, 112, 85),   # coral
        "adaptive": (253, 203, 110),     # amber
        "conservative": (99, 110, 114),  # gray
        "bureaucratic": (214, 48, 49),   # red
    }
    
    for i, a in enumerate(actions):
        color = type_colors.get(a.get("choice_type", ""), (180, 180, 180))
        pdf.set_fill_color(*color)
        x = x_start + i * cell_w
        pdf.rect(x, y, cell_w - 0.5, bar_h, "F")
    
    # Legend
    pdf.set_y(y + bar_h + 3)
    pdf.set_font("DejaVu", "", 7)
    legend_items = [
        ("Дизруптивный", (225, 112, 85)),
        ("Адаптивный", (253, 203, 110)),
        ("Консервативный", (99, 110, 114)),
        ("Бюрократический", (214, 48, 49)),
    ]
    x = 15
    for label, color in legend_items:
        pdf.set_fill_color(*color)
        pdf.rect(x, pdf.get_y(), 4, 4, "F")
        pdf.set_xy(x + 5, pdf.get_y())
        pdf.cell(30, 5, label, 0, 0)
        x += 40
    pdf.ln(8)


def generate_pdf(report_data: dict, output_path: str):
    pdf = ReportPDF()
    pdf.set_auto_page_break(auto=True, margin=20)

    scores = report_data.get("scores", {})
    profile = report_data.get("block1_profile", {})
    matrix = report_data.get("block2_competency_matrix", {})
    decisions = report_data.get("block3_decision_analysis", {})
    forecast = report_data.get("block4_business_forecast", {})
    dev_plan = report_data.get("block5_development_plan", {})
    justifications = report_data.get("justifications", {})
    actions = report_data.get("actions", [])

    # ═══ TITLE PAGE ═══
    pdf.add_page()
    pdf.ln(40)
    pdf.set_font("DejaVu", "B", 28)
    pdf.set_text_color(*C_ACCENT)
    pdf.cell(0, 15, "DISRUPT", 0, 1, "C")
    pdf.set_font("DejaVu", "", 14)
    pdf.set_text_color(*C_GRAY)
    pdf.cell(0, 8, "Оценка дизрапт-компетенций", 0, 1, "C")
    pdf.ln(15)
    
    pdf.set_font("DejaVu", "B", 18)
    pdf.set_text_color(0, 0, 0)
    name = report_data.get("participant_name", "Участник")
    pdf.cell(0, 12, name, 0, 1, "C")
    
    pdf.set_font("DejaVu", "", 11)
    pdf.set_text_color(*C_GRAY)
    pdf.cell(0, 8, report_data.get("date", ""), 0, 1, "C")
    pdf.ln(15)
    
    # Archetype badge
    archetype = profile.get("archetype_role", report_data.get("archetype", ""))
    if archetype:
        pdf.set_font("DejaVu", "B", 14)
        pdf.set_text_color(*C_ACCENT)
        pdf.cell(0, 10, archetype, 0, 1, "C")
    
    integral = profile.get("integral_score", "")
    if integral:
        pdf.set_font("DejaVu", "", 12)
        pdf.set_text_color(0, 0, 0)
        pdf.cell(0, 8, f"Интегральная оценка: {integral}/5", 0, 1, "C")
    
    pdf.ln(8)
    key_insight = profile.get("key_insight", "")
    if key_insight:
        pdf.set_font("DejaVu", "", 11)
        pdf.set_text_color(80, 80, 80)
        pdf.multi_cell(0, 6, f"«{key_insight}»", 0, "C")

    # ═══ BLOCK 1: PROFILE + RADAR ═══
    pdf.add_page()
    pdf.section_title("1. Профиль компетенций")
    
    summary = profile.get("summary", report_data.get("summary", ""))
    if summary:
        pdf.body_text(summary)
    
    pdf.ln(3)
    draw_radar(pdf, scores, 105, pdf.get_y() + 60, 45)
    pdf.set_y(pdf.get_y() + 130)
    
    # ═══ COMPETENCY TABLE ═══
    pdf.ln(5)
    # Keep the whole table on a single page: header (7mm) + 8 rows × 7mm = 63mm.
    # page bottom = 297 - margin(20) = 277.
    table_height = 7 + len(COMPETENCY_KEYS) * 7
    if pdf.get_y() + table_height > 277:
        pdf.add_page()
    # Table header
    pdf.set_font("DejaVu", "B", 9)
    pdf.set_fill_color(40, 40, 60)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(70, 7, "Компетенция", 1, 0, "C", True)
    pdf.cell(20, 7, "Балл", 1, 0, "C", True)
    pdf.cell(25, 7, "%", 1, 0, "C", True)
    pdf.cell(50, 7, "Уровень", 1, 0, "C", True)
    pdf.cell(25, 7, "Тренд", 1, 1, "C", True)
    # Table rows
    pdf.set_font("DejaVu", "", 9)
    for key in COMPETENCY_KEYS:
        s = scores.get(key, {})
        level = s.get("level", 1)
        pct = s.get("percentage", 0)
        color = _score_color(level)
        trend = "▲" if level >= 4 else ("●" if level == 3 else "▼")
        pdf.set_text_color(0, 0, 0)
        pdf.cell(70, 7, COMPETENCY_NAMES.get(key, key), 1, 0, "L")
        pdf.set_text_color(*color)
        pdf.cell(20, 7, f"{level}/5", 1, 0, "C")
        pdf.cell(25, 7, f"{pct:.0f}%", 1, 0, "C")
        pdf.set_text_color(0, 0, 0)
        pdf.cell(50, 7, LEVEL_NAMES.get(level, ""), 1, 0, "C")
        pdf.set_text_color(*color)
        pdf.cell(25, 7, trend, 1, 1, "C")
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

        # ═══ BLOCK 2: COMPETENCY MATRIX ═══
    pdf.add_page()
    pdf.section_title("2. Матрица компетенций")
    
    for key in COMPETENCY_KEYS:
        m = matrix.get(key, {})
        j = justifications.get(key, "")
        s = scores.get(key, {})
        level = s.get("level", 1)
        
        if pdf.get_y() > 230:
            pdf.add_page()
        
        color = _score_color(level)
        pdf.set_font("DejaVu", "B", 11)
        pdf.set_text_color(*color)
        pdf.cell(0, 7, f"{COMPETENCY_NAMES.get(key, key)} — {level}/5 «{LEVEL_NAMES.get(level, '')}»", 0, 1)
        pdf.set_text_color(0, 0, 0)
        
        if m.get("behavioral_indicators"):
            pdf.set_font("DejaVu", "B", 9)
            pdf.cell(0, 5, "Поведенческие индикаторы:", 0, 1)
            pdf.set_font("DejaVu", "", 9)
            pdf.multi_cell(0, 5, m["behavioral_indicators"])
            pdf.ln(1)
        
        if m.get("strengths"):
            pdf.set_font("DejaVu", "B", 9)
            pdf.set_text_color(*C_GREEN)
            pdf.cell(20, 5, "Сильные:", 0, 0)
            pdf.set_font("DejaVu", "", 9)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(0, 5, m["strengths"])
            pdf.ln(1)
        
        if m.get("barriers"):
            pdf.set_font("DejaVu", "B", 9)
            pdf.set_text_color(*C_RED)
            pdf.cell(20, 5, "Барьеры:", 0, 0)
            pdf.set_font("DejaVu", "", 9)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(0, 5, m["barriers"])
        
        pdf.ln(4)

    # ═══ BLOCK 3: DECISION ANALYSIS ═══
    pdf.add_page()
    pdf.section_title("3. Анализ процесса принятия решений")
    
    if actions:
        draw_decision_heatmap(pdf, actions, pdf.get_y())
    
    if decisions.get("adaptation_speed"):
        pdf.subsection_title("Скорость адаптации")
        pdf.body_text(decisions["adaptation_speed"])
    
    if decisions.get("uncertainty_handling"):
        pdf.subsection_title("Работа с неопределённостью")
        pdf.body_text(decisions["uncertainty_handling"])
    
    if decisions.get("risk_assessment"):
        pdf.subsection_title("Цена ошибки")
        pdf.body_text(decisions["risk_assessment"])

    # ═══ BLOCK 4: BUSINESS FORECAST ═══
    pdf.add_page()
    pdf.section_title("4. Прогноз влияния (12-18 месяцев)")
    
    if forecast.get("company_risks"):
        pdf.subsection_title("Риски для компании")
        pdf.body_text(forecast["company_risks"])
    
    if forecast.get("value_potential"):
        pdf.subsection_title("Потенциал создания ценности")
        pdf.body_text(forecast["value_potential"])

    # ═══ BLOCK 5: DEVELOPMENT PLAN ═══
    pdf.add_page()
    pdf.section_title("5. Индивидуальный план развития")
    
    if dev_plan.get("recommended_experience"):
        pdf.subsection_title("Рекомендованный опыт")
        pdf.body_text(dev_plan["recommended_experience"])
    
    if dev_plan.get("intellectual_diet"):
        pdf.subsection_title("Интеллектуальная диета")
        pdf.body_text(dev_plan["intellectual_diet"])
    
    if dev_plan.get("mentorship"):
        pdf.subsection_title("Менторство")
        pdf.body_text(dev_plan["mentorship"])

    # Save
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    pdf.output(output_path)
    return output_path
