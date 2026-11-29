import streamlit as st
import pandas as pd
from datetime import date,timedelta
from database import init_db,entities,resources
import planner as p
from calendar_view import calendar_data,styled
from excel_utils import template,import_bookings,export
st.set_page_config(page_title='Security Project Planner',layout='wide')
init_db()
st.title('Security Project Planner V2')
st.caption('Local prototype — perimeter filters are not access controls.')
if 'notice' in st.session_state:st.success(st.session_state.pop('notice'))
page=st.sidebar.radio('Navigation',['Dashboard','New Booking','Team Planner','Manage Bookings','Leave & Holidays','Excel Import / Export'])
ents=entities(); names=[e['name'] for e in ents]; people=resources(); labels={r['id']:r['name']+' ('+r['manager']+')' for r in people}
def table(records):
    if len(records):st.dataframe(records,hide_index=True,use_container_width=True)
    else:st.info('No records.')
def done(message):st.session_state.notice=message;st.rerun()
def filters():
    a,b,c,d=st.columns(4)
    manager=a.selectbox('Manager',['All']+sorted({e['manager'] for e in ents}))
    entity=b.selectbox('Entity',['All']+[e['name'] for e in ents if manager=='All' or e['manager']==manager])
    year=c.number_input('Year',2000,2100,date.today().year); month=d.selectbox('Month',range(1,13),index=date.today().month-1)
    return int(year),month,None if manager=='All' else manager,None if entity=='All' else entity
try:
    if page=='Dashboard':
        bs=p.bookings(); a,b,c,d=st.columns(4);a.metric('Perimeters',len({e['manager'] for e in ents}));b.metric('Entities',len(ents));c.metric('Resources',len(people));d.metric('Confirmed bookings',sum(x['status']=='Confirmed' for x in bs));table(bs[:10])
    elif page=='New Booking':
        entity=st.selectbox('Entity',names);st.write('Manager:',next(e['manager'] for e in ents if e['name']==entity))
        a,b=st.columns(2); aid=a.text_input('Application ID'); name=b.text_input('Application name');start=a.date_input('Start date');end=b.date_input('End date',date.today()+timedelta(days=4));by=st.text_input('Booked by')
        key=(entity,aid,name,start,end,by)
        if st.button('Check availability'):st.session_state.search=key
        if st.session_state.get('search')==key:
            result=p.availability(entity,start,end);table([{k:r[k] for k in ['name','manager','available','projects','existing','leave']} for r in result]); options=[{**r,'start_date':start,'end_date':end} for r in result if r['available']]
            if not options:
                st.warning('No eligible resource available. Searching next 90 days.');options=p.alternatives(entity,start,end);table(options)
            if options:
                i=st.selectbox('Select allocation',range(len(options)),format_func=lambda i:f"{options[i]['name']} | {options[i]['start_date']} to {options[i]['end_date']} | {options[i]['projects']} existing projects")
                if st.button('Confirm booking'):
                    r=options[i];bid=p.book(entity,r['id'],aid,name,r['start_date'],r['end_date'],by);st.session_state.pop('search',None);done(f'Booking BK-{bid:05d} confirmed.')
    elif page=='Team Planner':
        year,month,manager,entity=filters();data,states,summary=calendar_data(year,month,manager,entity)
        st.caption('Entity selects eligible resources; all their projects remain visible. Green free, blue allocated, purple multiple, red leave, orange conflict, grey weekend, yellow holiday.')
        if not data.empty:st.dataframe(styled(data,states),hide_index=True,use_container_width=True);table(summary)
        else:st.info('No resources.')
    elif page=='Manage Bookings':
        bs=p.bookings();manager=st.selectbox('Manager',['All']+sorted({r['manager'] for r in people}));bs=[b for b in bs if manager=='All' or b['manager']==manager];table(bs);active={b['id']:b for b in bs if b['status']=='Confirmed'}
        if active:
            i=st.selectbox('Booking',list(active),format_func=lambda i:f"BK-{i:05d} | {active[i]['application_name']}");r=active[i];action=st.radio('Action',['Edit / reassign','Cancel'],horizontal=True)
            with st.form(f'manage_{i}_{action}'):
                if action!='Cancel':
                    ids=[x['id'] for x in resources(r['entity'])];rid=st.selectbox('Resource',ids,index=ids.index(r['resource_id']),format_func=lambda i:labels[i]);aid=st.text_input('Application ID',r['application_id']);name=st.text_input('Application name',r['application_name']);a=st.date_input('Start',p.day(r['start_date']));b=st.date_input('End',p.day(r['end_date']));by=st.text_input('Booked by',r['booked_by'])
                confirm=st.checkbox('Confirm change');submit=st.form_submit_button('Save')
                if submit and confirm:
                    if action=='Cancel':p.cancel(i)
                    else:p.book(r['entity'],rid,aid,name,a,b,by,booking_id=i)
                    done('Booking updated.')
    elif page=='Leave & Holidays':
        l,h=st.tabs(['Leaves','Holidays'])
        with l:
            with st.form('leave'):
                rid=st.selectbox('Resource',list(labels),format_func=lambda i:labels[i]);a=st.date_input('Start');b=st.date_input('End');reason=st.text_input('Reason','Planned leave');submit=st.form_submit_button('Add leave')
                if submit:n=p.add_leave(rid,a,b,reason);done(f'Leave saved. {n} existing booking(s) overlap; review calendar conflicts.')
            ls=p.leaves();table(ls)
            if ls:
                i=st.selectbox('Leave to remove',[r['id'] for r in ls],format_func=lambda i:next(f"{r['resource']} | {r['start_date']} to {r['end_date']}" for r in ls if r['id']==i))
                if st.checkbox('Confirm leave removal') and st.button('Remove leave'):p.remove_leave(i);done('Leave removed.')
        with h:
            with st.form('holiday'):
                d=st.date_input('Holiday date');name=st.text_input('Holiday name');submit=st.form_submit_button('Add holiday')
                if submit:p.add_holiday(d,name);done('Holiday saved.')
            hs=p.holidays();table(hs)
            if hs:
                d=st.selectbox('Holiday to remove',[r['holiday_date'] for r in hs]);
                if st.checkbox('Confirm holiday removal') and st.button('Remove holiday'):p.remove_holiday(d);done('Holiday removed.')
    else:
        st.subheader('Import existing bookings');st.download_button('Download import template',template(),'import_template.xlsx');f=st.file_uploader('Upload completed template',type=['xlsx'])
        if f:
            content=f.getvalue();result=import_bookings(content);table(result)
            if result and all(r['Status']=='Valid' for r in result):
                if st.button('Confirm import'):
                    result=import_bookings(content,True)
                    if all(r['Status']=='Valid' for r in result):done(f'Imported {len(result)} bookings.')
                    else:st.error('Import rolled back.');table(result)
            else:st.warning('Correct rejected rows before importing.')
        st.subheader('Export Excel');st.caption('Calendar and summary follow filters; bookings, leaves and holidays include all records.');year,month,manager,entity=filters();st.download_button('Download Excel report',export(year,month,manager,entity),f'planner_{year}_{month:02}.xlsx')
except ValueError as e:st.error(str(e))
except Exception as e:st.error(f'Operation failed: {e}')
