"""
app.py
------
Streamlit UI for the PDF Referral Information Extractor.

Layout:
  1. Title
  2. Upload PDF
  3. Extract button
  4. JSON Viewer
  5. Pretty Field Cards
  6. Download JSON button
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utils import configure_logging, load_env

load_env()
configure_logging(logging.INFO)

from src.parser import result_to_cards
from src.services.referral_service import process_referral_pdf

# ── page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="PDF Referral Extractor",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .main { background: #f8f9fb; }

    .title-block {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 60%, #0f3460 100%);
        border-radius: 16px;
        padding: 2rem 2.5rem;
        margin-bottom: 1.5rem;
        color: white;
    }
    .title-block h1 { margin: 0; font-size: 2rem; font-weight: 700; }
    .title-block p  { margin: 0.4rem 0 0; opacity: 0.75; font-size: 1rem; }

    .field-card {
        background: white;
        border-radius: 10px;
        padding: 0.75rem 1rem;
        margin-bottom: 0.5rem;
        box-shadow: 0 1px 4px rgba(0,0,0,0.07);
        border-left: 4px solid #4a7cf7;
    }
    .field-card.null-card { border-left-color: #d1d9e6; opacity: 0.65; }
    .field-label {
        font-size: 0.68rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #6b7a99;
        margin-bottom: 0.15rem;
    }
    .field-value {
        font-size: 0.97rem;
        font-weight: 500;
        color: #1a1a2e;
        word-break: break-word;
    }
    .field-value.null-val { color: #a0aabb; font-style: italic; }

    .section-header {
        font-size: 1.05rem;
        font-weight: 700;
        color: #1a1a2e;
        margin: 1.2rem 0 0.6rem;
        padding-bottom: 0.35rem;
        border-bottom: 2px solid #e8ecf2;
    }

    .stat-row { display: flex; gap: 0.7rem; flex-wrap: wrap; margin-bottom: 1rem; }
    .stat-pill {
        background: white;
        border: 1px solid #dde3ef;
        border-radius: 8px;
        padding: 0.4rem 0.85rem;
        font-size: 0.8rem;
        color: #4a5568;
    }
    .stat-pill b { color: #1a1a2e; }

    div[data-testid="stVerticalBlock"] > div:first-child { padding-top: 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ── session state ─────────────────────────────────────────────────────────────
if "result" not in st.session_state:
    st.session_state.result = None
if "cards" not in st.session_state:
    st.session_state.cards = []
if "export_json" not in st.session_state:
    st.session_state.export_json = ""

# ─────────────────────────────────────────────────────────────────────────────
# 1. TITLE
# ─────────────────────────────────────────────────────────────────────────────
st.markdown(
    """
    <div class="title-block">
        <h1>📄 PDF Referral Extractor</h1>
        <p>Upload an unstructured referral PDF — Amazon Nova Pro extracts every field into the exact API schema.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# 2. UPLOAD PDF
# ─────────────────────────────────────────────────────────────────────────────
uploaded_file = st.file_uploader(
    "Upload Referral PDF",
    type=["pdf"],
    label_visibility="collapsed",
    help="Drag and drop or click to browse. Only PDF files are accepted.",
)

if uploaded_file:
    st.success(
        f"📎 **{uploaded_file.name}** ({uploaded_file.size / 1024:.1f} KB) — ready to extract"
    )

# ─────────────────────────────────────────────────────────────────────────────
# 3. EXTRACT BUTTON
# ─────────────────────────────────────────────────────────────────────────────
extract_clicked = st.button(
    "⚡ Extract Information",
    type="primary",
    disabled=(uploaded_file is None),
    use_container_width=True,
)

if extract_clicked and uploaded_file is not None:
    with st.spinner("Reading PDF and calling Amazon Nova Pro — typically 10–30 s…"):
        try:
            file_bytes = uploaded_file.read()
            result     = process_referral_pdf(file_bytes)
            cards      = result_to_cards(result)
            export_str = json.dumps(result.to_export_dict(), indent=2, ensure_ascii=False)

            st.session_state.result      = result
            st.session_state.cards       = cards
            st.session_state.export_json = export_str
            st.success("✅ Extraction complete!")

        except ValueError as exc:
            st.error(f"**PDF Error:** {exc}")
            st.stop()
        except EnvironmentError as exc:
            st.error(f"**Configuration Error:** {exc}")
            st.stop()
        except RuntimeError as exc:
            st.error(f"**Extraction Error:** {exc}")
            st.stop()
        except Exception as exc:
            st.error(f"**Unexpected Error:** {exc}")
            st.stop()

# ─────────────────────────────────────────────────────────────────────────────
# 4 + 5 + 6 — Results
# ─────────────────────────────────────────────────────────────────────────────
if st.session_state.result is not None:
    cards = st.session_state.cards

    # stats
    total    = len(cards)
    filled   = sum(1 for c in cards if not c["is_null"])
    nulls    = total - filled

    st.markdown(
        f"""
        <div class="stat-row">
            <div class="stat-pill">🗂️ <b>{total}</b> fields</div>
            <div class="stat-pill">✅ <b>{filled}</b> extracted</div>
            <div class="stat-pill">⬜ <b>{nulls}</b> not found</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_json, col_cards = st.columns([1, 1], gap="large")

    # ── 4. JSON VIEWER ────────────────────────────────────────────────────────
    with col_json:
        st.markdown(
            '<div class="section-header">🔍 JSON Output</div>',
            unsafe_allow_html=True,
        )
        st.json(json.loads(st.session_state.export_json))

    # ── 5. FIELD CARDS ────────────────────────────────────────────────────────
    with col_cards:
        st.markdown(
            '<div class="section-header">🃏 Extracted Fields</div>',
            unsafe_allow_html=True,
        )

        # Toggle to hide null / not-found fields
        hide_nulls = st.checkbox("Hide empty fields", value=False)

        for card in cards:
            if hide_nulls and card["is_null"]:
                continue

            card_class  = "field-card null-card" if card["is_null"] else "field-card"
            value_class = "field-value null-val"  if card["is_null"] else "field-value"

            st.markdown(
                f"""
                <div class="{card_class}">
                    <div class="field-label">{card["label"]}</div>
                    <div class="{value_class}">{card["value"]}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ── 6. DOWNLOAD ───────────────────────────────────────────────────────────
    st.markdown("---")
    st.download_button(
        label="⬇️ Download JSON",
        data=st.session_state.export_json,
        file_name="referral_extraction.json",
        mime="application/json",
        use_container_width=True,
        type="primary",
    )
