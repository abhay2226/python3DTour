import streamlit as st

from backend.auth import create_auth_session, load_auth_session, revoke_auth_session


def current_auth():
    return st.session_state.get("auth")


def restore_auth_session():
    token = st.query_params.get("session_token")
    if not token:
        return

    token = str(token)
    if (
        st.session_state.get("auth")
        and st.session_state.get("auth_session_token") == token
    ):
        return

    auth = load_auth_session(token)
    if auth is None:
        del st.query_params["session_token"]
        st.session_state.pop("auth", None)
        st.session_state.pop("auth_session_token", None)
        st.session_state["auth_session_error"] = (
            "Your saved login is no longer valid. Please sign in again."
        )
        return

    st.session_state["auth"] = auth
    st.session_state["auth_session_token"] = token


def persist_auth_session(auth):
    token = create_auth_session(auth["username"])
    old_token = st.session_state.get("auth_session_token")
    if old_token and old_token != token:
        revoke_auth_session(old_token)
    st.query_params["session_token"] = token
    st.session_state["auth"] = auth
    st.session_state["auth_session_token"] = token


def require_role(*roles):
    user = current_auth()
    if not user or user["role"] not in roles:
        st.error("Access denied: your role cannot open this page.")
        st.stop()


def logout():
    token = st.session_state.get("auth_session_token")
    if not token:
        token = st.query_params.get("session_token")
    if token:
        revoke_auth_session(str(token))

    for query_key in ("session_token", "access_token"):
        if query_key in st.query_params:
            del st.query_params[query_key]

    for key in (
        "auth",
        "auth_session_token",
        "pending_login",
        "otp_state",
        "login_flash",
        "pending_access_activation",
        "access_activation_error",
        "auth_session_error",
    ):
        st.session_state.pop(key, None)
    st.rerun()