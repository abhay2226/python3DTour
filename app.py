import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent / "3DRoom"))

import streamlit as st
from backend.auth import ROLE_OWNER, current_auth, revoke_auth_session
from backend.magic_links import get_access_activation
from frontend.login import login_screen
from frontend.owner import render_owner_page
from frontend.session import restore_auth_session
from frontend.styles import apply_global_styles
from frontend.user import render_user_page

st.set_page_config(page_title="3D Room Tour", layout="wide")
apply_global_styles()

activation_token = st.query_params.get("access_token")
if activation_token:
    activation = get_access_activation(str(activation_token))
    current_activation = st.session_state.get("pending_access_activation")
    if activation is None:
        del st.query_params["access_token"]
        st.session_state.pop("pending_access_activation", None)
        st.session_state["access_activation_error"] = (
            "This property activation link is invalid, revoked, or already used."
        )
        restore_auth_session()
    elif (
        current_activation is None
        or current_activation["request_id"] != activation["request_id"]
    ):
        existing_session_token = st.session_state.get(
            "auth_session_token"
        ) or st.query_params.get("session_token")
        if existing_session_token:
            revoke_auth_session(str(existing_session_token))
        if "session_token" in st.query_params:
            del st.query_params["session_token"]
        st.session_state.pop("auth", None)
        st.session_state.pop("auth_session_token", None)
        st.session_state.pop("pending_login", None)
        st.session_state.pop("otp_state", None)
        st.session_state["pending_access_activation"] = activation
else:
    restore_auth_session()

auth_session_error = st.session_state.pop("auth_session_error", None)
if auth_session_error:
    st.error(auth_session_error)

access_activation_error = st.session_state.pop("access_activation_error", None)
if access_activation_error:
    st.error(access_activation_error)

auth = current_auth()

if not auth:
    login_screen()
elif auth["role"] == ROLE_OWNER:
    render_owner_page(auth)
else:
    render_user_page(auth)
