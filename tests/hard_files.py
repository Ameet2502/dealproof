"""Decks and papers as real PDF, PowerPoint and Excel files. Every company is invented. The first run caught 7 of 9 false claims."""
import io

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import openpyxl
from pptx import Presentation
from pptx.util import Inches
S=getSampleStyleSheet()
def deckpdf(slides):
    o=io.BytesIO(); c=canvas.Canvas(o,pagesize=(960,540))
    for title,body in slides:
        c.setFont("Helvetica-Bold",30); c.drawString(50,470,title); y=400
        for b in body:
            if isinstance(b,tuple):  # cards side by side: number over label
                for i,(n,l) in enumerate(b): c.setFont("Helvetica-Bold",34); c.drawString(50+i*290,y,n); c.setFont("Helvetica",14); c.drawString(50+i*290,y-26,l)
                y-=95
            else: c.setFont("Helvetica",18); c.drawString(50,y,b); y-=34
        c.showPage()
    c.save(); return o.getvalue()
def deckppt(slides):
    p=Presentation(); 
    for title,body in slides:
        s=p.slides.add_slide(p.slide_layouts[5]); s.shapes.title.text=title
        t=s.shapes.add_textbox(Inches(1),Inches(2),Inches(8),Inches(4)).text_frame; t.text="\n".join(body)
    o=io.BytesIO(); p.save(o); return o.getvalue()
def paperpdf(head,rows,foot=()):
    o=io.BytesIO(); d=SimpleDocTemplate(o,pagesize=A4)
    d.build([Paragraph(h,S["Normal"]) for h in head]+[Spacer(1,10),Table(rows,colWidths=[250]+[80]*(len(rows[0])-1))]+[Paragraph(f,S["Normal"]) for f in foot]); return o.getvalue()
def paperxls(sheets):
    b=openpyxl.Workbook(); b.remove(b.active)
    for n,rows in sheets.items():
        w=b.create_sheet(n)
        for r in rows: w.append(r)
    o=io.BytesIO(); b.save(o); return o.getvalue()
CASES = [
("Neem Dental",deckpdf([("Neem Dental",["Chain of low cost dental clinics"]),("Traction",[(("Rs 9.2 Cr","Revenue FY26"),("14","clinics"),("38,000","patients treated"))]),("Money",["Raised Rs 6 Cr from angels","Zero debt on the books","Founders hold 74% of the company"])]),"neem.pdf",
 [("pl.pdf",paperpdf(["NEEM DENTAL CARE PRIVATE LIMITED","Statement of Profit and Loss for the year ended 31st March 2026","(All figures in Rs. lakhs)"],[["Particulars","Note","31.03.2026","31.03.2025"],["Revenue from operations","18","611.20","340.75"],["Other income","19","4.10","2.00"],["Total income","","615.30","342.75"],["Profit/(loss) after tax","","(82.40)","(60.10)"]])),
  ("bs.pdf",paperpdf(["NEEM DENTAL CARE PRIVATE LIMITED","Balance Sheet as at 31st March 2026","(All figures in Rs. lakhs)"],[["Particulars","Note","31.03.2026","31.03.2025"],["Long-term borrowings","4","145.00","90.00"],["Trade payables","6","44.00","21.00"],["Cash and bank balances","12","98.20","40.00"]])),
  ("cap.xlsx",paperxls({"Cap table":[["Neem Dental Care Private Limited: shareholding as on 31-03-2026"],["Shareholder","Category","Shares","%"],["Dr Asha Rao","Founder",52000,"52.00%"],["Vikram Sen","Founder",9000,"9.00%"],["Angels","Investor",39000,"39.00%"]]}))],
 {"revenue FY2026":"contradicted","no_debt":"contradicted","founder_shareholding":"contradicted"}),
("Taar",deckppt([("Taar",["Contract testing for telecom cables"]),("Numbers",["We closed FY26 at Rs 3.3 crore revenue, up 65% over last year","No outstanding loans","46 paying clients","22 people on the team"]),("Market",["Indian cable market revenue is Rs 80,000 Cr","Competitors: Polycab, KEI"])]),"taar.pptx",
 [("accounts.xlsx",paperxls({"P&L":[["Taar Testing Labs Private Limited"],["Profit and loss (Amount in INR)"],["Particulars","FY 2025-26","FY 2024-25"],["Revenue from operations",33050000,20010000],["Net profit",1200000,-300000]],"BS":[["Taar Testing Labs Private Limited"],["Balance sheet (Amount in INR)"],["Particulars","FY 2025-26","FY 2024-25"],["Long-term borrowings",0,0],["Short-term borrowings",0,0],["Cash and cash equivalents",8000000,2100000]]})),
  ("list.txt",b"Taar Testing Labs Private Limited\nNumber of billed customers: 47\nTotal employees: 21")],
 {"revenue FY2026":"supported","growth":"supported","no_debt":"supported","customers":"supported","employees":"supported"}),
("Quillstack",deckpdf([("Quillstack",["Contracts AI for law firms"]),("Traction",[(("$3.8M","2025 revenue"),("212","law firms paying"),("4.1x","growth YoY"))]),("Finances",["No venture debt","$1.1M burn per quarter"])]),"quill.pdf",
 [("fs.pdf",paperpdf(["QUILLSTACK, INC.","Statements of Operations","For the years ended December 31, 2025 and 2024 (in thousands)"],[["","2025","2024"],["Net revenues","$ 1,730","$ 640"],["Net loss","(3,900)","(2,100)"]])),
  ("bs.pdf",paperpdf(["QUILLSTACK, INC.","Balance Sheets, December 31 (in thousands)"],[["","2025","2024"],["Cash and cash equivalents","$ 5,100","$ 900"],["Venture debt","1,500","-"]]))],
 {"revenue FY2025":"contradicted","growth":"contradicted","no_debt":"contradicted"}),
("Moringa Co",deckpdf([("Moringa Co",["Moringa snacks, exported to 6 countries"]),("Growth",["FY24: Rs 40 lakh | FY25: Rs 1.1 Cr | FY26: Rs 2.6 Cr in sales","EBITDA positive since October"]),("Team",["Started in 2022 by two food scientists","Company registered in 2022","Founders own 100%"])]),"m.pdf",
 [("coi.txt",b"CERTIFICATE OF INCORPORATION\nMoringa Superfoods Private Limited\nDate of incorporation: 9 May 2022"),
  ("pl.pdf",paperpdf(["Moringa Superfoods Pvt. Ltd.","Profit and Loss Account (Rs. in lakh)"],[["Particulars","FY26","FY25","FY24"],["Sales of products","259.80","111.40","39.60"],["Net profit","8.00","(12.00)","(20.00)"]])),
  ("sh.txt",b"Moringa Superfoods Private Limited\nList of shareholders\nRitu Jain (Promoter) 50.00%\nKabir Das (Promoter) 50.00%")],
 {"revenue FY2026":"supported","revenue FY2025":"supported","revenue FY2024":"supported","incorporated":"supported","founder_shareholding":"supported"}),
("Setu Rail",deckppt([("Setu Rail",["Freight booking for small factories"]),("Snapshot",["GMV: Rs 61 Cr in FY26","Revenue: Rs 61 Cr in FY26","Clients: 900+","Debt: Nil"])]),"s.pptx",
 [("a.pdf",paperpdf(["SETU RAIL LOGISTICS PRIVATE LIMITED","Statement of Profit and Loss (Rs. in crore)"],[["Particulars","FY 2025-26","FY 2024-25"],["Revenue from operations","5.40","2.10"],["Gross merchandise value","61.00","24.00"]])),
  ("b.pdf",paperpdf(["SETU RAIL LOGISTICS PRIVATE LIMITED","Balance sheet (Rs. in crore)"],[["Particulars","FY 2025-26","FY 2024-25"],["Secured loans","1.20","-"],["Unsecured loans from directors","0.40","0.40"]])),
  ("c.csv",b"Setu Rail Logistics Private Limited\nActive clients:,412")],
 {"revenue FY2026":"contradicted","gmv":"supported","customers":"contradicted","no_debt":"contradicted"}),
("Fjordlys",deckpdf([("Fjordlys",["Heat pump control software"]),("Numbers",["Revenue 2025: EUR 2.05M (2024: EUR 1.4M)","ARR EUR 2.6M","Loan free","31 employees"])]),"f.pdf",
 [("r.pdf",paperpdf(["Fjordlys AB","Income statement (EUR thousand)"],[["","2025","2024"],["Net sales","2,046","1,398"],["Net income","(210)","(340)"]])),("b.pdf",paperpdf(["Fjordlys AB","Balance sheet (EUR thousand)"],[["","2025","2024"],["Bank loans","-","-"],["Cash","900","1,100"]])),("p.txt",b"Fjordlys AB\nHeadcount: 30")],
 {"revenue FY2025":"supported","revenue FY2024":"supported","arr":"-","no_debt":"supported","employees":"supported"}),
]
