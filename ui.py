import streamlit as st

CSS = """
<style>
/* tighten the top padding */
.block-container { padding-top: 3.4rem; max-width: 1200px; }

/* app header */
.app-header { display:flex; align-items:center; gap:14px; margin-bottom:4px; }
.app-logo {
    width:44px; height:44px; border-radius:11px;
    background:linear-gradient(135deg,#4338CA,#6D5AE6);
    display:flex; align-items:center; justify-content:center;
    color:#fff; font-size:22px; font-weight:700;
    box-shadow:0 4px 12px rgba(67,56,202,.28);
}
.app-title { font-size:1.55rem; font-weight:700; line-height:1.1; margin:0; color:#1E2330; }
.app-sub   { color:#6B7280; font-size:.9rem; margin-top:2px; }

/* metric cards */
div[data-testid="stMetric"] {
    background:#fff; border:1px solid #ECECF2; border-radius:14px;
    padding:16px 18px; box-shadow:0 1px 3px rgba(16,24,40,.04);
}
div[data-testid="stMetricValue"] { font-size:1.7rem; font-weight:700; }

/* bordered containers → cards */
div[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius:14px; border-color:#ECECF2 !important;
    box-shadow:0 1px 3px rgba(16,24,40,.04);
}

/* primary buttons */
.stButton>button[kind="primary"], .stFormSubmitButton>button {
    border-radius:10px; font-weight:600; border:none;
    background:linear-gradient(135deg,#4338CA,#6D5AE6);
}

/* section subheaders a little tighter */
h3 { margin-top:.4rem; }

/* status/expander headers */
summary { font-weight:600; }
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def header(title, subtitle, logo="◆"):
    st.markdown(
        f'<div class="app-header"><div class="app-logo">{logo}</div>'
        f'<div><div class="app-title">{title}</div>'
        f'<div class="app-sub">{subtitle}</div></div></div>',
        unsafe_allow_html=True)
    st.write("")