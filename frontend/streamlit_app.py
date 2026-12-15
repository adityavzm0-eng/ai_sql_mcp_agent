"""Premium Black AI SQL QUERY WRITER Dashboard (Pure Black #000000 + Neon Purple/Blue/Cyan + Black SQL Editor & Black Tables)."""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.llm_agent import AgentResponse, GeminiMCPAgent
from configuration.settings import AppSettings, get_settings
from mcp_client.client import MultiMCPClient

st.set_page_config(
    page_title="AI SQL QUERY WRITER • Developer SQL Copilot",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Pure Black (#000000) + Charcoal (#0B0C12 / #12141E) + Neon Purple/Blue/Cyan Stylesheet
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&family=Space+Grotesk:wght@700;800&display=swap');

    :root {
        --bg-black: #000000;
        --card-charcoal: #0B0C12;
        --card-elevated: #12141E;
        --border-gray: #262938;
        --purple: #8B5CF6;
        --blue: #3B82F6;
        --cyan: #06B6D4;
        --text-white: #FFFFFF;
        --text-gray: #E2E8F0;
    }

    html, body, .stApp {
        font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
        background-color: #000000 !important;
        color: #FFFFFF !important;
        font-size: 17px !important;
    }

    [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(circle at 12% 4%, rgba(139, 92, 246, 0.16), transparent 34%),
            radial-gradient(circle at 88% 8%, rgba(6, 182, 212, 0.14), transparent 32%),
            #000000 !important;
        color: #FFFFFF !important;
    }

    [data-testid="stHeader"] {
        background: rgba(0, 0, 0, 0.85) !important;
        backdrop-filter: blur(12px) !important;
        border-bottom: 1px solid rgba(139, 92, 246, 0.28) !important;
    }

    [data-testid="stBottom"], [data-testid="stBottom"] > div {
        background: linear-gradient(180deg, rgba(0, 0, 0, 0) 0%, rgba(0, 0, 0, 0.96) 24%, #000000 100%) !important;
    }

    .block-container {
        padding-top: 1.35rem !important;
        padding-bottom: 2.8rem !important;
        max-width: 1360px !important;
    }

    /* Extra Bold & Large Typography */
    h1, h2, h3, h4 {
        font-family: 'Space Grotesk', 'Plus Jakarta Sans', sans-serif !important;
        color: #FFFFFF !important;
        font-weight: 800 !important;
        letter-spacing: -0.02em;
    }
    h2 { font-size: 1.75rem !important; }
    h3 { font-size: 1.48rem !important; }
    h4 { font-size: 1.24rem !important; }

    p, li, span, label, .stMarkdown {
        color: #FFFFFF;
        font-size: 1.05rem;
        line-height: 1.58;
    }
    .stCaption, [data-testid="stCaptionContainer"] {
        color: #CBD5E1 !important;
        font-size: 0.98rem !important;
        font-weight: 600 !important;
    }

    /* Sidebar (Pure Black) */
    [data-testid="stSidebar"] {
        background: #000000 !important;
        border-right: 1.5px solid rgba(139, 92, 246, 0.38) !important;
        box-shadow: 6px 0 30px rgba(0, 0, 0, 0.8);
    }
    [data-testid="stSidebar"] > div:first-child {
        background: #000000 !important;
    }
    [data-testid="stSidebar"] .block-container {
        padding-top: 1.1rem !important;
    }

    .sidebar-brand {
        background: linear-gradient(135deg, #0B0C12 0%, #12141E 100%);
        border: 1.5px solid rgba(139, 92, 246, 0.60);
        border-radius: 16px;
        padding: 16px 18px;
        margin-bottom: 16px;
        box-shadow: 0 0 24px rgba(139, 92, 246, 0.20);
    }
    .sidebar-brand-title {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.62rem;
        font-weight: 800;
        color: #FFFFFF !important;
        margin: 0;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    .sidebar-brand-sub {
        font-size: 0.96rem;
        font-weight: 600;
        color: #CBD5E1 !important;
        margin-top: 6px;
    }

    /* Attractive Upload Card in Sidebar */
    [data-testid="stFileUploader"] label p {
        font-size: 1.08rem !important;
        font-weight: 800 !important;
        color: #FFFFFF !important;
    }
    [data-testid="stFileUploaderDropzone"] {
        background: linear-gradient(145deg, #07080D, #0E101A) !important;
        border: 2px dashed rgba(6, 182, 212, 0.72) !important;
        border-radius: 16px !important;
        padding: 18px !important;
        transition: all 0.25s ease !important;
        box-shadow: 0 0 22px rgba(6, 182, 212, 0.14);
    }
    [data-testid="stFileUploaderDropzone"]:hover {
        border-color: #8B5CF6 !important;
        box-shadow: 0 0 28px rgba(139, 92, 246, 0.35) !important;
        transform: translateY(-2px);
    }
    [data-testid="stFileUploaderDropzone"] * {
        color: #FFFFFF !important;
    }
    [data-testid="stFileUploaderDropzone"] button {
        background: linear-gradient(135deg, #8B5CF6, #3B82F6, #06B6D4) !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 800 !important;
        font-size: 0.98rem !important;
        padding: 0.5rem 1rem !important;
    }

    /* Sidebar File Cards */
    .file-card {
        background: linear-gradient(135deg, #0B0C12 0%, #12141E 100%);
        border: 1.5px solid rgba(59, 130, 246, 0.50);
        border-radius: 14px;
        padding: 14px 16px;
        margin-bottom: 10px;
        transition: all 0.22s ease;
        box-shadow: 0 6px 20px rgba(0, 0, 0, 0.55);
    }
    .file-card:hover {
        border-color: #06B6D4;
        box-shadow: 0 0 22px rgba(6, 182, 212, 0.30);
        transform: translateX(4px);
    }
    .file-card-top {
        font-family: 'Space Grotesk', sans-serif;
        font-weight: 800;
        font-size: 1.06rem;
        color: #FFFFFF;
        word-break: break-word;
    }
    .file-card-meta {
        margin-top: 8px;
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        font-size: 0.9rem;
    }
    .mini-tag {
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(139, 92, 246, 0.22);
        border: 1px solid rgba(139, 92, 246, 0.60);
        color: #FFFFFF;
        font-weight: 700;
    }
    .mini-tag-cyan {
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(6, 182, 212, 0.20);
        border: 1px solid rgba(6, 182, 212, 0.60);
        color: #FFFFFF;
        font-weight: 700;
    }

    /* Glowing Green MCP Indicator */
    @keyframes pulseGlow {
        0% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.85); }
        70% { box-shadow: 0 0 0 10px rgba(16, 185, 129, 0); }
        100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
    }
    .mcp-status-card {
        background: #080A0F;
        border: 1.5px solid #10B981;
        border-radius: 14px;
        padding: 12px 16px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 12px;
        box-shadow: 0 0 22px rgba(16, 185, 129, 0.25);
    }
    .mcp-status-offline {
        border-color: #EC4899;
        box-shadow: 0 0 22px rgba(236, 72, 153, 0.22);
    }
    .mcp-dot {
        width: 12px;
        height: 12px;
        border-radius: 50%;
        background: #10B981;
        display: inline-block;
        margin-right: 10px;
        box-shadow: 0 0 12px #10B981;
        animation: pulseGlow 2s infinite;
    }
    .mcp-dot-offline {
        background: #EC4899;
        box-shadow: 0 0 12px #EC4899;
        animation: none;
    }

    /* Hero Section */
    @keyframes float3D {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-7px); }
    }
    .saas-hero {
        position: relative;
        overflow: hidden;
        border-radius: 22px;
        padding: 32px 36px;
        margin-bottom: 20px;
        background: linear-gradient(135deg, #07080D 0%, #0D0F18 58%, #131124 100%);
        border: 1.5px solid rgba(139, 92, 246, 0.62);
        box-shadow:
            0 20px 50px rgba(0, 0, 0, 0.85),
            0 0 36px rgba(139, 92, 246, 0.22);
    }
    .hero-flex {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 28px;
    }
    .hero-left { flex: 1.35; min-width: 0; }
    .hero-right {
        flex: 0.65;
        display: flex;
        align-items: center;
        justify-content: center;
        animation: float3D 4.5s ease-in-out infinite;
    }
    .hero-eyebrow {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 7px 16px;
        border-radius: 999px;
        background: linear-gradient(90deg, rgba(139, 92, 246, 0.28), rgba(6, 182, 212, 0.24));
        border: 1.5px solid rgba(6, 182, 212, 0.68);
        color: #FFFFFF;
        font-size: 0.9rem;
        font-weight: 800;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 14px;
    }
    .hero-title {
        font-family: 'Space Grotesk', sans-serif !important;
        font-size: clamp(3rem, 5.4vw, 4.6rem) !important;
        font-weight: 800 !important;
        line-height: 1.02 !important;
        margin: 0 !important;
        background: linear-gradient(90deg, #FFFFFF 0%, #38BDF8 38%, #A78BFA 72%, #06B6D4 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        letter-spacing: -0.03em !important;
        filter: drop-shadow(0 0 24px rgba(139, 92, 246, 0.35));
    }
    .hero-subtitle {
        font-size: 1.34rem !important;
        font-weight: 600 !important;
        color: #F1F5F9 !important;
        margin-top: 12px;
        margin-bottom: 20px;
    }
    .badge-row {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        align-items: center;
    }
    .file-badge {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 8px 16px;
        border-radius: 999px;
        font-size: 0.96rem;
        font-weight: 700;
        color: #FFFFFF;
        background: linear-gradient(135deg, rgba(59, 130, 246, 0.26), rgba(139, 92, 246, 0.28));
        border: 1.5px solid rgba(6, 182, 212, 0.65);
        box-shadow: 0 0 16px rgba(6, 182, 212, 0.22);
    }
    .file-badge-empty {
        background: rgba(139, 92, 246, 0.16);
        border: 1.5px solid rgba(236, 72, 153, 0.65);
        color: #FFFFFF;
    }

    /* Black Gradient KPI Cards */
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
        margin-bottom: 20px;
    }
    .kpi-card {
        background: linear-gradient(145deg, #07080D 0%, #10121C 100%);
        border: 1.5px solid rgba(139, 92, 246, 0.45);
        border-radius: 18px;
        padding: 18px 20px;
        transition: all 0.22s ease;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.7), 0 0 18px rgba(139, 92, 246, 0.10);
    }
    .kpi-card:hover {
        transform: translateY(-3px);
        border-color: #06B6D4;
        box-shadow: 0 0 26px rgba(6, 182, 212, 0.28);
    }
    .kpi-label {
        font-size: 0.94rem;
        font-weight: 800;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #E2E8F0;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .kpi-value {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 2.15rem;
        font-weight: 800;
        margin-top: 6px;
        color: #FFFFFF;
    }

    /* Wide Search Bar with Purple-Blue Glowing Border */
    .search-shell {
        background: #07080D;
        border: 1.5px solid rgba(139, 92, 246, 0.58);
        border-radius: 18px;
        padding: 16px 18px 8px 18px;
        margin-bottom: 18px;
        box-shadow: 0 0 28px rgba(59, 130, 246, 0.18), 0 0 18px rgba(139, 92, 246, 0.16);
    }
    .search-label {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.06rem;
        font-weight: 800;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        color: #38BDF8;
        margin-bottom: 10px;
    }

    /* Pure Black Inputs & Selects */
    [data-testid="stTextInput"] input {
        background: #000000 !important;
        color: #FFFFFF !important;
        border: 2px solid rgba(139, 92, 246, 0.72) !important;
        border-radius: 14px !important;
        padding: 14px 18px !important;
        font-size: 1.1rem !important;
        font-weight: 600 !important;
        min-height: 54px !important;
        box-shadow: 0 0 18px rgba(59, 130, 246, 0.18) !important;
    }
    [data-testid="stTextInput"] input:focus {
        border-color: #06B6D4 !important;
        box-shadow: 0 0 24px rgba(6, 182, 212, 0.42) !important;
    }
    [data-testid="stTextInput"] input::placeholder {
        color: #CBD5E1 !important;
        font-size: 1.05rem !important;
    }
    .stSelectbox label p {
        font-size: 1.04rem !important;
        font-weight: 800 !important;
        color: #FFFFFF !important;
    }
    .stSelectbox div[data-baseweb="select"] > div {
        background-color: #07080D !important;
        color: #FFFFFF !important;
        border: 1.5px solid rgba(59, 130, 246, 0.60) !important;
        border-radius: 12px !important;
        font-size: 1.02rem !important;
        min-height: 48px !important;
    }

    /* Colorful Gradient Buttons */
    .stButton > button {
        background: linear-gradient(135deg, #8B5CF6 0%, #3B82F6 52%, #06B6D4 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 14px !important;
        font-family: 'Space Grotesk', sans-serif !important;
        font-weight: 800 !important;
        font-size: 1.08rem !important;
        min-height: 54px !important;
        padding: 0.72rem 1.3rem !important;
        box-shadow: 0 0 22px rgba(139, 92, 246, 0.42) !important;
        transition: all 0.22s ease !important;
    }
    .stButton > button:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 0 30px rgba(6, 182, 212, 0.58) !important;
        filter: brightness(1.1);
    }
    [data-testid="stSidebar"] .stButton > button,
    [data-testid="stHorizontalBlock"] > div:nth-child(3) .stButton > button {
        background: linear-gradient(135deg, #EC4899 0%, #8B5CF6 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        min-height: 52px !important;
        font-size: 1.04rem !important;
        box-shadow: 0 0 20px rgba(236, 72, 153, 0.35) !important;
    }
    [data-testid="stSidebar"] .stButton > button:hover,
    [data-testid="stHorizontalBlock"] > div:nth-child(3) .stButton > button:hover {
        box-shadow: 0 0 28px rgba(236, 72, 153, 0.58) !important;
    }

    /* Black/Charcoal Expanders */
    [data-testid="stExpander"] {
        background: #07080D !important;
        border: 1.5px solid rgba(59, 130, 246, 0.45) !important;
        border-radius: 16px !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.65) !important;
        margin-bottom: 14px !important;
    }
    [data-testid="stExpander"] details,
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] > div {
        background: #07080D !important;
        color: #FFFFFF !important;
    }
    [data-testid="stExpander"] summary p {
        font-family: 'Space Grotesk', sans-serif !important;
        font-size: 1.15rem !important;
        font-weight: 800 !important;
        color: #FFFFFF !important;
    }

    /* PURE BLACK SQL CODE EDITOR & SYNTAX HIGHLIGHTING (NEVER WHITE) */
    .sql-editor-frame {
        background: #000000;
        border: 1.5px solid rgba(139, 92, 246, 0.65);
        border-radius: 14px;
        overflow: hidden;
        margin-top: 10px;
        margin-bottom: 6px;
        box-shadow: 0 0 24px rgba(139, 92, 246, 0.20);
    }
    .sql-editor-bar {
        background: #0B0C12;
        border-bottom: 1px solid #262938;
        padding: 9px 14px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 0.88rem;
        font-weight: 800;
        letter-spacing: 0.06em;
        color: #38BDF8;
    }
    .sql-dots {
        display: inline-flex;
        gap: 6px;
        align-items: center;
    }
    .sql-dot-p { width: 10px; height: 10px; border-radius: 50%; background: #8B5CF6; display: inline-block; }
    .sql-dot-b { width: 10px; height: 10px; border-radius: 50%; background: #3B82F6; display: inline-block; }
    .sql-dot-c { width: 10px; height: 10px; border-radius: 50%; background: #06B6D4; display: inline-block; }

    pre, code,
    [data-testid="stCode"],
    [data-testid="stCode"] > div,
    [data-testid="stCode"] pre,
    [data-testid="stCodeBlock"],
    [data-testid="stCodeBlock"] > div,
    [data-testid="stCodeBlock"] pre {
        background-color: #000000 !important;
        background: #000000 !important;
        color: #FFFFFF !important;
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 1.02rem !important;
        line-height: 1.6 !important;
    }
    [data-testid="stCode"], [data-testid="stCodeBlock"] {
        border: 1.5px solid rgba(6, 182, 212, 0.52) !important;
        border-radius: 14px !important;
        box-shadow: 0 0 24px rgba(6, 182, 212, 0.16) !important;
    }
    [data-testid="stCode"] button, [data-testid="stCodeBlock"] button {
        background: #12141E !important;
        color: #FFFFFF !important;
        border: 1px solid rgba(139, 92, 246, 0.55) !important;
        border-radius: 8px !important;
    }
    [data-testid="stCode"] button:hover, [data-testid="stCodeBlock"] button:hover {
        background: #8B5CF6 !important;
        color: #FFFFFF !important;
    }
    /* Colorful SQL syntax highlighting tokens on pure black */
    pre code .token.keyword { color: #C084FC !important; font-weight: 700 !important; }
    pre code .token.function { color: #38BDF8 !important; font-weight: 700 !important; }
    pre code .token.string { color: #34D399 !important; }
    pre code .token.number { color: #F472B6 !important; }
    pre code .token.operator { color: #06B6D4 !important; }
    pre code .token.punctuation { color: #94A3B8 !important; }

    /* PURE BLACK DATA TABLES (ZERO WHITE BACKGROUNDS) */
    .bw-table-card {
        background: #000000;
        border: 1.5px solid rgba(59, 130, 246, 0.52);
        border-radius: 14px;
        overflow: hidden;
        margin-top: 10px;
        margin-bottom: 10px;
        box-shadow: 0 0 24px rgba(59, 130, 246, 0.16);
    }
    .bw-table-headbar {
        background: #0B0C12;
        border-bottom: 1px solid #262938;
        padding: 9px 14px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 0.9rem;
        font-weight: 800;
        color: #FFFFFF;
    }
    .bw-table-scroll {
        max-height: 360px;
        overflow: auto;
        background: #000000;
    }
    table.bw-table {
        width: 100%;
        border-collapse: collapse;
        background: #000000;
        color: #FFFFFF;
        font-size: 1rem;
    }
    table.bw-table thead th {
        position: sticky;
        top: 0;
        z-index: 2;
        background: #0E101A;
        color: #FFFFFF;
        font-family: 'Space Grotesk', sans-serif;
        font-weight: 800;
        font-size: 1.02rem;
        text-align: left;
        padding: 12px 14px;
        border-bottom: 2px solid #8B5CF6;
        border-right: 1px solid #262938;
        white-space: nowrap;
    }
    table.bw-table tbody tr {
        background: #000000;
        transition: background 0.16s ease;
    }
    table.bw-table tbody tr:nth-child(even) {
        background: #08090F;
    }
    table.bw-table tbody tr:hover,
    table.bw-table tbody tr:focus-within {
        background: linear-gradient(90deg, rgba(139, 92, 246, 0.26), rgba(6, 182, 212, 0.22)) !important;
    }
    table.bw-table tbody td {
        padding: 11px 14px;
        color: #F8FAFC;
        border-bottom: 1px solid #262938;
        border-right: 1px solid #262938;
        font-size: 0.99rem;
        font-weight: 500;
    }

    /* Chat Message Cards (Black/Charcoal with Neon Borders) */
    @keyframes msgFadeSlide {
        from { opacity: 0; transform: translateY(10px); }
        to { opacity: 1; transform: translateY(0); }
    }
    [data-testid="stChatMessage"] {
        animation: msgFadeSlide 0.30s ease-out;
        border-radius: 18px !important;
        padding: 18px 22px !important;
        margin-bottom: 16px !important;
        background: #07080D !important;
        border: 1.5px solid rgba(139, 92, 246, 0.42) !important;
        box-shadow: 0 10px 28px rgba(0, 0, 0, 0.75) !important;
    }
    [data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li {
        font-size: 1.08rem !important;
        line-height: 1.62 !important;
        color: #FFFFFF !important;
    }
    [data-testid="stChatMessage"]:has(.msg-role-user) {
        background: linear-gradient(135deg, #090C16 0%, #111326 100%) !important;
        border: 1.5px solid rgba(59, 130, 246, 0.65) !important;
        border-left: 5px solid #3B82F6 !important;
    }
    [data-testid="stChatMessage"]:has(.msg-role-assistant) {
        background: linear-gradient(135deg, #05060A 0%, #0C0E17 100%) !important;
        border: 1.5px solid rgba(6, 182, 212, 0.55) !important;
        border-left: 5px solid #06B6D4 !important;
    }

    /* Fixed Bottom Pure-Black Chat Input with Glowing Neon Purple & Cyan Border */
    [data-testid="stChatInput"] {
        background: linear-gradient(135deg, #8B5CF6, #3B82F6, #06B6D4) !important;
        padding: 2.5px !important;
        border-radius: 18px !important;
        box-shadow: 0 0 32px rgba(139, 92, 246, 0.45), 0 0 22px rgba(6, 182, 212, 0.32) !important;
    }
    [data-testid="stChatInput"] > div {
        background: #000000 !important;
        border-radius: 16px !important;
        padding: 8px 14px !important;
        border: none !important;
    }
    [data-testid="stChatInput"] textarea {
        background: #000000 !important;
        color: #FFFFFF !important;
        font-size: 1.14rem !important;
        font-weight: 600 !important;
        min-height: 54px !important;
        border: none !important;
    }
    [data-testid="stChatInput"] textarea::placeholder {
        color: #E2E8F0 !important;
        font-size: 1.10rem !important;
        opacity: 0.9 !important;
    }
    [data-testid="stChatInputSubmitButton"] {
        background: linear-gradient(135deg, #8B5CF6 0%, #3B82F6 52%, #06B6D4 100%) !important;
        color: #FFFFFF !important;
        border-radius: 14px !important;
        width: 48px !important;
        height: 48px !important;
        box-shadow: 0 0 20px rgba(6, 182, 212, 0.50) !important;
        transition: all 0.2s ease !important;
    }
    [data-testid="stChatInputSubmitButton"]:hover {
        transform: scale(1.07) !important;
        box-shadow: 0 0 26px rgba(139, 92, 246, 0.65) !important;
    }
    [data-testid="stChatInputSubmitButton"] svg {
        fill: #FFFFFF !important;
        color: #FFFFFF !important;
        width: 22px !important;
        height: 22px !important;
    }

    /* Empty Onboarding Banner */
    .empty-cta-card {
        background: linear-gradient(135deg, #07080D 0%, #11121D 100%);
        border: 1.5px solid rgba(139, 92, 246, 0.60);
        border-radius: 18px;
        padding: 24px 28px;
        margin-bottom: 18px;
        box-shadow: 0 0 26px rgba(139, 92, 246, 0.18);
    }
    .empty-cta-title {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 1.4rem;
        font-weight: 800;
        color: #FFFFFF;
        margin-bottom: 8px;
    }
    .empty-cta-desc {
        font-size: 1.06rem;
        color: #E2E8F0;
        line-height: 1.55;
    }

    hr {
        border-color: rgba(139, 92, 246, 0.30) !important;
    }

    @media (max-width: 1024px) {
        .hero-flex { flex-direction: column; text-align: left; }
        .hero-right { width: 100%; max-width: 260px; }
        .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        .saas-hero { padding: 24px 22px; }
    }
    @media (max-width: 640px) {
        .kpi-grid { grid-template-columns: 1fr; }
        .hero-title { font-size: 2.3rem !important; }
        .hero-subtitle { font-size: 1.06rem !important; }
        .block-container { padding-left: 0.9rem !important; padding-right: 0.9rem !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 3D Neon SQL Database Cylinder + Floating SQL Code Symbol SVG (flattened HTML-safe)
_RAW_HERO_SVG = """
<svg viewBox="0 0 300 240" width="275" height="220" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="3D Glowing SQL Database Illustration">
<defs>
<radialGradient id="ambientGlow" cx="50%" cy="50%" r="50%">
<stop offset="0%" stop-color="#06B6D4" stop-opacity="0.48"/>
<stop offset="55%" stop-color="#8B5CF6" stop-opacity="0.25"/>
<stop offset="100%" stop-color="#000000" stop-opacity="0"/>
</radialGradient>
<linearGradient id="cylBody" x1="0%" y1="0%" x2="100%" y2="0%">
<stop offset="0%" stop-color="#0B0C16"/>
<stop offset="32%" stop-color="#3B82F6"/>
<stop offset="70%" stop-color="#8B5CF6"/>
<stop offset="100%" stop-color="#090A12"/>
</linearGradient>
<linearGradient id="cylTop" x1="0%" y1="0%" x2="100%" y2="100%">
<stop offset="0%" stop-color="#67E8F9"/>
<stop offset="50%" stop-color="#38BDF8"/>
<stop offset="100%" stop-color="#8B5CF6"/>
</linearGradient>
<linearGradient id="ringGlow" x1="0%" y1="0%" x2="100%" y2="0%">
<stop offset="0%" stop-color="#06B6D4"/>
<stop offset="50%" stop-color="#8B5CF6"/>
<stop offset="100%" stop-color="#3B82F6"/>
</linearGradient>
<linearGradient id="badgeBg" x1="0%" y1="0%" x2="100%" y2="100%">
<stop offset="0%" stop-color="#05060A"/>
<stop offset="100%" stop-color="#1E1044"/>
</linearGradient>
<filter id="neonShadow" x="-25%" y="-25%" width="150%" height="150%">
<feDropShadow dx="0" dy="6" stdDeviation="8" flood-color="#06B6D4" flood-opacity="0.55"/>
</filter>
<filter id="purpleShadow" x="-25%" y="-25%" width="150%" height="150%">
<feDropShadow dx="0" dy="6" stdDeviation="7" flood-color="#8B5CF6" flood-opacity="0.60"/>
</filter>
</defs>
<circle cx="145" cy="128" r="108" fill="url(#ambientGlow)"/>
<ellipse cx="132" cy="138" rx="112" ry="34" fill="none" stroke="url(#ringGlow)" stroke-width="1.8" stroke-dasharray="6 6" opacity="0.75" transform="rotate(-12 132 138)"/>
<path d="M 52 152 L 52 186 A 80 24 0 0 0 212 186 L 212 152 Z" fill="url(#cylBody)" stroke="#38BDF8" stroke-width="1.6"/>
<ellipse cx="132" cy="152" rx="80" ry="24" fill="#0B0C14" stroke="#06B6D4" stroke-width="1.6"/>
<path d="M 52 110 L 52 144 A 80 24 0 0 0 212 144 L 212 110 Z" fill="url(#cylBody)" stroke="#8B5CF6" stroke-width="1.6"/>
<ellipse cx="132" cy="110" rx="80" ry="24" fill="#0B0C14" stroke="#A78BFA" stroke-width="1.6"/>
<path d="M 52 68 L 52 102 A 80 24 0 0 0 212 102 L 212 68 Z" fill="url(#cylBody)" stroke="#06B6D4" stroke-width="1.8" filter="url(#neonShadow)"/>
<ellipse cx="132" cy="68" rx="80" ry="24" fill="url(#cylTop)" stroke="#FFFFFF" stroke-width="1.8"/>
<ellipse cx="132" cy="66" rx="54" ry="13" fill="none" stroke="#FFFFFF" stroke-opacity="0.50" stroke-width="1.4"/>
<circle cx="76" cy="92" r="4" fill="#67E8F9"/>
<circle cx="92" cy="96" r="4" fill="#A78BFA"/>
<circle cx="76" cy="134" r="4" fill="#67E8F9"/>
<circle cx="92" cy="138" r="4" fill="#3B82F6"/>
<circle cx="76" cy="176" r="4" fill="#67E8F9"/>
<circle cx="92" cy="180" r="4" fill="#38BDF8"/>
<g filter="url(#purpleShadow)">
<rect x="156" y="20" width="126" height="68" rx="14" fill="url(#badgeBg)" stroke="url(#ringGlow)" stroke-width="2.2"/>
<text x="172" y="47" font-family="JetBrains Mono, monospace" font-size="13" font-weight="700" fill="#38BDF8">&lt;SQL /&gt;</text>
<text x="172" y="72" font-family="Space Grotesk, sans-serif" font-size="23" font-weight="800" fill="#FFFFFF">SELECT *</text>
</g>
<circle cx="36" cy="76" r="5" fill="#06B6D4"/>
<circle cx="258" cy="156" r="6" fill="#8B5CF6"/>
<circle cx="242" cy="196" r="4" fill="#3B82F6"/>
</svg>
"""
HERO_3D_SQL_SVG = "".join(line.strip() for line in _RAW_HERO_SVG.splitlines() if line.strip())


def _render_black_table(df: pd.DataFrame, title: str = "Data Table") -> None:
    """Render a DataFrame as a pure-black (#000000) HTML table with bold white headers and purple/cyan row hover."""
    if df is None or (df.empty and len(df.columns) == 0):
        return

    headers_html = "".join(f"<th>{html.escape(str(col))}</th>" for col in df.columns)
    rows_html_parts: List[str] = []
    for _, row in df.iterrows():
        cells = "".join(
            f"<td>{html.escape('' if pd.isna(val) else str(val))}</td>"
            for val in row.tolist()
        )
        rows_html_parts.append(f"<tr>{cells}</tr>")

    body_html = "".join(rows_html_parts) if rows_html_parts else (
        f'<tr><td colspan="{max(1, len(df.columns))}" style="text-align:center;color:#CBD5E1;">0 rows returned</td></tr>'
    )
    table_html = (
        '<div class="bw-table-card">'
        f'<div class="bw-table-headbar"><span>⚡ {html.escape(title)}</span>'
        f'<span style="color:#38BDF8;">{len(df)} row(s) • {len(df.columns)} col(s)</span></div>'
        '<div class="bw-table-scroll">'
        '<table class="bw-table">'
        f'<thead><tr>{headers_html}</tr></thead>'
        f'<tbody>{body_html}</tbody>'
        '</table>'
        '</div>'
        '</div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _render_black_sql(sql_query: str) -> None:
    """Render SQL inside a pure-black dark-code-editor frame with colorful syntax highlighting."""
    if not sql_query:
        return
    bar_html = (
        '<div class="sql-editor-frame">'
        '<div class="sql-editor-bar">'
        '<span class="sql-dots"><span class="sql-dot-p"></span><span class="sql-dot-b"></span><span class="sql-dot-c"></span>'
        '<span style="margin-left:8px;">SQL QUERY OUTPUT</span></span>'
        '<span style="color:#A78BFA;">READ-ONLY • SQLITE</span>'
        '</div>'
        '</div>'
    )
    st.markdown(bar_html, unsafe_allow_html=True)
    st.code(sql_query, language="sql")


@st.cache_resource(show_spinner=False)
def _get_shared_mcp_client() -> MultiMCPClient:
    """Create one shared MultiMCPClient per server process to avoid duplicate subprocesses on Render."""
    settings = get_settings()
    client = MultiMCPClient(
        settings=settings,
        server_definitions=settings.get_document_sql_server_definitions(),
    )
    statuses = client.connect_all()
    doc_status = statuses.get("document_sql")
    if not doc_status or doc_status.status != "connected":
        client.reconnect_server("document_sql")
    return client


def _init_state() -> None:
    if "settings" not in st.session_state:
        st.session_state.settings = get_settings()

    if "mcp_client" not in st.session_state:
        client = _get_shared_mcp_client()
        doc_status = client.get_server_statuses().get("document_sql")
        if doc_status and doc_status.status == "connected":
            client.call_tool("clear_active_document")
        st.session_state.mcp_client = client

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    if "doc_context_start_idx" not in st.session_state:
        st.session_state.doc_context_start_idx = 0

    if "active_files_signature" not in st.session_state:
        st.session_state.active_files_signature = None

    if "sheet_selections" not in st.session_state:
        st.session_state.sheet_selections = {}

    if "active_schema" not in st.session_state:
        st.session_state.active_schema = None

    if "search_results" not in st.session_state:
        st.session_state.search_results = None

    if "search_query_text" not in st.session_state:
        st.session_state.search_query_text = ""

    if "session_gemini_key" not in st.session_state:
        st.session_state.session_gemini_key = ""


def _sync_uploaded_files(uploaded_files: List[Any]) -> None:
    settings: AppSettings = st.session_state.settings
    client: MultiMCPClient = st.session_state.mcp_client

    doc_status = client.get_server_statuses().get("document_sql")
    if not doc_status or doc_status.status != "connected":
        client.reconnect_server("document_sql")

    if not uploaded_files:
        client.call_tool("clear_active_document")
        st.session_state.active_schema = None
        st.session_state.doc_context_start_idx = len(st.session_state.chat_messages)
        return

    uploads_dir = settings.project_root / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    file_specs: List[Dict[str, str]] = []
    for up in uploaded_files:
        safe_name = Path(up.name).name
        dest_path = uploads_dir / safe_name
        dest_path.write_bytes(up.getbuffer())
        chosen_sheet = st.session_state.sheet_selections.get(safe_name, "")
        file_specs.append({"file_path": safe_name, "sheet_name": chosen_sheet})

    res = client.call_tool("load_uploaded_documents", {"files_json": json.dumps(file_specs)})
    payload = res.parsed_json if isinstance(res.parsed_json, dict) else {}

    if payload.get("success"):
        st.session_state.active_schema = payload
        for tbl_meta in (payload.get("tables") or {}).values():
            fname = tbl_meta.get("file_name", "")
            if fname and tbl_meta.get("active_sheet"):
                st.session_state.sheet_selections[fname] = tbl_meta["active_sheet"]

        st.session_state.doc_context_start_idx = len(st.session_state.chat_messages)
        tables = payload.get("tables") or {}
        table_desc = ", ".join(f"`{t}` ({m['file_name']})" for t, m in tables.items())
        st.session_state.chat_messages.append(
            {
                "role": "assistant",
                "content": (
                    f"Loaded **{payload['file_count']} document(s)** → tables: {table_desc}. "
                    "Ask questions about any file, join across files, or use the Search bar above."
                ),
                "sql_query": "",
                "columns": [],
                "rows": [],
            }
        )
    else:
        st.session_state.active_schema = None
        st.error(payload.get("error", "Failed to load uploaded documents."))


def _clear_all_documents() -> None:
    client: MultiMCPClient = st.session_state.mcp_client
    client.call_tool("clear_active_document")
    st.session_state.active_schema = None
    st.session_state.active_files_signature = None
    st.session_state.sheet_selections = {}
    st.session_state.search_results = None
    st.session_state.doc_context_start_idx = len(st.session_state.chat_messages)


def _run_search(query_text: str) -> None:
    q = (query_text or "").strip()
    if not q:
        st.session_state.search_results = None
        return

    client: MultiMCPClient = st.session_state.mcp_client
    schema = st.session_state.active_schema
    has_doc = bool(schema and schema.get("loaded"))

    doc_matches: List[Dict[str, Any]] = []
    if has_doc:
        res = client.call_tool("search_uploaded_documents", {"query": q, "max_matches_per_table": 25})
        payload = res.parsed_json if isinstance(res.parsed_json, dict) else {}
        if payload.get("success"):
            doc_matches = payload.get("results", [])

    q_lower = q.lower()
    chat_matches: List[Dict[str, Any]] = []
    for idx, msg in enumerate(st.session_state.chat_messages, start=1):
        content = msg.get("content", "")
        sql_q = msg.get("sql_query", "")
        if q_lower in content.lower() or q_lower in sql_q.lower():
            chat_matches.append(
                {
                    "turn": idx,
                    "role": msg.get("role", "assistant"),
                    "content": content,
                    "sql_query": sql_q,
                }
            )

    st.session_state.search_results = {
        "query": q,
        "has_doc": has_doc,
        "doc_matches": doc_matches,
        "chat_matches": chat_matches,
    }


def _handle_user_question(question: str) -> None:
    settings: AppSettings = st.session_state.settings
    client: MultiMCPClient = st.session_state.mcp_client
    agent = GeminiMCPAgent(mcp_client=client, settings=settings)

    st.session_state.chat_messages.append(
        {"role": "user", "content": question, "sql_query": "", "columns": [], "rows": []}
    )

    start_idx = st.session_state.doc_context_start_idx
    doc_history = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.chat_messages[start_idx:-1]
    ]

    api_key = st.session_state.session_gemini_key or settings.gemini.api_key
    with st.spinner("⚡ Synthesizing SQL and querying uploaded documents via MCP..."):
        resp: AgentResponse = agent.run_document_question(
            question=question,
            chat_history=doc_history,
            api_key=api_key,
            model=settings.gemini.model,
        )

    if resp.success:
        st.session_state.chat_messages.append(
            {
                "role": "assistant",
                "content": resp.answer,
                "sql_query": resp.sql_query,
                "columns": resp.columns,
                "rows": resp.rows,
            }
        )
    else:
        st.session_state.chat_messages.append(
            {
                "role": "assistant",
                "content": f"⚠️ **Error:** {resp.error}",
                "sql_query": "",
                "columns": [],
                "rows": [],
            }
        )


def _file_icon(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".csv"):
        return "📄"
    if lower.endswith((".xlsx", ".xls")):
        return "📊"
    return "🗂️"


def _render_sidebar() -> None:
    settings: AppSettings = st.session_state.settings
    client: MultiMCPClient = st.session_state.mcp_client

    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand">'
            '<div class="sidebar-brand-title">⚡ Files &amp; Schema</div>'
            '<div class="sidebar-brand-sub">Upload CSV / Excel files to inspect tables &amp; query via MCP</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        uploaded_files = st.file_uploader(
            "📤 Upload CSV or Excel Datasets",
            type=["csv", "xlsx", "xls"],
            accept_multiple_files=True,
            help="Upload one or more CSV/Excel files to query individually or join together.",
        )

        if uploaded_files:
            sig = tuple((Path(f.name).name, f.size) for f in uploaded_files)
            if st.session_state.active_files_signature != sig:
                st.session_state.active_files_signature = sig
                _sync_uploaded_files(uploaded_files)
                st.rerun()

            schema = st.session_state.active_schema
            if schema and schema.get("tables"):
                sheet_changed = False
                for tbl_name, tbl_meta in schema["tables"].items():
                    avail_sheets = tbl_meta.get("available_sheets") or []
                    fname = tbl_meta.get("file_name", tbl_name)
                    if len(avail_sheets) > 1:
                        curr = tbl_meta.get("active_sheet") or avail_sheets[0]
                        chosen = st.selectbox(
                            f"📑 Sheet ({fname})",
                            avail_sheets,
                            index=avail_sheets.index(curr) if curr in avail_sheets else 0,
                            key=f"sheet_sel_{fname}",
                        )
                        if chosen != curr:
                            st.session_state.sheet_selections[fname] = chosen
                            sheet_changed = True
                if sheet_changed:
                    _sync_uploaded_files(uploaded_files)
                    st.rerun()
        elif st.session_state.active_schema is not None:
            _clear_all_documents()
            st.rerun()

        st.divider()

        schema = st.session_state.active_schema
        if schema and schema.get("loaded"):
            tables = schema.get("tables") or {}
            st.markdown(f"### 🗃️ Active Datasets ({len(tables)})")
            for tbl_name, tbl_meta in tables.items():
                fname = html.escape(str(tbl_meta.get("file_name", tbl_name)))
                icon = _file_icon(fname)
                safe_tbl = html.escape(str(tbl_name))
                row_cnt = tbl_meta.get("row_count", 0)
                col_cnt = tbl_meta.get("column_count", 0)

                st.markdown(
                    '<div class="file-card">'
                    f'<div class="file-card-top"><span>{icon} {fname}</span></div>'
                    '<div class="file-card-meta">'
                    f'<span class="mini-tag">🗄️ {safe_tbl}</span>'
                    f'<span class="mini-tag-cyan">{row_cnt} rows • {col_cnt} cols</span>'
                    '</div></div>',
                    unsafe_allow_html=True,
                )

                with st.expander(f"🧬 `{tbl_name}` Schema", expanded=(len(tables) == 1)):
                    col_df = pd.DataFrame(
                        [
                            {
                                "Column": c["column_name"],
                                "SQL Type": c["sqlite_type"],
                                "Python Type": c["pandas_dtype"],
                            }
                            for c in tbl_meta.get("columns", [])
                        ]
                    )
                    _render_black_table(col_df, title=f"{tbl_name} Schema")
        else:
            st.info("📂 Upload CSV or Excel files above to inspect their schema.")

        st.divider()

        statuses = client.get_server_statuses()
        mcp_status = statuses.get("document_sql")
        is_connected = bool(mcp_status and mcp_status.status == "connected")
        status_text = "MCP CONNECTED" if is_connected else (mcp_status.status.upper() if mcp_status else "OFFLINE")
        card_cls = "mcp-status-card" if is_connected else "mcp-status-card mcp-status-offline"
        dot_cls = "mcp-dot" if is_connected else "mcp-dot mcp-dot-offline"

        st.markdown(
            f'<div class="{card_cls}">'
            f'<div><span class="{dot_cls}"></span><strong style="font-size:0.98rem; letter-spacing:0.04em; color:#FFFFFF;">{status_text}</strong></div>'
            '<span style="font-size:0.88rem; color:#CBD5E1; font-weight:700;">stdio</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        if not is_connected:
            if mcp_status and mcp_status.error:
                st.error(f"MCP Error: {mcp_status.error}")
            if st.button("🔌 Reconnect MCP", use_container_width=True):
                client.reconnect_server("document_sql")
                st.rerun()
        st.caption(f"🤖 Model: `{settings.gemini.model}`")

        if not settings.gemini.is_configured:
            st.session_state.session_gemini_key = st.text_input(
                "🔑 Gemini API Key",
                value=st.session_state.session_gemini_key,
                type="password",
                placeholder="Enter Gemini API key",
            ).strip()

        c1, c2 = st.columns(2)
        if c1.button("🧹 Clear Chat", use_container_width=True):
            st.session_state.chat_messages = []
            st.session_state.search_results = None
            st.session_state.doc_context_start_idx = 0
            st.rerun()
        if c2.button("🔄 Reset Files", use_container_width=True):
            _clear_all_documents()
            st.rerun()


def _render_search_bar(has_doc: bool) -> None:
    st.markdown(
        '<div class="search-shell"><div class="search-label">🔍 Search Across Uploaded Tables, Rows &amp; SQL History</div>',
        unsafe_allow_html=True,
    )
    s_col1, s_col2, s_col3 = st.columns([5.3, 1.4, 1.3])
    with s_col1:
        query_input = st.text_input(
            "Search across uploaded files & chat",
            value=st.session_state.search_query_text,
            placeholder="Search values, column names, filenames, or past SQL queries...",
            label_visibility="collapsed",
        )
    with s_col2:
        search_clicked = st.button("🔍 Search", use_container_width=True)
    with s_col3:
        clear_clicked = st.button("✕ Clear", use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    if clear_clicked:
        st.session_state.search_query_text = ""
        st.session_state.search_results = None
        st.rerun()

    if search_clicked:
        st.session_state.search_query_text = query_input
        if not has_doc and not st.session_state.chat_messages:
            st.warning("Upload CSV or Excel files first to search their data.")
        else:
            _run_search(query_input)
            st.rerun()

    sr = st.session_state.search_results
    if sr is not None:
        with st.expander(f"🔎 Search Results for \"{sr['query']}\"", expanded=True):
            doc_matches = sr.get("doc_matches") or []
            chat_matches = sr.get("chat_matches") or []

            if not doc_matches and not chat_matches:
                st.info("No matching records, columns, or chat messages found.")
            else:
                if doc_matches:
                    st.markdown(f"**📁 Uploaded File Matches ({len(doc_matches)} table(s)):**")
                    for item in doc_matches:
                        st.markdown(
                            f"- **{_file_icon(item['file_name'])} `{item['file_name']}`** "
                            f"(table `{item['table_name']}`) — **{item['row_match_count']}** row match(es)"
                        )
                        if item.get("matching_columns"):
                            st.caption(f"Matching columns: {', '.join(item['matching_columns'])}")
                        if item.get("matched_rows"):
                            _render_black_table(
                                pd.DataFrame(item["matched_rows"]),
                                title=f"Matches in {item['table_name']}",
                            )

                if chat_matches:
                    st.markdown(f"**💬 Chat & SQL History Matches ({len(chat_matches)}):**")
                    for cm in chat_matches:
                        st.markdown(f"**Turn {cm['turn']} ({cm['role'].upper()}):** {cm['content'][:240]}")
                        if cm.get("sql_query"):
                            _render_black_sql(cm["sql_query"])


def main() -> None:
    _init_state()
    _render_sidebar()

    schema = st.session_state.active_schema
    has_doc = bool(schema and schema.get("loaded") and schema.get("tables"))
    tables = (schema.get("tables") or {}) if has_doc else {}

    if has_doc:
        badges_html = "".join(
            f"<span class='file-badge'>{_file_icon(m['file_name'])} {html.escape(m['file_name'])} "
            f"<span style='opacity:0.85'>• {html.escape(tbl)} ({m['row_count']} rows)</span></span>"
            for tbl, m in tables.items()
        )
    else:
        badges_html = "<span class='file-badge file-badge-empty'>⚠ No Documents Uploaded Yet</span>"

    hero_html = (
        '<div class="saas-hero">'
        '<div class="hero-flex">'
        '<div class="hero-left">'
        '<div class="hero-eyebrow">⚡ AI DATA COPILOT • GEMINI + LANGCHAIN + MCP</div>'
        '<h1 class="hero-title">AI SQL QUERY WRITER</h1>'
        '<div class="hero-subtitle">Transform Natural Language into Powerful SQL Queries</div>'
        f'<div class="badge-row">{badges_html}</div>'
        '</div>'
        f'<div class="hero-right">{HERO_3D_SQL_SVG}</div>'
        '</div>'
        '</div>'
    )
    st.markdown(hero_html, unsafe_allow_html=True)

    if has_doc:
        total_rows = sum(int(m.get("row_count", 0)) for m in tables.values())
        total_cols = sum(int(m.get("column_count", 0)) for m in tables.values())
        doc_status = st.session_state.mcp_client.get_server_statuses().get("document_sql")
        mcp_ok = bool(doc_status and doc_status.status == "connected")
        kpi_html = (
            '<div class="kpi-grid">'
            f'<div class="kpi-card"><div class="kpi-label">📁 Active Files</div><div class="kpi-value" style="color:#A78BFA;">{len(tables)}</div></div>'
            f'<div class="kpi-card"><div class="kpi-label">📊 Total Rows</div><div class="kpi-value" style="color:#38BDF8;">{total_rows:,}</div></div>'
            f'<div class="kpi-card"><div class="kpi-label">🧬 Total Columns</div><div class="kpi-value" style="color:#67E8F9;">{total_cols}</div></div>'
            f'<div class="kpi-card"><div class="kpi-label">⚡ MCP Engine</div><div class="kpi-value" style="color:#34D399;">{"Online" if mcp_ok else "Offline"}</div></div>'
            '</div>'
        )
        st.markdown(kpi_html, unsafe_allow_html=True)

    _render_search_bar(has_doc)

    if not has_doc:
        st.markdown(
            '<div class="empty-cta-card">'
            '<div class="empty-cta-title">🚀 Upload CSV or Excel Files to Unlock AI SQL Generation</div>'
            '<div class="empty-cta-desc">'
            'Use the sidebar uploader to add one or multiple spreadsheets. The agent inspects your exact columns '
            'and types via MCP, generates safe read-only SQL, and runs queries exclusively on your uploaded files.'
            '</div></div>',
            unsafe_allow_html=True,
        )
    else:
        with st.expander(f"📊 Data Preview — {len(tables)} Active Dataset(s)", expanded=False):
            tbl_names = list(tables.keys())
            preview_tbl = (
                tbl_names[0]
                if len(tbl_names) == 1
                else st.selectbox("Select table to preview", tbl_names)
            )
            tbl_info = tables[preview_tbl]
            st.caption(
                f"{_file_icon(tbl_info['file_name'])} **{tbl_info['file_name']}** → "
                f"Table `{preview_tbl}` ({tbl_info['row_count']} rows, {tbl_info['column_count']} columns)"
            )
            sample_rows = tbl_info.get("sample_rows") or []
            if sample_rows:
                _render_black_table(pd.DataFrame(sample_rows), title=f"Preview: {preview_tbl}")

    for msg in st.session_state.chat_messages:
        role = msg["role"]
        avatar = "👤" if role == "user" else "🤖"
        role_marker = '<span class="msg-role-user"></span>' if role == "user" else '<span class="msg-role-assistant"></span>'
        with st.chat_message(role, avatar=avatar):
            st.markdown(role_marker, unsafe_allow_html=True)
            st.markdown(msg["content"])
            sql_query = msg.get("sql_query") or ""
            rows = msg.get("rows") or []
            cols = msg.get("columns") or []
            if sql_query and "```sql" not in msg["content"].lower():
                _render_black_sql(sql_query)
            if rows or cols:
                df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=cols)
                _render_black_table(df, title="Query Execution Results")

    user_q = st.chat_input(
        "✨ Ask anything in plain English about your uploaded files..."
        if has_doc
        else "Upload CSV or Excel files in the sidebar first...",
        disabled=not has_doc,
    )
    if user_q and has_doc:
        _handle_user_question(user_q)
        st.rerun()


if __name__ == "__main__":
    main()
