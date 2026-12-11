import streamlit as st

from backend.auth import EmailError, send_email
from backend.config import PAGE_SIZE
from backend.storage import load_upload_images
from backend.media import build_property_brochure


def render_sidebar_identity(auth, role_label):
    st.sidebar.markdown("### 3D Room Tour")
    st.sidebar.caption(f"{role_label} workspace")
    st.sidebar.markdown(f"Signed in as **@{auth['username']}**")
    st.sidebar.divider()


def render_property_status(status):
    styles = {
        "Available": ("status-available", "Available"),
        "Reserved": ("status-reserved", "Reserved"),
        "Sold": ("status-sold", "Property sold"),
    }
    css_class, label = styles.get(
        str(status), ("status-unknown", "Status unavailable")
    )
    st.markdown(
        f'<span class="property-status {css_class}">{label}</span>',
        unsafe_allow_html=True,
    )


def paginate(items, key):
    if not items:
        return []
    pages = (len(items) - 1) // PAGE_SIZE + 1
    page = 1
    if pages > 1:
        page = st.number_input("Page", min_value=1, max_value=pages, value=1, step=1, key=f"page_{key}")
        st.caption(f"Page {page} of {pages} - {len(items)} uploads in total")
    start = (page - 1) * PAGE_SIZE
    return items[start:start + PAGE_SIZE]


def brochure_button(row, assets, key, recipient_email):
    state_key = f"brochure_{key}"
    with st.container(border=True):
        st.caption("Brochure tools")
        prepare_col, email_col, download_col = st.columns([1, 1, 1])
        if prepare_col.button(
            "Prepare Brochure",
            key=f"prep_{key}",
            type="primary",
            use_container_width=True,
        ):
            st.session_state[state_key] = build_property_brochure(
                assets["orig"], assets["blueprint"], assets["threed"], row
            )

        if state_key not in st.session_state:
            return

        pdf_data = st.session_state[state_key]
        if recipient_email and email_col.button(
            "Export PDF to email",
            key=f"email_pdf_{key}",
            use_container_width=True,
        ):
            try:
                send_email(
                    recipient_email,
                    f"Property brochure: {row['ID']}",
                    "Attached is the property brochure you requested.",
                    attachment=(f"{row['ID']}_brochure.pdf", pdf_data),
                )
            except EmailError as exc:
                st.error(f"Could not email the PDF: {exc}")
            else:
                st.success("The PDF was sent to your registered email.")

        download_col.download_button(
            "Download Brochure",
            data=pdf_data,
            file_name=f"{row['ID']}_brochure.pdf",
            mime="application/pdf",
            key=f"dl_{key}",
            use_container_width=True,
        )


def render_upload(
    upload,
    row,
    key_prefix,
    show_title=True,
    pdf_recipient_email=None,
):
    assets = load_upload_images(upload["path"])
    meta = upload["meta"]
    if show_title:
        st.subheader(f"{row['ID']}: {row['Title']} - {row['Location']}")
    st.caption(
        f"{row['Area (Sq.Ft)']} Sq.Ft  ·  ₹{row['Price (Lakhs)']} Lakhs  ·  {row['Status']}  ·  "
        f"Uploaded by **{meta['uploaded_by']}** on {meta['uploaded_at']}"
    )
    c1, c2, c3 = st.columns(3)
    c1.image(assets["orig"], caption="Site Photo", use_container_width=True)
    c2.image(assets["blueprint"], caption="Blueprint Render", use_container_width=True)
    c3.image(assets["threed"], caption="3D View", use_container_width=True)
    brochure_button(
        row,
        assets,
        f"{key_prefix}_{upload['upload_id']}",
        pdf_recipient_email,
    )
    st.divider()