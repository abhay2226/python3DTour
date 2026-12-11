import streamlit as st


GLOBAL_CSS = """
<style>
:root {
    --app-bg: #f2f6fa;
    --surface: #ffffff;
    --ink: #142b40;
    --muted: #64748b;
    --border: #d8e2eb;
    --primary: #176b70;
    --primary-hover: #11565b;
    --sidebar: #102a3a;
    --sidebar-hover: #1b3c50;
    --sidebar-accent: #38c7b5;
}

[data-testid="stAppViewContainer"] {
    background:
        radial-gradient(ellipse at top left, rgba(56, 199, 181, 0.07), transparent 34rem),
        var(--app-bg);
    font-family: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
}

[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stMainBlockContainer"] {
    max-width: 1480px;
    padding: 2rem 2.25rem 3rem;
}

[data-testid="stSidebar"] {
    background: var(--sidebar);
    border-right: 1px solid #203653;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] span {
    color: #e8eef8;
}

[data-testid="stSidebar"] [role="radiogroup"] label {
    border-radius: 10px;
    padding: 0.45rem 0.65rem;
    transition: background-color 140ms ease;
}

[data-testid="stSidebar"] [role="radiogroup"] label:hover {
    background: var(--sidebar-hover);
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background: #1b3c50;
    box-shadow: inset 3px 0 0 var(--sidebar-accent);
}

[data-testid="stSidebar"] input[type="radio"] {
    accent-color: var(--sidebar-accent);
}

h1,
h2,
h3 {
    color: var(--ink);
    font-weight: 700;
    letter-spacing: -0.025em;
}

h1 {
    position: relative;
    margin-bottom: 1.1rem;
    padding-bottom: 0.7rem;
}

h1::after {
    position: absolute;
    bottom: 0;
    left: 0;
    width: 3.2rem;
    height: 4px;
    border-radius: 999px;
    background: var(--sidebar-accent);
    content: "";
}

p,
label,
[data-testid="stCaptionContainer"] {
    color: var(--muted);
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    box-shadow: 0 8px 24px rgba(23, 36, 59, 0.045);
}

[data-testid="stForm"] {
    padding: 1.25rem;
    border: 1px solid var(--border);
    border-radius: 14px;
    background: var(--surface);
}

[data-testid="stFileUploader"] section {
    border: 1px dashed #aebdcb;
    border-radius: 12px;
    background: #f9fbfd;
}

div[data-testid="stButton"] > button,
div[data-testid="stDownloadButton"] > button,
div[data-testid="stFormSubmitButton"] > button {
    min-height: 2.6rem;
    padding: 0.55rem 1rem;
    border: 1px solid var(--border);
    border-radius: 10px;
    color: var(--ink);
    background: var(--surface);
    font-weight: 600;
    transition: background-color 140ms ease, border-color 140ms ease,
        box-shadow 140ms ease, transform 140ms ease;
}

div[data-testid="stButton"] > button:hover,
div[data-testid="stDownloadButton"] > button:hover,
div[data-testid="stFormSubmitButton"] > button:hover {
    border-color: #9bb4ed;
    color: var(--primary);
    background: #f6f8ff;
    box-shadow: 0 4px 12px rgba(36, 87, 214, 0.1);
    transform: translateY(-1px);
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] {
    border-color: #d1495b !important;
    color: #ffffff !important;
    background: #b93846 !important;
    box-shadow: 0 4px 12px rgba(185, 56, 70, 0.22);
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"] *,
[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
    color: #ffffff !important;
}

[data-testid="stSidebar"] button[data-testid="stBaseButton-primary"]:hover {
    border-color: #a92d3b !important;
    background: #a92d3b !important;
}

button[data-testid="stBaseButton-primary"] {
    border-color: var(--primary);
    color: #ffffff;
    background: var(--primary);
    box-shadow: 0 4px 12px rgba(36, 87, 214, 0.18);
}

button[data-testid="stBaseButton-primary"]:hover {
    border-color: var(--primary-hover);
    color: #ffffff;
    background: var(--primary-hover);
}

div[data-testid="stButton"] > button:focus-visible,
div[data-testid="stDownloadButton"] > button:focus-visible,
div[data-testid="stFormSubmitButton"] > button:focus-visible {
    outline: 3px solid rgba(36, 87, 214, 0.24);
    outline-offset: 2px;
}

[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea,
[data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] [role="combobox"] {
    border-radius: 9px;
}

[data-testid="stExpander"] details {
    border: 1px solid var(--border);
    border-radius: 12px;
    background: var(--surface);
}

[data-testid="stExpander"] summary {
    color: var(--ink);
    font-weight: 600;
}

[data-testid="stAlert"] {
    border-radius: 12px;
}

.property-status {
    display: inline-flex;
    align-items: center;
    padding: 0.3rem 0.75rem;
    border-radius: 999px;
    font-size: 0.85rem;
    font-weight: 700;
    line-height: 1.3;
}

.status-available {
    color: #176b70;
    background: #e2f5f0;
}

.status-reserved {
    color: #8a5b00;
    background: #fff3d6;
}

.status-sold {
    color: #a52e3b;
    background: #fde8e9;
}

.status-unknown {
    color: #475569;
    background: #e9eef4;
}

[data-testid="stDataFrame"] {
    overflow: hidden;
    border: 1px solid var(--border);
    border-radius: 12px;
}

[data-testid="stImage"] img {
    border-radius: 10px;
}

hr {
    border-color: var(--border);
}

@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"] {
        padding: 1.25rem 1rem 2rem;
    }
}
</style>
"""


def apply_global_styles():
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)
