

import streamlit as st

from backend.analytics import AnalyticsError, record_property_view
from backend.config import ROLE_USER
from backend.magic_links import (
    MagicLinkError,
    create_property_access_request,
    get_property_access_status,
    has_property_access,
)
from backend.storage import load_properties, property_lookup, row_for, list_uploads
from frontend.session import logout, require_role
from frontend.Components import (
    paginate,
    render_property_status,
    render_sidebar_identity,
    render_upload,
)


def page_user_listings(auth):
    require_role(ROLE_USER)
    st.title("Active Property Inventory")

    props = load_properties()

    if props.empty:
        st.info("No properties have been listed yet.")
        return

    st.dataframe(props, use_container_width=True)
    st.divider()
    selected_property_key = f"selected_property_details_{auth['username']}"
    selected_property_id = st.session_state.get(selected_property_key)

    for _, row in props.iterrows():
        uploads = list_uploads(prop_id=row["ID"])

        label = (
            f"{row['ID']}: {row['Title']} ({row['Location']}) - "
            f"₹{row['Price (Lakhs)']} Lakhs [{row['Status']}] - "
            f"{len(uploads)} upload(s)"
        )

        with st.expander(label, expanded=selected_property_id == row["ID"]):
            if selected_property_id != row["ID"]:
                if st.button(
                    "View details",
                    key=f"view_property_{auth['username']}_{row['ID']}",
                ):
                    try:
                        record_property_view(auth["username"], row["ID"])
                    except AnalyticsError as exc:
                        st.error(str(exc))
                    else:
                        st.session_state[selected_property_key] = row["ID"]
                        st.rerun()
                continue

            if st.button(
                "Close details",
                key=f"close_property_{auth['username']}_{row['ID']}",
            ):
                st.session_state.pop(selected_property_key, None)
                st.rerun()

            render_property_status(row["Status"])
            access_status = get_property_access_status(
                auth["username"], row["ID"]
            )
            property_is_sold = (
                str(row["Status"]).strip().casefold() == "sold"
            )
            if property_is_sold:
                st.info("This property has been sold. Its images are unavailable.")
            elif has_property_access(auth["username"], row["ID"]):
                if uploads:
                    for upload in uploads:
                        render_upload(
                            upload,
                            row.to_dict(),
                            "listing",
                            show_title=False,
                            pdf_recipient_email=auth["email"],
                        )
                else:
                    st.info("No images have been uploaded for this listing yet.")
            elif access_status == "pending":
                st.info("Your access request is waiting for the property owner.")
            elif access_status == "awaiting_activation":
                st.info(
                    "The owner approved your request. Open the activation link in "
                    "your email and sign in to enable image access."
                )
            else:
                if access_status == "declined":
                    st.info("Your previous request was declined. You can request again.")
                elif access_status == "revoked":
                    st.info("Your access was revoked. You can request access again.")

                if st.button(
                    "Request property access",
                    key=f"request_access_{auth['username']}_{row['ID']}",
                ):
                    try:
                        create_property_access_request(
                            auth["username"], row["ID"]
                        )
                    except MagicLinkError as exc:
                        st.error(str(exc))
                    else:
                        st.success("Your request was sent to the property owner.")
                        st.rerun()


def page_user_gallery(auth):
    require_role(ROLE_USER)
    st.title("Image Gallery - All Uploads")

    uploads = [
        upload
        for upload in list_uploads()
        if has_property_access(auth["username"], upload["prop_id"])
    ]

    if not uploads:
        st.info(
            "There are no images you can access yet. Request access from "
            "Property Listings to see a property's images."
        )
        return

    lookup = property_lookup()

    for upload in paginate(uploads, "user_gallery"):
        render_upload(
            upload,
            row_for(lookup, upload["prop_id"]),
            "gallery",
            pdf_recipient_email=auth["email"],
        )


def render_user_page(auth):
    require_role(ROLE_USER)

    render_sidebar_identity(auth, "User")

    if st.sidebar.button("Logout", key="user_logout", type="primary"):
        logout()

    page = st.sidebar.radio(
        "User Menu",
        ["Property Listings", "Image Gallery"]
    )

    if page == "Property Listings":
        page_user_listings(auth)
    else:
        page_user_gallery(auth)
