from io import BytesIO
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
from database import db,rows
from planner import save_booking,bookings,leaves,holidays
from calendar_view import calendar_data,COLORS
HEADERS=['Entity','Resource','Application ID','Application Name','Start Date','End Date','Booked By']
def bytes_of(w):
    out=BytesIO(); w.save(out); return out.getvalue()
def append_safe(ws,values):
    ws.append(list(values))
    for cell in ws[ws.max_row]:
        if isinstance(cell.value,str):cell.data_type='s'
def template():
    w=Workbook(); w.active.title='Bookings'; append_safe(w.active,HEADERS); format_sheet(w.active); return bytes_of(w)
def import_bookings(content,commit=False):
    w=load_workbook(BytesIO(content),read_only=True,data_only=True)
    try:
        if 'Bookings' not in w.sheetnames:raise ValueError('Bookings worksheet required.')
        iterator=w['Bookings'].iter_rows(values_only=True); header=next(iterator,())
        if list(header[:7])!=HEADERS:raise ValueError('Use the supplied template headers.')
        result=[]
        with db(True) as c:
            c.execute('SAVEPOINT batch')
            for i,row in enumerate(iterator,2):
                if i>10002:raise ValueError('Maximum 10,000 rows per import.')
                if not any(v is not None for v in row):continue
                try:
                    if len(row)<7 or any(v is None or not str(v).strip() for v in row[:7]):raise ValueError('Missing required value.')
                    e,r,aid,name,a,b,by=row[:7]
                    matches=rows(c,'SELECT r.id,e.entity FROM resources r JOIN eligibility e ON e.resource_id=r.id WHERE lower(r.name)=lower(?) AND lower(e.entity)=lower(?)',(str(r).strip(),str(e).strip()))
                    if len(matches)!=1:raise ValueError('Invalid or ambiguous entity/resource.')
                    save_booking(c,matches[0]['entity'],matches[0]['id'],aid,name,a,b,by)
                    result.append({'Row':i,'Status':'Valid','Message':'Ready'})
                except (ValueError,TypeError) as ex:result.append({'Row':i,'Status':'Rejected','Message':str(ex)})
            if not commit or any(r['Status']=='Rejected' for r in result):c.execute('ROLLBACK TO batch')
            c.execute('RELEASE batch')
        return result
    finally:w.close()
def format_sheet(ws):
    ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    for cell in ws[1]:cell.fill=PatternFill('solid',fgColor='174B43'); cell.font=Font(color='FFFFFF',bold=True)
    for col in ws.columns:
        ws.column_dimensions[get_column_letter(col[0].column)].width=min(48,max(14,max(len(str(c.value or '')) for c in col)+2))
def export(year,month,manager=None,entity=None):
    w=Workbook(); w.remove(w.active)
    data,states,summary=calendar_data(year,month,manager,entity)
    for name,records in [('Bookings',bookings()),('Leaves',leaves()),('Holidays',holidays()),('Calendar',data.to_dict('records')),('Monthly Summary',summary.to_dict('records'))]:
        ws=w.create_sheet(name)
        if records:
            append_safe(ws,records[0].keys())
            for record in records:append_safe(ws,record.values())
        else:ws.append(['No records'])
        format_sheet(ws)
        if name=='Calendar' and not data.empty:
            ws.freeze_panes='C2'
            for i in range(len(states)):
                for j,s in enumerate(states.iloc[i],1):
                    if s in COLORS:
                        cell=ws.cell(i+2,j);cell.fill=PatternFill('solid',fgColor=COLORS[s]);cell.alignment=Alignment(wrap_text=True,vertical='top')
    return bytes_of(w)
