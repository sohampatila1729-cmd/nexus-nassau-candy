"""Shared dashboard header. No remote scripts, tracking or font requests."""
import streamlit as st


def header():
    st.html("""
    <style>
      [data-testid="stMainBlockContainer"] {max-width: 1400px; padding-top: 3.8rem; padding-bottom: 3rem}
      [data-testid="stMain"] h1 {font-size: clamp(1.7rem, 3vw, 2.3rem); letter-spacing:-.04em; padding:.2rem 0}
      [data-testid="stMain"] h3 {font-size:1.2rem;letter-spacing:-.02em}
      [data-testid="stMetric"] {background:linear-gradient(110deg,#132239,#101d30);border-color:#293d56}
      [data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;font-weight:600;letter-spacing:-.035em}
      [data-testid="stMetricLabel"] p {color:#bed1e7}
      [data-testid="stCaptionContainer"] p {color:#a9bed4}
      .nx-bar {display:flex; align-items:center;gap:14px;flex-wrap:wrap;
               border-bottom:1px solid #273b54;padding:0 0 14px;margin-bottom:2px}
      .nx-bar strong {font-size:21px;letter-spacing:.12em;color:#f2f8fc}
      .nx-bar span {font-size:14px;color:#bdd0e3;border-left:1px solid #3b526b;padding-left:14px}
      .nx-bar small {font-size:12px;color:#86dccc;margin-left:auto;letter-spacing:.04em}
      @media(max-width:720px) {
          .nx-bar small{display:none}
          .nx-bar span{font-size:12px}
          .nx-bar {gap:8px}
          [data-testid="stMainBlockContainer"] {padding-left:1rem;padding-right:1rem}
      }
    </style>
    <div class="nx-bar">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true">
        <rect width="36" height="36" rx="10" fill="#12383e"/>
        <path d="M9 25 V10 L27 26 V11" stroke="#51dfc3" stroke-width="3"
              stroke-linecap="round" stroke-linejoin="round" fill="none"/>
        <circle cx="9" cy="25" r="3" fill="#b0f8e9"/><circle cx="27" cy="11" r="3" fill="#b0f8e9"/>
      </svg>
      <strong>NEXUS</strong><span>Nassau Candy Distributor</span>
      <small>15 products &nbsp; / &nbsp; 5 factories &nbsp; / &nbsp; 4 regions</small>
    </div>""")
