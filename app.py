
## connect to streamlit and load the data

import calendar
from html import escape
import urllib.error
from pathlib import Path

import pandas as pd
import streamlit as st

from auth import (
    ROLE_DASHBOARDS,
    ROLES,
    authenticate_user,
    create_user,
    get_user_role,
    initialize_auth_database,
    list_users,
    user_count,
)
from data_utils import (
    clean_data,
    filter_dashboard_data,
    load_remote_data,
    load_uploaded_data,
    validate_dashboard_columns,
)
from manager_dashboard import (
    MANAGER_SECTIONS,
    STAFF_SECTIONS,
    render_manager_dashboard,
    render_staff_dashboard,
)
from supply_chain_dashboard import (
    SUPPLY_CHAIN_SECTIONS,
    render_supply_chain_dashboard,
)

st.set_page_config(page_title="Blood Supply Dashboard", page_icon="🩸", layout="wide")

AUTH_DATABASE = Path(__file__).resolve().with_name("dashboard_users.sqlite3")
ROLE_LABELS = {
    "manager": "Manager",
    "staff": "Staff",
    "supply_chain": "Supply Chain",
}
DASHBOARD_LABELS = {
    "manager": "Blood Bank Manager",
    "staff": "Staff Dashboard",
    "supply_chain": "Supply Chain Team",
}

st.markdown(
    """
    <style>
    :root {
        --ink: #17212f;
        --muted: #64748b;
        --line: #e5eaf0;
        --canvas: #f5f7fa;
        --brand: #ad2942;
        --brand-dark: #681a2b;
    }

    [data-testid="stAppViewContainer"] {
        background:
            radial-gradient(ellipse at 93% 2%, rgba(151, 129, 233, .19), transparent 30%),
            radial-gradient(ellipse at 4% 92%, rgba(218, 104, 127, .12), transparent 35%),
            linear-gradient(135deg, #f8f7fc 0%, #f5f7fb 52%, #fbf5f7 100%);
        color: var(--ink);
    }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stMain"] .block-container {
        max-width: 1600px;
        padding: .6rem clamp(.75rem, 2vw, 1.75rem) 3rem;
    }
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #fff 0%, #fcf8fa 100%);
        border-right: 1px solid #e8e2eb;
    }
    [data-testid="stSidebar"] > div:first-child { padding-top: .45rem; }
    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 { color: var(--ink); }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
        color: var(--muted);
    }
    h1, h2, h3 { color: var(--ink); letter-spacing: -0.025em; }
    h1 { font-weight: 720; }
    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p { color: #475569 !important; }
    [data-testid="stMetric"] {
        --metric-accent: #ad2942;
        background: linear-gradient(145deg, #fff 0%, #fff 72%, #fdf8fa 100%);
        border: 1px solid var(--line);
        border-top: 3px solid var(--metric-accent);
        border-radius: 15px;
        padding: 1rem 1.1rem;
        box-shadow: 0 6px 18px rgba(43, 35, 69, .055);
    }
    [data-testid="stMetricLabel"] p {
        color: var(--muted);
        font-size: 0.82rem;
        font-weight: 600;
    }
    [data-testid="stMetricValue"] {
        color: var(--ink);
        font-weight: 720;
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--line);
        border-radius: 16px;
        background: #fff;
        box-shadow: 0 5px 18px rgba(23, 33, 47, .035);
    }
    [data-testid="stVegaLiteChart"] {
        overflow: hidden;
        border: 1px solid var(--line);
        border-radius: 15px;
        background: #fff;
        box-shadow: 0 4px 14px rgba(23, 33, 47, .03);
    }
    [data-testid="stDataFrame"] {
        overflow: hidden;
        border: 1px solid var(--line);
        border-radius: 14px;
        background: #fff;
    }
    [data-testid="stAlert"] { border-radius: 12px; }
    [data-testid="stTabs"] button {
        font-weight: 650;
    }
    [data-testid="stFormSubmitButton"] button[kind="primary"] {
        min-height: 2.8rem;
        border: 0;
        border-radius: 10px;
        background: var(--brand);
        color: #fff;
        font-weight: 700;
    }
    [data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
        background: var(--brand-dark);
        color: #fff;
    }
    [data-testid="stTextInput"] input {
        border-radius: 10px;
    }
    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: .75rem;
        margin: 0 .1rem 1.2rem;
        padding: .2rem .15rem 1.15rem;
        border-bottom: 1px solid #eee6e9;
        color: var(--ink);
    }
    .sidebar-brand-mark {
        display: grid;
        place-items: center;
        width: 2.45rem;
        height: 2.45rem;
        flex: 0 0 2.45rem;
        border-radius: 50% 50% 50% 8%;
        background: linear-gradient(145deg, #c23851, #812238);
        box-shadow: 0 7px 15px rgba(129, 34, 56, .17);
        transform: rotate(-45deg);
    }
    .sidebar-brand-mark span {
        color: #fff;
        font-size: 1.45rem;
        line-height: 1;
        transform: rotate(45deg);
    }
    .sidebar-brand strong { display: block; font-size: .92rem; }
    .sidebar-brand small {
        display: block;
        margin-top: .13rem;
        color: var(--muted);
        font-size: .57rem;
        font-weight: 700;
        letter-spacing: .14em;
    }
    .sidebar-account {
        margin: 0 0 .75rem;
        padding: .7rem .75rem;
        border: 1px solid #eee6e9;
        border-radius: 11px;
        background: rgba(255, 255, 255, .8);
    }
    .sidebar-account strong {
        display: block;
        overflow-wrap: anywhere;
        color: var(--ink);
        font-size: .88rem;
    }
    .sidebar-account span {
        color: var(--muted);
        font-size: .72rem;
    }
    [data-testid="stButton"] button[kind="secondary"] {
        min-height: 2.55rem;
        border-radius: 10px;
        border-color: #e0d8e8;
        background: #fff;
        color: #762337;
        font-weight: 650;
    }
    [data-testid="stButton"] button[kind="secondary"]:hover {
        border-color: #c78895;
        color: #762337;
    }
    [data-testid="stButton"] button[kind="primary"] {
        min-height: 2.7rem;
        border: 0;
        border-radius: 11px;
        background: linear-gradient(105deg, #a92540, #78213a);
        color: #fff;
        font-weight: 700;
    }
    .page-eyebrow {
        margin-bottom: 0.35rem;
        color: var(--brand);
        font-size: 0.7rem;
        font-weight: 750;
        letter-spacing: 0.14em;
        text-transform: uppercase;
    }
    @media (max-width: 800px) {
        [data-testid="stMain"] .block-container { padding: 1.2rem 1rem 2rem; }
        .dashboard-brand strong { font-size: .85rem; }
        .dashboard-brand small { font-size: .52rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def apply_auth_page_styles() -> None:
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"], [data-testid="stHeader"] { display: none !important; }
        [data-testid="stAppViewContainer"] {
            position: relative;
            overflow: hidden;
            background:
                radial-gradient(ellipse at 78% 35%, rgba(255,255,255,.96) 0%, rgba(255,255,255,.62) 30%, transparent 58%),
                radial-gradient(ellipse at 20% 72%, rgba(255,255,255,.8) 0%, transparent 44%),
                linear-gradient(125deg, #f8f2f0 0%, #f6f7f5 48%, #f6eeee 100%);
        }
        [data-testid="stAppViewContainer"]::before,
        [data-testid="stAppViewContainer"]::after {
            content: "";
            position: fixed;
            z-index: 0;
            pointer-events: none;
            border-radius: 50%;
        }
        [data-testid="stAppViewContainer"]::before {
            width: 52rem;
            height: 24rem;
            left: -18rem;
            bottom: -19rem;
            border: 2rem solid rgba(177, 42, 64, .07);
            box-shadow: 0 0 0 2.2rem rgba(177, 42, 64, .035);
            transform: rotate(-17deg);
        }
        [data-testid="stAppViewContainer"]::after {
            width: 30rem;
            height: 30rem;
            right: -15rem;
            top: 10rem;
            background: radial-gradient(circle, rgba(164, 37, 59, .055), transparent 68%);
        }
        [data-testid="stMain"] { position: relative; z-index: 1; }
        [data-testid="stMain"] .block-container {
            max-width: none !important;
            padding: 1.5rem clamp(1.25rem, 5vw, 5.5rem) 2.5rem !important;
        }
        .auth-topbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 2rem;
            padding: .2rem 0 1rem;
        }
        .auth-brand {
            display: flex;
            align-items: center;
            gap: .9rem;
            color: #4a2630;
        }
        .auth-brand-icon {
            display: grid;
            place-items: center;
            width: 3rem;
            height: 3rem;
            flex: 0 0 3rem;
            border-radius: 50% 50% 50% 8%;
            background: linear-gradient(145deg, #c23851, #812238);
            box-shadow: 0 8px 18px rgba(129, 34, 56, .19);
            transform: rotate(-45deg);
        }
        .auth-brand-icon span {
            color: #fff;
            font-size: 1.8rem;
            font-weight: 500;
            line-height: 1;
            transform: rotate(45deg);
        }
        .auth-brand strong {
            display: block;
            font-size: .88rem;
            font-weight: 750;
            letter-spacing: .035em;
        }
        .auth-brand small {
            display: block;
            margin-top: .2rem;
            color: #876a70;
            font-size: .66rem;
            font-weight: 700;
            letter-spacing: .15em;
        }
        .auth-tagline {
            color: #6f4049;
            font-size: .92rem;
            font-weight: 650;
            letter-spacing: .025em;
        }
        .auth-tagline span {
            display: inline-block;
            width: .48rem;
            height: .48rem;
            margin-right: .55rem;
            border-radius: 50%;
            background: #b12a40;
            vertical-align: .08rem;
        }
        .auth-title {
            margin: 0 0 .45rem;
            color: #842238 !important;
            font-size: clamp(1.9rem, 3vw, 2.4rem);
            font-weight: 760;
            letter-spacing: -.045em;
            line-height: 1.1;
        }
        .auth-subtitle {
            margin: 0 0 .95rem;
            color: #806b70;
            font-size: .96rem;
            line-height: 1.55;
        }
        .auth-kicker {
            margin-bottom: .45rem;
            color: #a33147;
            font-size: .68rem;
            font-weight: 750;
            letter-spacing: .16em;
        }
        .auth-form-note {
            margin: -.25rem 0 .65rem;
            color: #806b70;
            font-size: .78rem;
            line-height: 1.5;
        }
        [data-testid="stTabs"] [data-baseweb="tab-list"] {
            gap: .8rem;
            border-bottom: 1px solid rgba(112, 62, 73, .15);
        }
        [data-testid="stTabs"] button[data-baseweb="tab"] {
            padding: .45rem .2rem;
            color: #806b70;
            font-size: .84rem;
        }
        [data-testid="stTabs"] button[aria-selected="true"] {
            color: #9c263d !important;
        }
        [data-testid="stTextInput"] [data-baseweb="input"] {
            min-height: 3.05rem;
            border: 1px solid #eadfe1 !important;
            border-radius: 999px !important;
            background: rgba(255,255,255,.88) !important;
            box-shadow: 0 5px 16px rgba(76, 35, 44, .035);
        }
        [data-testid="stTextInput"] input {
            min-height: 3.05rem;
            padding: 0 1.1rem;
            border-radius: 999px;
            color: #39232a;
        }
        [data-testid="stFormSubmitButton"] button[kind="primary"] {
            min-height: 3.1rem;
            border-radius: 999px;
            background: linear-gradient(100deg, #a92540, #7d1d32);
            box-shadow: 0 8px 18px rgba(129, 34, 56, .16);
            font-size: .93rem;
        }
        [data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
            background: #711b2d;
        }
        [data-testid="stForm"] [data-testid="stVerticalBlock"] { gap: .5rem; }
        .blood-bag-wrap {
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 23rem;
            padding-top: 1rem;
        }
        .blood-bag-wrap svg {
            display: block;
            width: min(100%, 20rem);
            max-height: 25rem;
            overflow: visible;
            filter: drop-shadow(0 22px 24px rgba(87, 30, 43, .14));
        }
        @media (max-width: 900px) {
            .auth-tagline, .blood-bag-wrap { display: none; }
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child,
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
                display: none !important;
            }
            [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(2) {
                width: 100% !important;
                flex: 1 1 100% !important;
            }
        }
        @media (max-width: 600px) {
            [data-testid="stMain"] .block-container {
                padding: 1rem 1.15rem 2rem !important;
            }
            .auth-brand strong { font-size: .78rem; }
            .auth-brand small { font-size: .58rem; }
            .auth-brand-icon { width: 2.6rem; height: 2.6rem; flex-basis: 2.6rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_auth_header() -> None:
    st.markdown(
        """
        <header class="auth-topbar">
            <div class="auth-brand">
                <span class="auth-brand-icon"><span>+</span></span>
                <div>
                    <strong>CAMBODIA NATIONAL BLOOD</strong>
                    <small>TRANSFUSION CENTER</small>
                </div>
            </div>
            <div class="auth-tagline"><span></span>Donate blood. Save lives.</div>
        </header>
        """,
        unsafe_allow_html=True,
    )


def render_blood_bag_art() -> None:
    st.markdown(
        """
        <div class="blood-bag-wrap" aria-hidden="true">
            <svg viewBox="0 0 360 470" role="presentation" xmlns="http://www.w3.org/2000/svg">
                <defs>
                    <linearGradient id="bagGlass" x1="0" y1="0" x2="1" y2="1">
                        <stop offset="0" stop-color="#fff" stop-opacity=".85"/>
                        <stop offset=".52" stop-color="#fff" stop-opacity=".46"/>
                        <stop offset="1" stop-color="#e8dfe0" stop-opacity=".7"/>
                    </linearGradient>
                    <linearGradient id="bloodFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0" stop-color="#d94a5d" stop-opacity=".9"/>
                        <stop offset="1" stop-color="#8f1e36" stop-opacity=".96"/>
                    </linearGradient>
                    <linearGradient id="tubeGlass" x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0" stop-color="#fff" stop-opacity=".3"/>
                        <stop offset=".5" stop-color="#fff" stop-opacity=".9"/>
                        <stop offset="1" stop-color="#fff" stop-opacity=".35"/>
                    </linearGradient>
                </defs>
                <ellipse cx="183" cy="440" rx="112" ry="15" fill="#6d2638" opacity=".1"/>
                <path d="M180 20v56c0 20-14 26-14 45v16" fill="none" stroke="url(#tubeGlass)" stroke-width="12" stroke-linecap="round"/>
                <path d="M180 20v56c0 20-14 26-14 45v16" fill="none" stroke="#fff" stroke-opacity=".62" stroke-width="2"/>
                <path d="M143 84h74l-5 24h-64z" fill="#f3e8e9" stroke="#fff" stroke-width="4"/>
                <path d="M119 100c-12 0-22 10-23 23l-13 264c-1 22 9 34 31 34h135c22 0 32-12 31-34l-13-264c-1-13-11-23-23-23z"
                      fill="url(#bagGlass)" stroke="#fff" stroke-width="5"/>
                <path d="M91 263c30-13 56 10 87 1 32-10 58-19 99-2l3 125c1 22-9 34-31 34H114c-22 0-32-12-31-34z"
                      fill="url(#bloodFill)"/>
                <path d="M99 264c26-10 49 9 78 2 32-8 60-20 96-3" fill="none" stroke="#f48c94" stroke-opacity=".78" stroke-width="4"/>
                <path d="M113 125c-5 76-8 130-8 194" fill="none" stroke="#fff" stroke-opacity=".62" stroke-width="9" stroke-linecap="round"/>
                <rect x="121" y="188" width="147" height="93" rx="14" fill="#fff" fill-opacity=".92"/>
                <rect x="131" y="199" width="127" height="71" rx="8" fill="#fff" stroke="#eadfe1"/>
                <path d="M194 210c-9 13-16 20-16 30a16 16 0 0 0 32 0c0-10-7-17-16-30z" fill="#a92540"/>
                <path d="M194 229v20m-10-10h20" stroke="#fff" stroke-width="4" stroke-linecap="round"/>
                <path d="M151 290h87" stroke="#fff" stroke-opacity=".8" stroke-width="4" stroke-linecap="round"/>
                <path d="M164 301h60" stroke="#fff" stroke-opacity=".55" stroke-width="3" stroke-linecap="round"/>
                <path d="M166 421v20m28-20v20m28-20v20" stroke="#e4d7da" stroke-width="8" stroke-linecap="round"/>
                <path d="M166 437v19m28-19v19m28-19v19" stroke="#a92540" stroke-opacity=".8" stroke-width="5" stroke-linecap="round"/>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(
    dashboard_view: str,
    selected_section: str,
) -> None:
    page_title = (
        "Account management"
        if dashboard_view == "account_management"
        else selected_section
    )
    st.title(page_title)


def render_account_management() -> None:
    st.markdown('<div class="page-eyebrow">ADMINISTRATION</div>', unsafe_allow_html=True)
    st.caption("Create team accounts and review which roles have access.")

    accounts = list_users(AUTH_DATABASE)
    role_counts = {
        role: sum(account["role"] == role for account in accounts)
        for role in ROLES
    }
    count_columns = st.columns(4)
    count_columns[0].metric("Total accounts", len(accounts))
    for column, role in zip(count_columns[1:], ROLES):
        column.metric(f"{ROLE_LABELS[role]} accounts", role_counts[role])

    form_column, list_column = st.columns([0.85, 1.15], gap="large")
    with form_column:
        with st.container(border=True):
            st.subheader("Add a team member")
            st.caption("Each person should have their own account.")
            with st.form("create_dashboard_account"):
                new_username = st.text_input("Username")
                new_password = st.text_input(
                    "Password",
                    type="password",
                    help="Use at least 6 characters.",
                )
                new_role = st.selectbox(
                    "Role",
                    ROLES,
                    format_func=lambda role: ROLE_LABELS[role],
                )
                create_account_submitted = st.form_submit_button(
                    "Create account",
                    type="primary",
                    use_container_width=True,
                )

            if create_account_submitted:
                try:
                    create_user(AUTH_DATABASE, new_username, new_password, new_role)
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.success(f"{ROLE_LABELS[new_role]} account created.")
                    st.rerun()

            st.caption("Passwords are hashed and saved on this computer.")

    with list_column:
        with st.container(border=True):
            st.subheader("Registered accounts")
            account_table = pd.DataFrame(accounts).rename(
                columns={
                    "username": "Username",
                    "role": "Role",
                    "created_at": "Created",
                }
            )
            if not account_table.empty:
                account_table["Role"] = account_table["Role"].map(ROLE_LABELS)
            st.dataframe(
                account_table,
                hide_index=True,
                use_container_width=True,
            )


initialize_auth_database(AUTH_DATABASE)

if user_count(AUTH_DATABASE) == 0:
    apply_auth_page_styles()
    render_auth_header()
    _, setup_column, art_column = st.columns([0.55, 1.05, 0.8], gap="large")
    with setup_column:
        st.markdown('<div class="auth-kicker">FIRST-TIME SETUP</div>', unsafe_allow_html=True)
        st.markdown('<h1 class="auth-title">Create your workspace</h1>', unsafe_allow_html=True)
        st.markdown(
            '<p class="auth-subtitle">Set up secure Manager access to get started.</p>',
            unsafe_allow_html=True,
        )
        st.markdown('<p class="auth-form-note">Create the first account for this computer.</p>', unsafe_allow_html=True)
        with st.form("initial_manager_setup"):
            initial_username = st.text_input(
                "Manager username",
                placeholder="Choose a username",
                label_visibility="collapsed",
            )
            initial_password = st.text_input(
                "Manager password",
                type="password",
                placeholder="Create a password (at least 6 characters)",
                help="Use at least 6 characters.",
                label_visibility="collapsed",
            )
            confirm_password = st.text_input(
                "Confirm password",
                type="password",
                placeholder="Confirm your password",
                label_visibility="collapsed",
            )
            setup_submitted = st.form_submit_button(
                "Create Manager account",
                type="primary",
                use_container_width=True,
            )

        if setup_submitted:
            if initial_password != confirm_password:
                st.error("The passwords do not match.")
            else:
                try:
                    create_user(
                        AUTH_DATABASE,
                        initial_username,
                        initial_password,
                        "manager",
                        only_if_empty=True,
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.success("Manager account created. Sign in to continue.")
                    st.rerun()
        st.caption("Your password is saved securely on this computer.")
    with art_column:
        render_blood_bag_art()
    st.stop()

session_username = st.session_state.get("dashboard_username")
session_role = st.session_state.get("dashboard_role")
if (
    not session_username
    or session_role not in ROLES
    or get_user_role(AUTH_DATABASE, str(session_username)) != session_role
):
    st.session_state.pop("dashboard_username", None)
    st.session_state.pop("dashboard_role", None)
    session_username = None
    session_role = None

if session_role not in ROLES:
    apply_auth_page_styles()
    render_auth_header()
    _, login_column, art_column = st.columns([0.55, 1.05, 0.8], gap="large")
    with login_column:
        st.markdown('<h1 class="auth-title">Welcome back</h1>', unsafe_allow_html=True)
        st.markdown(
            '<p class="auth-subtitle">Sign in to continue to the Blood Bank System.</p>',
            unsafe_allow_html=True,
        )
        login_tabs = st.tabs([ROLE_LABELS[role] for role in ROLES])
        for role, login_tab in zip(ROLES, login_tabs):
            with login_tab:
                with st.form(f"dashboard_login_{role}"):
                    username = st.text_input(
                        "Username",
                        placeholder="Enter your username",
                        label_visibility="collapsed",
                    )
                    password = st.text_input(
                        "Password",
                        type="password",
                        placeholder="Enter your password",
                        label_visibility="collapsed",
                    )
                    login_submitted = st.form_submit_button(
                        "Sign in",
                        type="primary",
                        use_container_width=True,
                    )

                if login_submitted:
                    authenticated_user = authenticate_user(
                        AUTH_DATABASE,
                        username,
                        password,
                        role,
                    )
                    if authenticated_user:
                        st.session_state["dashboard_username"] = (
                            authenticated_user["username"]
                        )
                        st.session_state["dashboard_role"] = (
                            authenticated_user["role"]
                        )
                        st.rerun()
                    st.error(
                        "Invalid username/password or account not assigned to this entrance."
                    )
    with art_column:
        render_blood_bag_art()
    st.stop()

current_username = str(session_username)
current_role = str(session_role)

with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
            <span class="sidebar-brand-mark"><span>+</span></span>
            <div><strong>Blood Bank</strong><small>SUPPLY INTELLIGENCE</small></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="sidebar-account"><strong>{escape(current_username)}</strong>'
        f"<span>{ROLE_LABELS[current_role]}</span></div>",
        unsafe_allow_html=True,
    )
    if current_role == "manager":
        account_management_label = (
            "Back to summary"
            if st.session_state.get("account_management_open", False)
            else "Manage accounts"
        )
        if st.button(
            account_management_label,
            key="toggle_account_management",
            type="secondary",
            use_container_width=True,
        ):
            st.session_state["account_management_open"] = (
                not st.session_state.get("account_management_open", False)
            )
            st.rerun()
    if st.button("Sign out", key="sidebar_sign_out", use_container_width=True):
        st.session_state.pop("dashboard_username", None)
        st.session_state.pop("dashboard_role", None)
        st.session_state.pop("workspace_page", None)
        st.session_state.pop("account_management_open", None)
        st.rerun()
    st.divider()
    st.markdown('<div class="page-eyebrow">WORKSPACE</div>', unsafe_allow_html=True)

available_dashboards = ROLE_DASHBOARDS[current_role]
if current_role == "manager":
    if st.session_state.get("workspace_page") == "account_management":
        st.session_state["account_management_open"] = True
        st.session_state["workspace_page"] = available_dashboards[0]
    elif st.session_state.get("workspace_page") not in available_dashboards:
        st.session_state["workspace_page"] = available_dashboards[0]
    selected_dashboard = st.sidebar.radio(
        "Workspace",
        available_dashboards,
        format_func=lambda dashboard: DASHBOARD_LABELS[dashboard],
        key="workspace_page",
    )
    dashboard_view = (
        "account_management"
        if st.session_state.get("account_management_open", False)
        else selected_dashboard
    )
else:
    st.session_state.pop("account_management_open", None)
    dashboard_view = available_dashboards[0]

if dashboard_view == "account_management":
    selected_section = "Summary"
else:
    section_options = {
        "manager": MANAGER_SECTIONS,
        "staff": STAFF_SECTIONS,
        "supply_chain": SUPPLY_CHAIN_SECTIONS,
    }[dashboard_view]
    with st.sidebar:
        st.divider()
        st.markdown(
            '<div class="page-eyebrow">DASHBOARD SECTIONS</div>',
            unsafe_allow_html=True,
        )
        selected_section = st.selectbox(
            "Choose a section",
            section_options,
            key=f"dashboard_section_{dashboard_view}",
        )

render_page_header(
    dashboard_view,
    selected_section,
)

if dashboard_view == "account_management":
    render_account_management()
    st.stop()

if dashboard_view == "supply_chain":
    st.caption("Monitor reported shortages and plan collection across facility levels.")
elif dashboard_view == "staff":
    st.caption("A focused view of operational metrics, inventory, and recent trends.")
else:
    st.caption("A high-level view of supply, demand, inventory health, and risk.")

@st.cache_data(ttl=3600, show_spinner="Loading blood supply data...")
def cached_remote_data() -> pd.DataFrame:
    return load_remote_data()


@st.cache_data(show_spinner=False)
def cached_uploaded_data(file_contents: bytes) -> pd.DataFrame:
    from io import BytesIO

    return load_uploaded_data(BytesIO(file_contents))


with st.sidebar:
    st.divider()
    st.markdown('<div class="page-eyebrow">DATA</div>', unsafe_allow_html=True)
    source = st.radio(
        "Choose a data source",
        ("Hugging Face dataset", "Upload a CSV"),
    )
    uploaded_file = (
        st.file_uploader("Choose a CSV file", type=["csv"])
        if source == "Upload a CSV"
        else None
    )

if source == "Upload a CSV" and uploaded_file is None:
    st.info("Upload a CSV with the blood supply dataset columns to continue.")
    st.stop()

try:
    if source == "Hugging Face dataset":
        raw_data = cached_remote_data()
    else:
        if uploaded_file is None:
            st.stop()
        raw_data = cached_uploaded_data(uploaded_file.getvalue())

    data, cleaning_summary = clean_data(raw_data)
    validate_dashboard_columns(data)
except (OSError, ValueError, pd.errors.ParserError, urllib.error.URLError) as error:
    st.error(f"Could not load or prepare the data: {error}")
    st.stop()

with st.sidebar:
    st.divider()
    st.markdown('<div class="page-eyebrow">REFINE VIEW</div>', unsafe_allow_html=True)
    reset_filters = st.button("Reset filters", use_container_width=True)

    years = sorted(data["year"].dropna().unique().tolist())
    months = list(range(1, 13))
    facility_levels = [
        "national_blood_centre",
        "district_hospital",
        "rural_hospital",
    ]
    facility_ids = sorted(data["facility_id"].dropna().unique().tolist())
    blood_groups = sorted(data["blood_group"].dropna().unique().tolist())
    product_names = sorted(data["product_name"].dropna().unique().tolist())
    availability_states = ["Available", "Low stock", "Empty"]

    if reset_filters:
        st.session_state["filter_year"] = years
        st.session_state["filter_month"] = months
        st.session_state["filter_facility_level"] = facility_levels
        st.session_state["filter_facility"] = facility_ids
        st.session_state["filter_blood_group"] = blood_groups
        st.session_state["filter_blood_product"] = product_names
        st.session_state["filter_availability"] = availability_states
        st.rerun()

    selected_years = st.multiselect(
        "Year",
        years,
        default=years,
        key="filter_year",
    )
    selected_months = st.multiselect(
        "Month",
        months,
        default=months,
        format_func=lambda month: calendar.month_name[month],
        key="filter_month",
    )
    selected_facility_levels = st.multiselect(
        "Facility level",
        facility_levels,
        default=facility_levels,
        format_func=lambda level: level.replace("_", " ").title(),
        key="filter_facility_level",
    )
    selected_facility_ids = st.multiselect(
        "Facility",
        facility_ids,
        default=facility_ids,
        key="filter_facility",
    )
    selected_blood_groups = st.multiselect(
        "Blood group",
        blood_groups,
        default=blood_groups,
        key="filter_blood_group",
    )
    selected_product_names = st.multiselect(
        "Blood product",
        product_names,
        default=product_names,
        key="filter_blood_product",
    )
    selected_availability_states = st.multiselect(
        "Availability",
        availability_states,
        default=availability_states,
        key="filter_availability",
    )

# Apply every filter together. Empty selections intentionally produce an empty result.
filtered_data = filter_dashboard_data(
    data,
    facility_levels=selected_facility_levels,
    facility_ids=selected_facility_ids,
    blood_groups=selected_blood_groups,
    product_names=selected_product_names,
    availability_states=selected_availability_states,
    years=selected_years,
    months=selected_months,
)

if dashboard_view == "supply_chain":
    render_supply_chain_dashboard(filtered_data, selected_section)
elif dashboard_view == "staff":
    render_staff_dashboard(filtered_data, selected_section)
else:
    render_manager_dashboard(filtered_data, data, cleaning_summary, selected_section)
