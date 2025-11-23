"""
Report Generator - Export expense data to PDF, Excel, and JSON
"""

import json
import os
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

def format_currency(amount):
    """Format amount with currency symbol, using Rs for better PDF compatibility"""
    # Using Rs instead of ₹ symbol for better font compatibility in PDF
    # Many PDF fonts don't properly support the rupee symbol
    try:
        return f"Rs {amount:,.2f}"
    except:
        return f"Rs {amount:.2f}"

class ReportGenerator:
    def __init__(self):
        self.export_dir = 'exports'
        os.makedirs(self.export_dir, exist_ok=True)
    
    def export_pdf(self, expenses, username):
        """Export expenses to PDF with enhanced styling"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'expenses_{timestamp}.pdf'
        filepath = os.path.join(self.export_dir, filename)
        
        doc = SimpleDocTemplate(filepath, pagesize=A4, 
                               rightMargin=72, leftMargin=72,
                               topMargin=72, bottomMargin=72)
        story = []
        styles = getSampleStyleSheet()
        
        # Modern color palette
        primary_blue = colors.HexColor('#2563eb')
        dark_blue = colors.HexColor('#1e40af')
        light_gray = colors.HexColor('#f1f5f9')
        medium_gray = colors.HexColor('#e2e8f0')
        dark_gray = colors.HexColor('#475569')
        white = colors.white
        black = colors.black
        
        # Header with gradient effect (simulated with styled title)
        header_style = ParagraphStyle(
            'ModernHeader',
            parent=styles['Heading1'],
            fontSize=28,
            textColor=primary_blue,
            spaceAfter=10,
            alignment=1,  # Center
            fontName='Helvetica-Bold'
        )
        
        subtitle_style = ParagraphStyle(
            'Subtitle',
            parent=styles['Normal'],
            fontSize=12,
            textColor=dark_gray,
            spaceAfter=30,
            alignment=1,  # Center
            fontName='Helvetica'
        )
        
        story.append(Spacer(1, 0.3*inch))
        story.append(Paragraph("ExpensiaAI", header_style))
        story.append(Paragraph(f"Expense Report for {username}", subtitle_style))
        story.append(Spacer(1, 0.3*inch))
        
        # Enhanced Summary Section with styled boxes
        total = sum(exp.get('amount', 0) for exp in expenses)
        num_transactions = len(expenses)
        
        # Calculate category breakdown
        category_totals = {}
        for exp in expenses:
            cat = exp.get('category', 'Other')
            category_totals[cat] = category_totals.get(cat, 0) + exp.get('amount', 0)
        
        top_category = max(category_totals.items(), key=lambda x: x[1])[0] if category_totals else 'N/A'
        top_category_amount = category_totals.get(top_category, 0)
        
        # Summary table with modern styling - using Paragraphs for text wrapping
        summary_data = [
            [Paragraph('<b>Summary Statistics</b>', styles['Normal']), ''],
            [
                Paragraph('<b>Total Expenses</b>', styles['Normal']),
                Paragraph(format_currency(total), ParagraphStyle('ValueStyle', parent=styles['Normal'], textColor=primary_blue))
            ],
            [
                Paragraph('<b>Number of Transactions</b>', styles['Normal']),
                Paragraph(str(num_transactions), styles['Normal'])
            ],
            [
                Paragraph('<b>Top Category</b>', styles['Normal']),
                Paragraph(f'{top_category}<br/>{format_currency(top_category_amount)}', 
                         ParagraphStyle('ValueStyle', parent=styles['Normal'], textColor=primary_blue))
            ],
            [
                Paragraph('<b>Average per Transaction</b>', styles['Normal']),
                Paragraph(format_currency(total/num_transactions) if num_transactions > 0 else format_currency(0),
                         ParagraphStyle('ValueStyle', parent=styles['Normal'], textColor=primary_blue))
            ]
        ]
        
        summary_table = Table(summary_data, colWidths=[3*inch, 2.5*inch])
        summary_table.setStyle(TableStyle([
            # Header row
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2563eb')),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 14),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('TOPPADDING', (0, 0), (-1, 0), 12),
            # Data rows
            ('FONTSIZE', (0, 1), (-1, -1), 10),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, light_gray]),
            ('TOPPADDING', (0, 1), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
            # Borders
            ('BOX', (0, 0), (-1, -1), 1, primary_blue),
            ('INNERGRID', (0, 0), (-1, -1), 0.5, medium_gray),
            # Text wrapping
            ('WORDWRAP', (0, 0), (-1, -1), True),
        ]))
        
        story.append(summary_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Enhanced Transaction Table with text wrapping
        # Create styles for table cells
        normal_style = ParagraphStyle(
            'TableNormal',
            parent=styles['Normal'],
            fontSize=10,
            textColor=black,
            wordWrap='CJK'  # Enable word wrapping
        )
        
        amount_style = ParagraphStyle(
            'TableAmount',
            parent=styles['Normal'],
            fontSize=10,
            textColor=primary_blue,
            fontName='Helvetica-Bold',
            alignment=2,  # Right align
            wordWrap='CJK'
        )
        
        header_style = ParagraphStyle(
            'TableHeader',
            parent=styles['Normal'],
            fontSize=12,
            textColor=white,
            fontName='Helvetica-Bold',
            wordWrap='CJK'
        )
        
        category_style = ParagraphStyle(
            'TableCategory',
            parent=styles['Normal'],
            fontSize=10,
            textColor=dark_gray,
            wordWrap='CJK'
        )
        
        table_data = [
            [
                Paragraph('Date', header_style),
                Paragraph('Merchant', header_style),
                Paragraph('Category', header_style),
                Paragraph('Amount', header_style)
            ]
        ]
        
        for exp in expenses:
            table_data.append([
                Paragraph(exp.get('date', 'N/A'), normal_style),
                Paragraph(exp.get('merchant', 'N/A'), normal_style),
                Paragraph(exp.get('category', 'Other'), category_style),
                Paragraph(format_currency(exp.get('amount', 0)), amount_style)
            ])
        
        # Create table with enhanced styling and adjusted column widths
        table = Table(table_data, colWidths=[1.3*inch, 2.3*inch, 1.7*inch, 1.3*inch])
        table.setStyle(TableStyle([
            # Header row with gradient-like effect
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
            ('ALIGN', (0, 0), (2, 0), 'LEFT'),
            ('ALIGN', (3, 0), (3, 0), 'RIGHT'),
            ('ALIGN', (3, 1), (3, -1), 'RIGHT'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 14),
            ('TOPPADDING', (0, 0), (-1, 0), 14),
            ('LEFTPADDING', (0, 0), (-1, 0), 10),
            ('RIGHTPADDING', (0, 0), (-1, 0), 10),
            # Alternating row backgrounds
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [white, light_gray]),
            ('TOPPADDING', (0, 1), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 9),
            ('LEFTPADDING', (0, 1), (-1, -1), 10),
            ('RIGHTPADDING', (0, 1), (-1, -1), 10),
            # Grid and borders
            ('BOX', (0, 0), (-1, -1), 1.5, primary_blue),
            ('LINEBELOW', (0, 0), (-1, 0), 2, white),
            ('INNERGRID', (0, 1), (-1, -1), 0.5, medium_gray),
            # Text wrapping for all cells
            ('WORDWRAP', (0, 0), (-1, -1), True),
        ]))
        
        story.append(table)
        story.append(Spacer(1, 0.4*inch))
        
        # Enhanced Footer with branding
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=9,
            textColor=dark_gray,
            alignment=1,  # Center
            fontName='Helvetica-Oblique',
            spaceBefore=20
        )
        
        generated_time = datetime.now().strftime('%Y-%m-%d at %H:%M:%S')
        footer_text = f"Generated by ExpensiaAI on {generated_time} | Report ID: {timestamp}"
        story.append(Paragraph(footer_text, footer_style))
        
        story.append(Spacer(1, 0.2*inch))
        
        # Small disclaimer/branding
        brand_style = ParagraphStyle(
            'Brand',
            parent=styles['Normal'],
            fontSize=8,
            textColor=medium_gray,
            alignment=1,
            fontName='Helvetica'
        )
        story.append(Paragraph("Smart Bill Intelligence & Expense Management", brand_style))
        
        doc.build(story)
        return filepath
    
    def export_excel(self, expenses, username):
        """Export expenses to Excel"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'expenses_{timestamp}.xlsx'
        filepath = os.path.join(self.export_dir, filename)
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Expenses"
        
        # Headers
        headers = ['Date', 'Merchant', 'Category', 'Amount', 'Notes']
        ws.append(headers)
        
        # Style headers
        header_fill = PatternFill(start_color="1e40af", end_color="1e40af", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center')
        
        # Add data rows
        row_idx = 2  # Start from row 2 (row 1 is header)
        for exp in expenses:
            ws.append([
                exp.get('date', ''),
                exp.get('merchant', ''),
                exp.get('category', ''),
                exp.get('amount', 0),
                exp.get('notes', '')
            ])
            # Format amount column (column D) as number
            amount_cell = ws[f'D{row_idx}']
            amount_cell.number_format = '#,##0.00'  # Format with commas and 2 decimals
            row_idx += 1
        
        # Calculate the last data row number (header is row 1, data starts at row 2)
        # If we have 5 expenses: rows 2-6, so last_data_row = 6
        last_data_row = len(expenses) + 1
        
        # Add empty row for spacing
        ws.append([])
        
        # Add total row with formula
        # Column D is the Amount column (index 3, but 0-indexed in list, so it's column D = 4th column)
        total_formula = f"=SUM(D2:D{last_data_row})"
        ws.append(['Total:', '', '', total_formula, ''])
        
        # Style the total row - get the last row that was just added
        total_row_num = ws.max_row
        
        # Style "Total:" label (column A)
        total_label_cell = ws[f'A{total_row_num}']
        total_label_cell.font = Font(bold=True, size=11)
        total_label_cell.alignment = Alignment(horizontal='right', vertical='center')
        
        # Style total amount cell (column D) with formula
        total_amount_cell = ws[f'D{total_row_num}']
        
        # Set the formula (this ensures it's recognized as a formula, not text)
        total_amount_cell.value = total_formula
        
        # Apply formatting
        total_amount_cell.font = Font(bold=True, size=11, color="1e40af")
        total_amount_cell.fill = PatternFill(start_color="E3F2FD", end_color="E3F2FD", fill_type="solid")
        total_amount_cell.alignment = Alignment(horizontal='right', vertical='center')
        total_amount_cell.number_format = '#,##0.00'  # Format as number with commas and 2 decimals
        
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        wb.save(filepath)
        return filepath
    
    def export_json(self, expenses, username):
        """Export expenses to JSON"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'expenses_{timestamp}.json'
        filepath = os.path.join(self.export_dir, filename)
        
        data = {
            'username': username,
            'export_date': datetime.now().isoformat(),
            'total_expenses': sum(exp.get('amount', 0) for exp in expenses),
            'count': len(expenses),
            'expenses': expenses
        }
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, default=str)
        
        return filepath

