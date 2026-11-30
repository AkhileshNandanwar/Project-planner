import os, tempfile
from pathlib import Path
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from database import db, rows

def target():
    return Path(os.environ.get('PLANNER_ROADMAP_PATH', str(Path(__file__).parent/'data'/'Roadmap.xlsx'))).expanduser()

def status():
    with db() as c: return dict(c.execute('SELECT * FROM sync_state WHERE id=1').fetchone())

def sync(force=False):
    # Serialize snapshot and publication with booking writes; retry on next run.
    with db(True) as c:
        state=dict(c.execute('SELECT * FROM sync_state WHERE id=1').fetchone())
        path=target(); tmp=None
        if not force and state['revision']==state['exported'] and path.exists(): return True
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            records=rows(c,'SELECT b.*,r.name AS resource FROM bookings b JOIN resources r ON r.id=b.resource_id ORDER BY start_date,id')
            w=Workbook(); w.active.title='Roadmap'; w.create_sheet('Booking_Data')
            for sheet,fields in [('Roadmap',['entity','application_name','resource','start_date','end_date','status']),('Booking_Data',['id','entity','application_id','application_name','resource','start_date','end_date','booked_by','status'])]:
                ws=w[sheet]; ws.append([k.replace('_',' ').title() for k in fields])
                for record in records:
                    ws.append([record[k] for k in fields])
                    for cell in ws[ws.max_row]:
                        if isinstance(cell.value,str): cell.data_type='s'
                for cell in ws[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='203B60')
                ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
                for col in ws.columns: ws.column_dimensions[col[0].column_letter].width=min(45,max(16,max(len(str(x.value or '')) for x in col)+2))
                if records:
                    t=Table(displayName=sheet+'Table',ref=ws.dimensions); t.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=True); ws.add_table(t)
            fd,tmp=tempfile.mkstemp(suffix='.xlsx',dir=path.parent); os.close(fd); w.save(tmp); os.replace(tmp,path)
            c.execute('UPDATE sync_state SET exported=revision,error=NULL,updated=CURRENT_TIMESTAMP WHERE id=1'); return True
        except Exception as e:
            c.execute('UPDATE sync_state SET error=? WHERE id=1',(str(e),)); return False
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
