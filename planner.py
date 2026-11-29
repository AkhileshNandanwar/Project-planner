from datetime import date,datetime,timedelta
from database import db,rows,resources

def day(x):
    if isinstance(x,datetime): return x.date()
    return x if isinstance(x,date) else date.fromisoformat(str(x))
def working(c,start,end):
    a,b=day(start),day(end)
    if a>b or (b-a).days>366: raise ValueError('Choose an ordered date range of at most 367 days.')
    holidays={r[0] for r in c.execute('SELECT holiday_date FROM holidays WHERE holiday_date BETWEEN ? AND ?',(str(a),str(b)))}
    return [str(a+timedelta(days=i)) for i in range((b-a).days+1) if (a+timedelta(days=i)).weekday()<5 and str(a+timedelta(days=i)) not in holidays]
def overlaps(c,table,rid,days):
    if not days:return []
    extra=" AND status='Confirmed'" if table=='bookings' else ''
    return [r for r in rows(c,f'SELECT * FROM {table} WHERE resource_id=? AND start_date<=? AND end_date>=?'+extra,(rid,days[-1],days[0])) if any(r['start_date']<=d<=r['end_date'] for d in days)]
def availability(entity,start,end):
    eligible=resources(entity)
    with db() as c:
        days=working(c,start,end)
        if not days: raise ValueError('No working days in this period.')
        result=[]
        for r in eligible:
            leaves=overlaps(c,'leaves',r['id'],days); projects=overlaps(c,'bookings',r['id'],days)
            result.append({**r,'available':not leaves,'projects':len(projects),'existing':', '.join(p['application_id'] for p in projects),'leave':', '.join(p['start_date']+' to '+p['end_date'] for p in leaves)})
        return sorted(result,key=lambda r:(not r['available'],r['projects'],r['name']))
def alternatives(entity,start,end,horizon=90):
    with db() as c:
        count=len(working(c,start,end)); holidays={r[0] for r in c.execute('SELECT holiday_date FROM holidays')}
    if not count: raise ValueError('No working days.')
    first=day(start); limit=first+timedelta(days=horizon); found={}
    for i in range(1,horizon+1):
        a=first+timedelta(days=i)
        if a.weekday()>=5 or str(a) in holidays: continue
        b=a; n=0
        while b<=limit:
            if b.weekday()<5 and str(b) not in holidays:n+=1
            if n==count:break
            b+=timedelta(days=1)
        if b>limit:break
        for r in availability(entity,a,b):
            if r['available'] and r['id'] not in found:found[r['id']]={**r,'start_date':a,'end_date':b}
        if len(found)==len(resources(entity)):break
    return list(found.values())
def save_booking(c,entity,rid,application_id,application_name,start,end,booked_by,booking_id=None):
    application_id,application_name,booked_by=[str(v).strip() for v in (application_id,application_name,booked_by)]
    if not all((application_id,application_name,booked_by)):raise ValueError('Application ID, name and booked by are required.')
    a,b=str(day(start)),str(day(end)); days=working(c,a,b)
    if not days:raise ValueError('No working days.')
    if not c.execute('SELECT 1 FROM eligibility WHERE entity=? AND resource_id=?',(entity,rid)).fetchone():raise ValueError('Resource is not eligible for entity.')
    if overlaps(c,'leaves',rid,days):raise ValueError('Resource has planned leave.')
    if c.execute("SELECT 1 FROM bookings WHERE entity=? AND resource_id=? AND lower(application_id)=lower(?) AND start_date=? AND end_date=? AND status='Confirmed' AND id!=?",(entity,rid,application_id,a,b,booking_id or -1)).fetchone():raise ValueError('Identical booking exists.')
    args=(entity,rid,application_id,application_name,a,b,booked_by)
    if booking_id is None:return c.execute('INSERT INTO bookings(entity,resource_id,application_id,application_name,start_date,end_date,booked_by) VALUES (?,?,?,?,?,?,?)',args).lastrowid
    old=c.execute("SELECT entity FROM bookings WHERE id=? AND status='Confirmed'",(booking_id,)).fetchone()
    if not old or old[0]!=entity:raise ValueError('Booking is cancelled, missing or entity changed.')
    c.execute('UPDATE bookings SET entity=?,resource_id=?,application_id=?,application_name=?,start_date=?,end_date=?,booked_by=? WHERE id=?',(*args,booking_id)); return booking_id
def book(*args,**kwargs):
    with db(True) as c:return save_booking(c,*args,**kwargs)
def cancel(rid):
    with db(True) as c:
        if not c.execute("UPDATE bookings SET status='Cancelled' WHERE id=? AND status='Confirmed'",(rid,)).rowcount:raise ValueError('Booking no longer confirmed.')
def bookings():
    with db() as c:return rows(c,'SELECT b.*,r.name AS resource,r.manager FROM bookings b JOIN resources r ON r.id=b.resource_id ORDER BY b.id DESC')
def leaves():
    with db() as c:return rows(c,'SELECT l.*,r.name AS resource,r.manager FROM leaves l JOIN resources r ON r.id=l.resource_id ORDER BY l.start_date')
def holidays():
    with db() as c:return rows(c,'SELECT * FROM holidays ORDER BY holiday_date')
def add_leave(rid,start,end,reason):
    with db(True) as c:
        days=working(c,start,end)
        if not days or not reason.strip():raise ValueError('Working days and reason required.')
        if overlaps(c,'leaves',rid,days):raise ValueError('Overlapping leave exists.')
        conflicts=overlaps(c,'bookings',rid,days)
        c.execute('INSERT INTO leaves(resource_id,start_date,end_date,reason) VALUES (?,?,?,?)',(rid,str(day(start)),str(day(end)),reason.strip()))
        return len(conflicts)
def add_holiday(d,name):
    if not name.strip():raise ValueError('Holiday name required.')
    with db(True) as c:
        if c.execute('SELECT 1 FROM holidays WHERE holiday_date=?',(str(day(d)),)).fetchone():raise ValueError('Holiday already exists.')
        c.execute('INSERT INTO holidays VALUES (?,?)',(str(day(d)),name.strip()))
def remove_leave(i):
    with db(True) as c:c.execute('DELETE FROM leaves WHERE id=?',(i,))
def remove_holiday(d):
    with db(True) as c:c.execute('DELETE FROM holidays WHERE holiday_date=?',(d,))
