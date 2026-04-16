# -----------------------------------------------------
# Recruiter Dashboard Runner
# Owners: Aniya Stanford, James Sharman, Neal Valdez, Ada Guo, Terrence Wesh
# -----------------------------------------------------
# This file launches the Streamlit recruiter dashboard using
# the integrated repo modules instead of Colab cells.
# -----------------------------------------------------
import sys
from pathlib import Path

import streamlit as st

import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import streamlit as st

# Ensure project root is available for imports
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from scripts.recruiter_dashboard import init_recruiter_dashboard, render_recruiter_dashboard_page


def _load_default_job_description() -> str:
    base = Path(__file__).resolve().parents[1]
    jd_path = base / "data" / "job_descriptions" / "jd.txt"

    if jd_path.exists():
        return jd_path.read_text(encoding="utf-8").strip()
    return ""


def main() -> None:
    st.set_page_config(
        page_title="Recruiter Dashboard",
        layout="wide",
        initial_sidebar_state="collapsed"
    )

    st.markdown(
        """
        <style>
        header {visibility: hidden;}
        .block-container {
            padding-top: 1rem;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    if "dashboard_state" not in st.session_state:
        st.session_state.dashboard_state = init_recruiter_dashboard(
            job_description=_load_default_job_description(),
            top_n=10
        )

    state = st.session_state.dashboard_state
    st.session_state.dashboard_state = render_recruiter_dashboard_page(state)


if __name__ == "__main__":
    main()