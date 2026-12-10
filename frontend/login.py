import streamlit as st

from backend.config import ROLE_OWNER, ROLE_USER
from backend.auth import (
    EmailError,
    can_resend,
    check_password,
    clear_otp,
    get_user,
    issue_otp,
    mask_email,
    register_user,
    send_email,
    verify_otp,
)
from backend.magic_links import MagicLinkError, activate_property_access
from frontend.session import persist_auth_session

ACCOUNT_TYPES = {
    "User - browse all listings": ROLE_USER,
    "Owner - list properties and upload images": ROLE_OWNER,
}


def _reset_login():
    clear_otp()
    st.session_state.pop("pending_login", None)


def _flash(kind, message):
    st.session_state["login_flash"] = (kind, message)


def _show_flash():
    flash = st.session_state.pop("login_flash", None)
    if flash:
        kind, message = flash
        getattr(st, kind)(message)


def _finish_signin(username):
    record = get_user(username)
    auth = {
        "username": username,
        "name": record["name"],
        "email": record["email"],
        "role": record["role"],
    }
    persist_auth_session(auth)
    st.session_state.pop("pending_login", None)
    st.rerun()


def _signin_tab():
    with st.form("signin_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Continue", type="primary")

    if not submitted:
        return

    username = username.strip().lower()
    if not username or not password:
        st.error("Enter your username and password.")
        return

    activation = st.session_state.get("pending_access_activation")
    if activation and username != activation["username"]:
        st.error(
            "Sign in with the account that requested access to this property."
        )
        return

    record = get_user(username)
    if not check_password(record, password):
        st.error("Incorrect username or password.")
        return

    if activation:
        token = st.query_params.get("access_token")
        try:
            activate_property_access(str(token or ""), username)
        except MagicLinkError as exc:
            st.session_state.pop("pending_access_activation", None)
            if token:
                del st.query_params["access_token"]
            _flash("error", str(exc))
            st.rerun()
            return

        st.session_state.pop("pending_access_activation", None)
        if token:
            del st.query_params["access_token"]
        _finish_signin(username)
        return

    try:
        with st.spinner("Sending verification code..."):
            issue_otp(username, record["email"])
    except EmailError as exc:
        st.error(f"Password OK, but the verification email failed. {exc}")
        return

    st.session_state["pending_login"] = {
        "username": username,
        "email": record["email"],
    }
    st.rerun()


def _otp_step(pending):
    st.subheader("Verify it's you")
    st.info(
        f"The mail server accepted a verification email for "
        f"{mask_email(pending['email'])}. Delivery can take a few minutes; "
        "check spam/junk too. You can resend the code after the cooldown."
    )

    with st.form("otp_form"):
        code = st.text_input("Verification code", max_chars=6)
        verify = st.form_submit_button("Verify and sign in", type="primary")

    if verify:
        ok, message, restart = verify_otp(pending["username"], code)
        if ok:
            _finish_signin(pending["username"])
        elif restart:
            _reset_login()
            _flash("error", message)
            st.rerun()
        else:
            st.error(message)

    col1, col2, _ = st.columns([1, 1, 3])

    wait = can_resend()
    label = f"Resend code ({wait}s)" if wait else "Resend code"
    if col1.button(label, disabled=bool(wait)):
        try:
            issue_otp(pending["username"], pending["email"])
            st.success("The mail server accepted a new verification email.")
        except EmailError as exc:
            st.error(str(exc))

    if col2.button("Back"):
        _reset_login()
        st.rerun()


def _register_tab():
    with st.form("register_form"):
        name = st.text_input("Full name")
        username = st.text_input("Choose a username (lowercase letters, numbers, _)")
        email = st.text_input("Email (your verification codes are sent here)")
        account_label = st.selectbox("Account type", list(ACCOUNT_TYPES.keys()))
        password = st.text_input("Password (at least 8 characters)", type="password")
        confirm = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Create account", type="primary")

    if not submitted:
        return

    if password != confirm:
        st.error("Passwords do not match.")
        return

    ok, message = register_user(
        username, name, email, password, ACCOUNT_TYPES[account_label]
    )
    if not ok:
        st.error(message)
        return

    st.success(message + " Open the 'Sign in' tab to continue.")

    try:
        send_email(
            email.strip().lower(),
            "Welcome to 3D Room Tour",
            f"Hi {name.strip()},\n\nYour {account_label.split(' - ')[0].lower()} "
            f"account '{username.strip().lower()}' is ready. "
            "Sign in with your password and the verification code sent to your email.",
        )
        st.info(f"A welcome email was sent to {mask_email(email.strip().lower())}.")
    except EmailError as exc:
        st.warning(f"Account created, but the email could not be sent. {exc}")


def login_screen():
    _, centre, _ = st.columns([1, 2, 1])

    with centre:
        st.title("3D Room Tour")
        st.caption("Sign in to browse listings or manage your properties.")

        pending = st.session_state.get("pending_login")
        if pending:
            activation = st.session_state.get("pending_access_activation")
            if activation:
                st.info(
                    f"Sign in as @{activation['username']} to activate access to "
                    f"{activation['property_title']} with your username and password."
                )
            _otp_step(pending)
            return

        _show_flash()
        activation = st.session_state.get("pending_access_activation")
        if activation:
            st.info(
                f"The owner approved your request for {activation['property_title']}. "
                f"Sign in as @{activation['username']} with your normal username "
                "and password. The email link replaces the verification code for "
                "this activation."
            )
            _signin_tab()
            return

        tab_signin, tab_register = st.tabs(["Sign in", "Create account"])
        with tab_signin:
            _signin_tab()
        with tab_register:
            _register_tab()


render_login_page = login_screen
