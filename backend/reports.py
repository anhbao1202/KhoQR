import io
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Spacer
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.styles import ParagraphStyle
from backend.qr_utils import get_font

def spreadsheet(title,headers,rows):
    wb=Workbook();ws=wb.active;ws.title='Bao cao'
    ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=len(headers))
    head=ws.cell(1,1,title);head.font=Font(size=16,bold=True,color='FFFFFF')
    head.fill=PatternFill('solid',fgColor='173E6C');head.alignment=Alignment(horizontal='center')
    ws.row_dimensions[1].height=32
    ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=len(headers))
    ws.cell(2,1,'Thời điểm xuất: '+datetime.now().strftime('%d/%m/%Y %H:%M'))
    for j,name in enumerate(headers,1):
        cell=ws.cell(4,j,name);cell.font=Font(bold=True,color='FFFFFF')
        cell.fill=PatternFill('solid',fgColor='2672B9');cell.alignment=Alignment(horizontal='center')
    for i,vals in enumerate(rows,5):
        for j,value in enumerate(vals,1):
            cell=ws.cell(i,j,value)
            if cell.data_type=="f": cell.data_type="s"
            cell.alignment=Alignment(vertical='center')
            if i%2==0:cell.fill=PatternFill('solid',fgColor='F1F7FD')
    for j,name in enumerate(headers,1):
        max_width=max([len(str(name))]+[len(str(r[j-1] if r[j-1] is not None else '')) for r in rows])
        ws.column_dimensions[get_column_letter(j)].width=min(50,max(14,max_width+4))
    ws.freeze_panes='A5';ws.auto_filter.ref=f'A4:{get_column_letter(len(headers))}{max(5,4+len(rows))}'
    output=io.BytesIO();wb.save(output);return output.getvalue()

def printable_pdf(title,headers,rows):
    out=io.BytesIO();font=get_font();doc=SimpleDocTemplate(out,pagesize=landscape(A4),
        leftMargin=22,rightMargin=22,topMargin=25,bottomMargin=25)
    title_style=ParagraphStyle('title',fontName=font,fontSize=15,leading=20,spaceAfter=10,textColor=colors.HexColor('#173E6C'))
    cell_style=ParagraphStyle('cell',fontName=font,fontSize=7,leading=10)
    import html
    data=[[Paragraph(html.escape(str(x)),cell_style) for x in headers]]
    for row in rows:
        data.append([Paragraph(html.escape(str('' if x is None else x)),cell_style) for x in row])
    max_width=landscape(A4)[0]-44
    table=Table(data,colWidths=[max_width/len(headers)]*len(headers),repeatRows=1,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2672B9')),
       ('TEXTCOLOR',(0,0),(-1,0),colors.whitesmoke),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F7FD')]),
       ('GRID',(0,0),(-1,-1),.25,colors.HexColor('#D3DFE9')),('VALIGN',(0,0),(-1,-1),'TOP'),
       ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5)]))
    doc.build([Paragraph(html.escape(title),title_style),Spacer(1,8),table]);return out.getvalue()
