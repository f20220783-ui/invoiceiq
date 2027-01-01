"""Generate a synthetic image-only PDF fixture. Requires Pillow only to regenerate."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

im=Image.new('RGB',(1240,1754),'#f9f9f6'); draw=ImageDraw.Draw(im)
try: font=ImageFont.truetype('arial.ttf',32); title=ImageFont.truetype('arial.ttf',45)
except OSError: font=ImageFont.truetype('DejaVuSans.ttf',32); title=ImageFont.truetype('DejaVuSans.ttf',45)
draw.text((90,85),'NORTHSTAR OFFICE SUPPLIES',font=title,fill='#182d37'); draw.line((90,162,1150,162),fill='#375c6c',width=4)
lines=['TAX INVOICE','Invoice Number: INV-5001','Invoice Date: 2026-12-29','Vendor ID: V-001','Vendor Name: Northstar Office Supplies','PO Number: N/A','Currency: INR','','Description: Office stationery','Subtotal: 4000.00','Tax: 720.00','Discount: 0.00','Grand Total: 4720.00','','Synthetic test document - no payment due']
for i,line in enumerate(lines): draw.text((90,220+i*67),line,font=font,fill='#253a43')
im.save(Path(__file__).resolve().parent.parent/'samples'/'scanned.pdf',resolution=150)
