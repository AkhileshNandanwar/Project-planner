import streamlit as st

def apply_theme():
    st.markdown('''<style>
    .stApp {background:#f4f7fb;}
    [data-testid="stSidebar"] {background:#15243b;}
    [data-testid="stSidebar"] :is(p,h1,h2,h3,label,span,small) {color:#e2e8f0;}
    [data-testid="stSidebar"] [role="radiogroup"] label {padding:9px 12px;border-radius:8px;}
    [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:#294668;}
    [data-testid="stSidebar"] button {background:#294668;border:1px solid #40516a;color:white;}
    [data-testid="stMetric"] {background:white;border:1px solid #e1e7ef;border-radius:12px;padding:18px;box-shadow:0 2px 6px #15243b08;}
    [data-testid="stForm"] {background:white;border:1px solid #e1e7ef;border-radius:14px;padding:22px;}
    [data-testid="stDataFrame"] {border:1px solid #e1e7ef;border-radius:10px;overflow:hidden;}
    .stButton button,.stFormSubmitButton button {border-radius:8px;}
    .login-brand {font-size:14px;font-weight:800;letter-spacing:2px;color:#2463eb;}
    .block-container {padding-top:3rem;max-width:1500px;}
    </style>''',unsafe_allow_html=True)
