import calendar
from datetime import date
import pandas as pd
from database import resources
from planner import bookings,leaves,holidays
COLORS={'Free':'D9EAD3','Allocated':'CFE2F3','Multiple':'D9D2E9','Leave':'F4CCCC','Weekend':'E7E6E6','Holiday':'FFF2CC','Conflict':'F9CB9C'}
def calendar_data(year,month,manager=None,entity=None):
    people=resources(entity,manager); bs=bookings(); ls=leaves(); hs={h['holiday_date']:h['holiday_name'] for h in holidays()}
    data=[]; states=[]; summary=[]
    for r in people:
        row={'Resource':r['name'],'Manager':r['manager']}; state={'Resource':'','Manager':''}; counts={k:0 for k in COLORS}
        for n in range(1,calendar.monthrange(year,month)[1]+1):
            d=date(year,month,n); iso=str(d); col=d.strftime('%d %a')
            projects=[b['application_id'] for b in bs if b['resource_id']==r['id'] and b['status']=='Confirmed' and b['start_date']<=iso<=b['end_date']]
            leave=any(l['resource_id']==r['id'] and l['start_date']<=iso<=l['end_date'] for l in ls)
            if iso in hs:s,t='Holiday',hs[iso]
            elif d.weekday()>=5:s,t='Weekend','OFF'
            elif leave and projects:s,t='Conflict','LEAVE | '+' | '.join(projects)
            elif leave:s,t='Leave','LEAVE'
            elif projects:s,t=('Multiple' if len(projects)>1 else 'Allocated'),' | '.join(projects)
            else:s,t='Free','FREE'
            row[col]=t; state[col]=s; counts[s]+=1
        data.append(row); states.append(state); summary.append({'Resource':r['name'],'Manager':r['manager'],**counts})
    return pd.DataFrame(data),pd.DataFrame(states),pd.DataFrame(summary)
def styled(data,states):
    return data.style.apply(lambda _:states.map(lambda s:'background-color: #'+COLORS[s]+'; color: #222' if s in COLORS else ''),axis=None)
