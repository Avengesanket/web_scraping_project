# pdf_generator.py
from fpdf import FPDF
import os
import math

class PDF(FPDF):
    def header(self):
        self.set_font('Arial', 'B', 14)
        self.cell(0, 10, 'eCourts Cause List', 0, 1, 'C')
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Page {self.page_no()}', 0, 0, 'C')

def _estimate_multiline_height(pdf, text, col_width, line_height):
    if text is None:
        return line_height
    if not isinstance(text, str):
        text = str(text)
    usable_width = max(col_width - 1.5, 1.0)
    lines = 0
    for para in text.splitlines() if text else ['']:
        para = para.strip()
        if para == '':
            lines += 1
            continue
        w = pdf.get_string_width(para)
        if w <= usable_width:
            lines += 1
        else:
            lines += math.ceil(w / usable_width)
    return max(1, lines) * line_height

def save_as_pdf(case_data, filename, court_info):
    pdf = PDF(orientation='L', unit='mm', format='A4')
    pdf.set_auto_page_break(False)
    pdf.add_page()

    dirname = os.path.dirname(filename)
    if dirname:
        os.makedirs(dirname, exist_ok=True)

    pdf.set_font('Arial', 'B', 12)
    pdf.cell(0, 6, f"Court Complex: {court_info.get('court','')}", ln=1, align='L')
    pdf.set_font('Arial', '', 11)
    pdf.cell(0, 6, f"Location: {court_info.get('district','')}, {court_info.get('state','')}", ln=1, align='L')
    pdf.cell(0, 6, f"Date: {court_info.get('date','')} ({court_info.get('case_type','').title()} Cases)", ln=1, align='L')
    pdf.ln(4)

    if not case_data:
        pdf.ln(20)
        pdf.set_font('Arial', 'B', 16)
        pdf.cell(0, 10, "No Records Found", border=0, ln=1, align='C')
        pdf.set_font('Arial', '', 12)
        pdf.cell(0, 10, "A cause list was not published for the selected date and criteria.", border=0, ln=1, align='C')
    else:
        left_margin = pdf.l_margin
        right_margin = pdf.r_margin
        avail_width = pdf.w - left_margin - right_margin
        proportions = {'Sr No': 0.06, 'Cases': 0.46, 'Party Name': 0.30, 'Advocate': 0.18}
        col_widths = {}
        used = 0
        keys = list(proportions.keys())
        for i, k in enumerate(keys):
            if i < len(keys) - 1:
                w = round(avail_width * proportions[k], 2)
                col_widths[k] = w
                used += w
            else:
                col_widths[k] = round(avail_width - used, 2)

        def draw_table_header():
            pdf.set_font('Arial', 'B', 10)
            pdf.set_fill_color(230, 230, 230)
            y = pdf.get_y(); x = pdf.get_x()
            pdf.set_xy(x, y)
            pdf.cell(col_widths['Sr No'], 9, 'Sr No', border=1, align='C', fill=True)
            pdf.cell(col_widths['Cases'], 9, 'Cases', border=1, align='C', fill=True)
            pdf.cell(col_widths['Party Name'], 9, 'Party Name', border=1, align='C', fill=True)
            pdf.cell(col_widths['Advocate'], 9, 'Advocate', border=1, ln=1, align='C', fill=True)
            pdf.set_font('Arial', '', 9)

        draw_table_header()
        line_height = 4.6
        current_category = None

        for idx, case in enumerate(case_data, start=1):
            category = (case.get('Category') or '').strip()
            if category and category != current_category:
                current_category = category
                y_now = pdf.get_y(); remaining_h = pdf.h - pdf.b_margin - y_now
                cat_row_h = 8
                if remaining_h < cat_row_h + 10:
                    pdf.add_page(); draw_table_header()
                pdf.set_font('Arial', 'B', 10)
                pdf.cell(sum(col_widths.values()), cat_row_h, current_category, border=1, ln=1, align='C')
                pdf.set_font('Arial', '', 9)

            sr = case.get('Sr No') or str(idx)
            cases_text = case.get('Cases') or case.get('RowText') or ''
            party = case.get('Party Name') or ''
            advocate = case.get('Advocate') or ''
            sr, cases_text, party, advocate = str(sr), str(cases_text), str(party), str(advocate)

            h1 = _estimate_multiline_height(pdf, sr, col_widths['Sr No'], line_height)
            h2 = _estimate_multiline_height(pdf, cases_text, col_widths['Cases'], line_height)
            h3 = _estimate_multiline_height(pdf, party, col_widths['Party Name'], line_height)
            h4 = _estimate_multiline_height(pdf, advocate, col_widths['Advocate'], line_height)
            row_h = max(h1, h2, h3, h4, line_height)

            y_now = pdf.get_y(); remaining_h = pdf.h - pdf.b_margin - y_now
            if remaining_h < row_h + 6:
                pdf.add_page(); draw_table_header()

            x_start = pdf.get_x(); y_start = pdf.get_y()
            pdf.multi_cell(col_widths['Sr No'], line_height, sr, border=0, align='C')
            pdf.set_xy(x_start + col_widths['Sr No'], y_start)
            pdf.multi_cell(col_widths['Cases'], line_height, cases_text, border=0, align='L')
            pdf.set_xy(x_start + col_widths['Sr No'] + col_widths['Cases'], y_start)
            pdf.multi_cell(col_widths['Party Name'], line_height, party, border=0, align='L')
            pdf.set_xy(x_start + col_widths['Sr No'] + col_widths['Cases'] + col_widths['Party Name'], y_start)
            pdf.multi_cell(col_widths['Advocate'], line_height, advocate, border=0, align='L')

            y_after_cases = pdf.get_y()
            y_after_party = pdf.get_y()
            y_after_adv = pdf.get_y()
            max_y = max(y_after_cases, y_after_party, y_after_adv, y_start + row_h)
            pdf.set_xy(x_start, y_start)
            pdf.rect(x_start, y_start, sum(col_widths.values()), max_y - y_start)
            x1 = x_start + col_widths['Sr No']; x2 = x1 + col_widths['Cases']; x3 = x2 + col_widths['Party Name']
            pdf.line(x1, y_start, x1, max_y); pdf.line(x2, y_start, x2, max_y); pdf.line(x3, y_start, x3, max_y)
            pdf.set_xy(x_start, max_y + 0.2)

    try:
        pdf.output(filename)
        print(f"Successfully generated PDF: {filename}")
    except Exception as e:
        print("Error saving PDF:", e)
