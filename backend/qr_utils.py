"""Generate durable, IP-independent QR payloads and printable labels."""
import io
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path

def payload(kind,code):
    if kind not in ('P','K','L'): raise ValueError('QR kind must be P, K or L')
    return f'KHOQR:{kind}:{code}'

def png_data(value):
    qr=qrcode.QRCode(version=None,error_correction=qrcode.constants.ERROR_CORRECT_M,
       box_size=12,border=4)
    qr.add_data(value);qr.make(fit=True)
    image=qr.make_image(fill_color='black',back_color='white').convert('RGB')
    buf=io.BytesIO();image.save(buf,format='PNG');return buf.getvalue()

def get_font():
    for path in ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                 'C:/Windows/Fonts/arial.ttf','C:/Windows/Fonts/tahoma.ttf']:
        if Path(path).exists():
            if 'KhoQRFont' not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont('KhoQRFont',path))
            return 'KhoQRFont'
    return 'Helvetica'

def labels_pdf(labels,compact=False,brand=False):
    """labels is [(qr_payload, display_code, name),...]; six 88x80 mm labels per A4."""
    out=io.BytesIO(); c=canvas.Canvas(out,pagesize=A4)
    w,h=A4; cols,rows=(3,4) if compact else (2,3); margin=24
    cell_w=(w-2*margin)/cols;cell_h=(h-2*margin)/rows
    font=get_font()
    for i,(value,code,name) in enumerate(labels):
        if i and i%(cols*rows)==0:c.showPage()
        col=i%cols; row=(i//cols)%rows
        x=margin+col*cell_w; y=h-margin-(row+1)*cell_h
        c.setStrokeColorRGB(.72,.72,.72);c.roundRect(x+3,y+3,cell_w-6,cell_h-6,7)
        qr_bytes=png_data(value)
        size=min(cell_h-(64 if brand else 50),cell_w-38)
        if brand:
            c.setFont(font,10)
            c.drawCentredString(x+cell_w/2,y+cell_h-16,'KhoQR')
        c.drawImage(ImageReader(io.BytesIO(qr_bytes)),x+(cell_w-size)/2,y+40,width=size,height=size)
        c.setFillColorRGB(.13,.24,.41);c.setFont(font,11)
        c.drawCentredString(x+cell_w/2,y+29,str(code)[:28])
        c.setFillColorRGB(.12,.12,.12);c.setFont(font,8)
        shown=str(name)
        while pdfmetrics.stringWidth(shown,font,8)>cell_w-22 and len(shown)>2:
            shown=shown[:-2]+'…'
        c.drawCentredString(x+cell_w/2,y+16,shown)
    c.save();return out.getvalue()
