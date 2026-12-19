"""Streamlit interface for generating, reviewing, and publishing Agent 4 replies.

This file handles the user workflow; reply generation and safety checks live in
engine.py, while decisions and publishing history are stored by db.py.
"""
import io, os
from datetime import datetime, timezone
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
load_dotenv()
import db
from errors import friendly_error
from engine import process_frame,guardrail

st.set_page_config(page_title='Agent 4 Review Response Agent',layout='wide')
st.title('Agent 4 | AI Review Response Agent')
st.caption('Excel bulk input, review controls, audit history, and optional approved-reply publishing to Google Business Profile.')
# Create or update the local database before any tab tries to read its records.
db.connect().close()

def excel_bytes(df):
    b=io.BytesIO()
    with pd.ExcelWriter(b,engine='openpyxl') as writer:
        df.to_excel(writer,index=False,sheet_name='Review Report')
    return b.getvalue()

def report_frame(records):
    """Present the generated run using the Agent 4 output field names."""
    rows=[]
    for r in records:
        rows.append({
            'Review ID':r.get('review_id',''), 'GBP Location ID':r.get('location_id',''),
            'Business Name':r.get('business_name',''), 'Brand Name':r.get('brand_name',''),
            'Business Category':r.get('business_category',''), 'Reviewer Name':r.get('reviewer_name',''),
            'Review Date':r.get('review_date',''), 'Review Text':r.get('review_text',''),
            'Star Rating':r.get('star_rating',''), 'Review Sentiment':r.get('sentiment',''),
            'Generated Response':r.get('response',''), 'Response Uniqueness Score':r.get('uniqueness_score',0),
            'Language':r.get('language',''), 'Guardrail Status':('Flagged' if r.get('guardrail')=='flagged' else 'Passed') if r.get('status')=='generated' else 'Not generated',
            'Guardrail Reason':r.get('guardrail_reason',''), 'Approval Status':r.get('approval','pending').title(),
            'Publishing Status':r.get('publishing_status','pending').title(), 'Published Date':r.get('published_at',''),
            'Processing Date':r.get('processing_date',datetime.now(timezone.utc).isoformat(timespec='seconds')), 'Error Details':r.get('error',''),
            'Similarity Method':r.get('similarity_method',''), 'Internal Row ID':r.get('row_id','')
        })
    return pd.DataFrame(rows)

def refresh_run_statuses(frame):
    """Keep the current-run export in sync with later approvals and publishing."""
    if frame.empty or 'Internal Row ID' not in frame:
        return frame
    stored={r['row_id']:r for r in db.all_records()}
    refreshed=frame.copy()
    for idx,row in refreshed.iterrows():
        record=stored.get(row['Internal Row ID'])
        if record:
            refreshed.at[idx,'Approval Status']=str(record.get('approval','pending')).title()
            refreshed.at[idx,'Publishing Status']=str(record.get('publishing_status','pending')).title()
            refreshed.at[idx,'Published Date']=record.get('published_at','')
            refreshed.at[idx,'Error Details']=record.get('error','')
    return refreshed

with st.sidebar:
    demo=st.toggle('Demo mode (no Gemini calls)',value=True)
    semantic=st.toggle('Use Gemini semantic embeddings',value=False,disabled=demo)
    language_choice=st.selectbox('Reply language',[
        'English','Telugu','Tamil','Kannada','Malayalam','Others'])
    language=(st.text_input('Enter reply language') if language_choice=='Others' else language_choice)
    tone=st.text_input('Brand voice','warm and professional')
    brand_guidelines=st.text_area('Brand-specific response guidance',
                                  placeholder='Preferred terminology, phrases to avoid, sign-off, or response template guidance')
    response_template=st.text_area('Optional response template / structure',
                                  placeholder='Example: Acknowledge the specific feedback, then close with a warm invitation.')
    threshold=st.slider('Maximum response similarity',min_value=0.20,max_value=0.95,value=0.65,step=0.05,
                        help='When a live draft exceeds this similarity, the agent asks Gemini to rewrite it. Remaining matches are flagged.')
    st.info('Live mode uses GEMINI_API_KEY. Semantic mode makes additional API calls and can consume quota.')

t1,t2,t3,t4=st.tabs(['Generate','Approve / Reject','Publish to GBP','Reports & Audit'])
with t1:
    f=st.file_uploader('Upload customer reviews (.xlsx)',type=['xlsx'])
    if f:
        data=pd.read_excel(f,dtype=str,keep_default_na=False)
        if data.empty:
            st.warning('The uploaded file contains no records.')
        else:
            left,right=st.columns([1,3])
            with left:
                row_limit=st.number_input('Rows to process per run',min_value=1,max_value=len(data),
                                          value=min(5,len(data)),step=1,key=f'row_limit_{len(data)}',
                                          help=f'Use + or - to choose from 1 to {len(data)} uploaded records.')
            with right:
                hide_uploaded_data=st.checkbox('Hide uploaded data',value=True,key=f'hide_upload_{len(data)}')
            if not hide_uploaded_data:
                with st.expander('Uploaded data preview (first 10 rows)',expanded=True):
                    st.dataframe(data.head(10),use_container_width=True)
            # Keep the selected batch small and explicit; the uploaded workbook
            # stays hidden unless the user chooses to preview it.
            selected_data=data.head(int(row_limit)).copy()
            st.write(f'Uploaded rows: {len(data)} | This run will process: {len(selected_data)}')
            if language_choice=='Others' and not language.strip():
                st.info('Enter a language name in the sidebar before processing.')
            if st.button(f'Process {len(selected_data)} rows',type='primary',
                         disabled=language_choice=='Others' and not language.strip()):
                bar=st.progress(0)
                try:
                    records=process_frame(selected_data,demo_mode=demo,semantic=semantic,language=language,tone=tone,
                        uniqueness_threshold=threshold,brand_instructions=brand_guidelines,response_template=response_template,
                        progress=lambda n,total:bar.progress(n/total))
                    st.session_state['current_output']=report_frame(records)
                    st.success(f'Processed {len(records)} of {len(data)} uploaded rows. Each processed row has a success or failure status.')
                except Exception as ex: st.error(friendly_error(ex,'Review upload'))
    if 'current_output' in st.session_state:
        result=refresh_run_statuses(st.session_state['current_output'])
        st.session_state['current_output']=result
        st.dataframe(result,use_container_width=True)
        st.download_button('Download this run (Excel)',excel_bytes(result),'agent4_run_report.xlsx')
with t2:
    records=db.all_records()
    waiting=[r for r in records if r['status']=='generated' and r['approval']=='pending']
    if not waiting: st.info('No pending generated replies.')
    else:
        chosen=st.selectbox('Choose review',range(len(waiting)),format_func=lambda i:f'{waiting[i]["row_id"]}: {waiting[i]["business_name"]}')
        r=waiting[chosen]
        st.write('**Review:**',r['review_text']);st.write('**Guardrail:**',r['guardrail_reason'] or 'clear')
        edited=st.text_area('Edit reply before decision',value=r['response'],height=130,key=r['row_id'])
        actor=st.text_input('Your name (for audit log)')
        if r['guardrail']=='flagged':
            st.warning('This reply requires explicit human review. Approval will be recorded as a manual override.')
        revised_status,revised_reason=guardrail(r['review_text'],edited,r['sentiment'])
        # A human may override a review flag, but cannot approve an empty reply,
        # expose contact details, or make an operational promise the app cannot verify.
        hard_block=revised_status=='flagged' and any(x in revised_reason for x in
                    ('Unsupported operational claim','Empty response','contact details cannot be included'))
        if hard_block: st.error('Provide a non-empty reply without unsupported promises or customer contact details.')
        manual_override=st.checkbox('I reviewed the flagged reply and approve it',key=f'override_{r["row_id"]}') if r['guardrail']=='flagged' else False
        left,right=st.columns(2)
        if left.button('Approve',disabled=hard_block or (r['guardrail']=='flagged' and not manual_override)):
            try:
                db.decision(r['row_id'],actor,'approve',edited,override_flagged=manual_override)
                st.success('Approved and audited');st.rerun()
            except Exception as ex: st.error(friendly_error(ex,'Approval'))
        if right.button('Reject'):
            try: db.decision(r['row_id'],actor,'reject',edited);st.success('Rejected and audited');st.rerun()
            except Exception as ex: st.error(friendly_error(ex,'Approval'))
with t3:
    approved=[r for r in db.all_records() if r['status']=='generated' and r['approval']=='approved'
              and r['publishing_status']!='published']
    st.warning('Publishing posts a public reply. Use real GBP review IDs and locations you are authorized to manage. A different existing owner reply is never overwritten.')
    if not approved:
        st.info('No approved replies are waiting to publish.')
    else:
        selected=st.selectbox('Approved reply',range(len(approved)),
            format_func=lambda i:f'{approved[i]["business_name"]} · {approved[i]["review_id"]} · {approved[i]["publishing_status"]}')
        r=approved[selected]
        st.write('**Reply to publish:**',r['response'])
        st.write('**GBP location:**',r['location_id'],'**Review ID:**',r['review_id'])
        publisher=st.text_input('Your name (for publishing audit)',key='gbp_publisher')
        confirm_public=st.checkbox('I confirm this approved reply should be sent to Google and may appear publicly.',key='gbp_public_confirm')
        # Approval and publishing are separate steps because publishing creates
        # a public Google reply and Google may still hold it for moderation.
        if st.button('Connect if needed and publish approved reply',disabled=not (publisher.strip() and confirm_public),type='primary'):
            try:
                from gbp import get_credentials,publish_reply
                credentials=get_credentials(interactive=True)
                result=publish_reply(r['location_id'],r['review_id'],r['response'],credentials)
                db.save_publish_status(r['row_id'],publisher,result['status'],result.get('published_at',''),result.get('error',''))
                if result.get('error'): st.warning(result['error'])
                elif result['status']=='published': st.success('Google reports the reply as approved/published.')
                elif result['status']=='pending': st.info('Google accepted the reply; it is pending moderation.')
                else: st.error('Google reports that this reply was rejected.')
                st.rerun()
            except Exception as ex:
                message=friendly_error(ex,'Google Business Profile')
                try: db.save_publish_status(r['row_id'],publisher,'failed','',message)
                except Exception: pass
                st.error(f'Publishing failed: {message}')
with t4:
    rows=pd.DataFrame(db.all_records())
    if rows.empty: st.info('Run at least one row to populate database.')
    else:
        st.write('Stored records:',len(rows))
        st.dataframe(rows,use_container_width=True)
        st.download_button('Download all stored records',excel_bytes(rows),'agent4_all_records.xlsx')
    audit=pd.DataFrame(db.audit_history())
    st.subheader('Approval audit log')
    if not audit.empty:
        st.dataframe(audit,use_container_width=True)
        st.download_button('Download audit log',excel_bytes(audit),'agent4_audit.xlsx')
    else: st.caption('No approval decisions yet.')
