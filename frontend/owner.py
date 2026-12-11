
from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st
from PIL import Image

from backend.analytics import get_owner_analytics
from backend.auth import mask_email
from backend.config import PROPERTY_STATUSES, ROLE_OWNER
from backend.magic_links import (
    MagicLinkError,
    approve_property_access_request,
    get_public_app_url,
    list_property_access_requests,
    resend_property_access_activation_link,
    review_property_access_request,
)
from backend.storage import (
    load_properties,
    add_property,
    property_lookup,
    row_for,
    save_upload,
    list_uploads,
    update_property_status,
)
from backend.media import create_blueprint, create_3d_depth_view
from frontend.session import logout, require_role
from frontend.Components import (
    paginate,
    render_property_status,
    render_sidebar_identity,
    render_upload,
)


def render_owner_page(auth):
    require_role(ROLE_OWNER)

    render_sidebar_identity(auth, "Owner")

    if st.sidebar.button("Logout", key="owner_logout", type="primary"):
        logout()

    st.title("Owner Dashboard")

    page = st.sidebar.radio(
        "Owner Menu",
        [
            "Add Property",
            "Upload & Generate",
            "My Uploaded Images",
            "Property Access Requests",
            "Analytics",
        ],
        key="owner_menu",
    )

    if page == "Add Property":
        page_owner_add_property(auth)

    elif page == "Upload & Generate":
        page_owner_upload(auth)

    elif page == "My Uploaded Images":
        page_owner_my_images(auth)

    elif page == "Property Access Requests":
        page_owner_property_access_requests(auth)

    elif page == "Analytics":
        page_owner_analytics(auth)


def page_owner_analytics(auth):
    require_role(ROLE_OWNER)
    st.title("Property Analytics")
    st.caption(
        "See which listings attract attention and whether viewers request access. "
        "A view is counted when a user opens a property's details."
    )

    analytics = get_owner_analytics(auth["username"])
    metrics = [
        ("Your properties", analytics["total_properties"], None),
        ("Properties viewed", analytics["properties_viewed"], None),
        ("Detail opens", analytics["total_detail_opens"], "Repeat opens are included."),
        ("Unique viewers", analytics["unique_viewers"], "Counted across your listings."),
        ("Requests after viewing", analytics["requests_after_view"], None),
        (
            "View-to-request rate",
            f"{analytics['view_to_request_rate']:.1f}%",
            "Based on unique viewer/property pairs.",
        ),
    ]
    for start in range(0, len(metrics), 3):
        metric_columns = st.columns(3)
        for column, (label, value, help_text) in zip(
            metric_columns, metrics[start : start + 3]
        ):
            with column:
                with st.container(border=True):
                    st.metric(label, value, help=help_text)

    st.subheader("Your listings")
    st.caption("The pie chart shows how your properties are distributed by status.")
    property_status = pd.DataFrame(analytics["properties_by_status"])
    status_columns = st.columns(2)

    with status_columns[0]:
        with st.container(border=True):
            st.markdown("**Properties by status**")
            if analytics["total_properties"]:
                inventory_pie = (
                    alt.Chart(property_status)
                    .mark_arc(outerRadius=110)
                    .encode(
                        theta=alt.Theta("properties:Q", title="Properties"),
                        color=alt.Color("status:N", title="Status"),
                        tooltip=[
                            alt.Tooltip("status:N", title="Status"),
                            alt.Tooltip("properties:Q", title="Properties"),
                        ],
                    )
                )
                st.altair_chart(inventory_pie, use_container_width=True)
            else:
                st.info("Add a property to see the status breakdown.")

    with status_columns[1]:
        with st.container(border=True):
            st.markdown("**Views by current status**")
            if analytics["total_detail_opens"]:
                view_status = pd.DataFrame(analytics["views_by_status"])
                status_bar = (
                    alt.Chart(view_status)
                    .mark_bar()
                    .encode(
                        x=alt.X("detail_opens:Q", title="Detail opens"),
                        y=alt.Y("status:N", sort="-x", title=None),
                        tooltip=[
                            alt.Tooltip("status:N", title="Status"),
                            alt.Tooltip("detail_opens:Q", title="Detail opens"),
                        ],
                    )
                )
                st.altair_chart(status_bar, use_container_width=True)
            else:
                st.info("Views by status will appear after users open property details.")

    st.divider()
    st.subheader("Visitor activity")
    st.caption(
        "A detail open is counted only when a user clicks **View details** on a listing."
    )
    property_rows = analytics["by_property"]
    property_data = pd.DataFrame(property_rows)

    if analytics["total_detail_opens"]:
        daily = pd.DataFrame(analytics["daily"]).set_index("date")
        st.markdown("**Activity over time**")
        st.line_chart(
            daily[["detail_opens", "unique_properties", "unique_viewers"]]
        )
        st.caption(
            "Daily detail opens include repeats; unique properties and viewers "
            "are counted once per day."
        )

        property_data["property"] = (
            property_data["property_id"] + ": " + property_data["title"]
        )
        property_column, price_column = st.columns(2)

        with property_column:
            with st.container(border=True):
                st.markdown("**Detail opens by property**")
                property_bar = (
                    alt.Chart(property_data)
                    .mark_bar()
                    .encode(
                        x=alt.X("detail_opens:Q", title="Detail opens"),
                        y=alt.Y("property:N", sort="-x", title=None),
                        tooltip=[
                            alt.Tooltip("property:N", title="Property"),
                            alt.Tooltip("detail_opens:Q", title="Detail opens"),
                            alt.Tooltip("unique_viewers:Q", title="Unique viewers"),
                            alt.Tooltip(
                                "requests_after_view:Q",
                                title="Requests after viewing",
                            ),
                        ],
                    )
                )
                st.altair_chart(property_bar, use_container_width=True)

        with price_column:
            with st.container(border=True):
                st.markdown("**Price and viewer interest**")
                scatter_data = property_data.copy()
                scatter_data["price_lakhs"] = pd.to_numeric(
                    scatter_data["price_lakhs"], errors="coerce"
                )
                scatter_data = scatter_data.dropna(subset=["price_lakhs"])
                if not scatter_data.empty:
                    scatter = (
                        alt.Chart(scatter_data)
                        .mark_circle(size=100)
                        .encode(
                            x=alt.X("price_lakhs:Q", title="Price (Lakhs)"),
                            y=alt.Y("detail_opens:Q", title="Detail opens"),
                            color=alt.Color("status:N", title="Current status"),
                            tooltip=[
                                alt.Tooltip("property:N", title="Property"),
                                alt.Tooltip(
                                    "price_lakhs:Q", title="Price (Lakhs)"
                                ),
                                alt.Tooltip(
                                    "detail_opens:Q", title="Detail opens"
                                ),
                                alt.Tooltip("status:N", title="Current status"),
                            ],
                        )
                    )
                    st.altair_chart(scatter, use_container_width=True)
                else:
                    st.info("There are no numeric property prices to compare.")
    else:
        st.info(
            "No property details have been opened yet. When a user opens a "
            "listing and clicks **View details**, activity will appear here."
        )

    st.divider()
    st.subheader("Access request interest")
    st.caption(
        "This compares unique user/property pairs that opened details with those "
        "that later requested access."
    )
    viewer_property_pairs = analytics["viewer_property_pairs"]
    if viewer_property_pairs:
        no_request_count = max(
            0, viewer_property_pairs - analytics["requests_after_view"]
        )
        conversion_data = pd.DataFrame(
            [
                {
                    "outcome": "Requested access",
                    "count": analytics["requests_after_view"],
                },
                {"outcome": "No request yet", "count": no_request_count},
            ]
        )
        conversion_pie = (
            alt.Chart(conversion_data)
            .mark_arc(innerRadius=65)
            .encode(
                theta=alt.Theta("count:Q", title="Viewer/property pairs"),
                color=alt.Color("outcome:N", title="Outcome"),
                tooltip=[
                    alt.Tooltip("outcome:N", title="Outcome"),
                    alt.Tooltip("count:Q", title="Viewer/property pairs"),
                ],
            )
        )
        st.altair_chart(conversion_pie, use_container_width=True)
    else:
        st.info("This chart will appear after users open property details.")

    st.divider()
    st.subheader("Detailed property metrics")
    if property_rows:
        table_data = property_data.rename(
            columns={
                "property_id": "Property ID",
                "title": "Property",
                "status": "Status",
                "detail_opens": "Detail opens",
                "unique_viewers": "Unique viewers",
                "requests_after_view": "Requests after viewing",
            }
        )
        st.dataframe(
            table_data[
                [
                    "Property ID",
                    "Property",
                    "Status",
                    "Detail opens",
                    "Unique viewers",
                    "Requests after viewing",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Add a property to see its detailed metrics.")

def page_owner_property_access_requests(auth):
    require_role(ROLE_OWNER)

    st.title("Property Access Requests")
    requests = list_property_access_requests(auth["username"])
    if not requests:
        st.info("No property access requests have been submitted.")
        return

    for request in requests:
        requested_at = datetime.fromtimestamp(request["created_at"]).astimezone()
        st.subheader(f"{request['prop_id']}: {request['property_title']}")
        st.write(
            f"Requested by **{request['name']}** (@{request['username']}) "
            f"— {request['email']}"
        )
        st.caption(
            f"Requested {requested_at.strftime('%Y-%m-%d %H:%M')} · "
            f"Status: {str(request['status']).replace('_', ' ').title()}"
        )

        if request["status"] == "pending":
            approve_col, decline_col, _ = st.columns([1, 1, 4])
            if approve_col.button(
                "Approve",
                key=f"approve_access_{request['request_id']}",
                type="primary",
            ):
                try:
                    recipient_email = approve_property_access_request(
                        request["request_id"],
                        auth["username"],
                        get_public_app_url(),
                    )
                except MagicLinkError as exc:
                    st.error(str(exc))
                else:
                    st.success(
                        "The mail server accepted the activation email for "
                        f"{mask_email(recipient_email)}. Access activates after "
                        "the user opens the link and signs in. Check Spam/Junk "
                        "if it does not appear in the inbox."
                    )
                    st.rerun()
            if decline_col.button(
                "Decline", key=f"decline_access_{request['request_id']}"
            ):
                try:
                    review_property_access_request(
                        request["request_id"], auth["username"], "declined"
                    )
                except MagicLinkError as exc:
                    st.error(str(exc))
                else:
                    st.success("Property access declined.")
                    st.rerun()
        elif request["status"] == "awaiting_activation":
            st.info("Approved. Waiting for the user to confirm through their email link.")
            resend_col, revoke_col, _ = st.columns([1, 1, 4])
            if resend_col.button(
                "Resend activation link",
                key=f"resend_activation_{request['request_id']}",
            ):
                try:
                    recipient_email = resend_property_access_activation_link(
                        request["request_id"],
                        auth["username"],
                        get_public_app_url(),
                    )
                except MagicLinkError as exc:
                    st.error(str(exc))
                else:
                    st.success(
                        "The mail server accepted a new activation link for "
                        f"{mask_email(recipient_email)}. Check Spam/Junk if it "
                        "does not appear in the inbox."
                    )
                    st.rerun()
            if revoke_col.button(
                "Revoke approval",
                key=f"revoke_access_{request['request_id']}",
            ):
                try:
                    review_property_access_request(
                        request["request_id"], auth["username"], "revoked"
                    )
                except MagicLinkError as exc:
                    st.error(str(exc))
                else:
                    st.success("Property approval revoked.")
                    st.rerun()
        elif request["status"] == "active":
            if st.button("Revoke access", key=f"revoke_access_{request['request_id']}"):
                try:
                    review_property_access_request(
                        request["request_id"], auth["username"], "revoked"
                    )
                except MagicLinkError as exc:
                    st.error(str(exc))
                else:
                    st.success("Property access revoked.")
                    st.rerun()

        st.divider()

def page_owner_add_property(auth):
    require_role(ROLE_OWNER)

    st.title("Add New Property")

    with st.form("add_property_form", clear_on_submit=True):
        title = st.text_input("Title")
        location = st.text_input("Location")

        c1, c2 = st.columns(2)

        area = c1.number_input(
            "Area (Sq.Ft)",
            min_value=1,
            value=1000,
            step=50,
        )

        price = c2.number_input(
            "Price (Lakhs)",
            min_value=1.0,
            value=50.0,
            step=5.0,
        )

        status = st.selectbox(
            "Status",
            PROPERTY_STATUSES,
        )

        submitted = st.form_submit_button("Add Property")

    if submitted:
        if not title.strip() or not location.strip():
            st.error("Title and Location are required.")

        else:
            new_id = add_property(
                auth["username"],
                title.strip(),
                location.strip(),
                int(area),
                float(price),
                status,
            )

            st.success(
                f"Property added with ID {new_id}. "
                "Upload its images from 'Upload & Generate'."
            )

    props = load_properties()

    my_props = props[
        props["Owner"] == auth["username"]
    ]

    st.subheader("My Properties")

    if my_props.empty:
        st.info("You haven't added any properties yet.")

    else:
        st.dataframe(
            my_props.drop(columns=["Owner"]),
            use_container_width=True,
        )

        st.subheader("Update Property Status")
        for _, property_row in my_props.iterrows():
            prop_id = str(property_row["ID"])
            title = str(property_row["Title"])
            current_status = (
                property_row["Status"]
                if property_row["Status"] in PROPERTY_STATUSES
                else None
            )

            with st.container(border=True):
                st.markdown(f"**{prop_id}: {title}**")
                st.caption("Current status")
                render_property_status(current_status)
                status_columns = st.columns(len(PROPERTY_STATUSES))
                for column, status in zip(status_columns, PROPERTY_STATUSES):
                    if column.button(
                        status,
                        key=f"property_status_{prop_id}_{status}",
                        type="primary" if status == current_status else "secondary",
                        disabled=status == current_status,
                        use_container_width=True,
                    ):
                        try:
                            update_property_status(
                                auth["username"], prop_id, status
                            )
                        except ValueError as exc:
                            st.error(str(exc))
                        else:
                            st.rerun()


def page_owner_upload(auth):
    require_role(ROLE_OWNER)

    st.title("Architectural Sketch & 3D Studio")

    props = load_properties()

    my_props = props[
        props["Owner"] == auth["username"]
    ]

    if my_props.empty:
        st.info(
            "Add a property first (page 'Add Property'), "
            "then come back to upload its images."
        )
        return

    options = (
        my_props["ID"] + " - " + my_props["Title"]
    ).tolist()

    prop_choice = st.selectbox(
        "Select Your Property Listing:",
        options,
    )

    c_slide1, c_slide2 = st.columns(2)

    blur_intensity = c_slide1.slider(
        "Blueprint Line Detail",
        5,
        51,
        21,
        step=2,
    )

    depth_offset = c_slide2.slider(
        "3D Parallax Shift",
        5,
        35,
        12,
    )

    uploaded = st.file_uploader(
        "Upload Room, Elevation, or Floorplan Photo",
        type=["jpg", "jpeg", "png"],
    )

    if uploaded:
        orig = Image.open(uploaded)

        blueprint = create_blueprint(
            orig,
            blur_intensity,
        )

        threed = create_3d_depth_view(
            orig,
            depth_offset,
        )

        col1, col2, col3 = st.columns(3)

        col1.image(
            orig,
            caption="Original Photo",
            use_container_width=True,
        )

        col2.image(
            blueprint,
            caption="Architectural Blueprint",
            use_container_width=True,
        )

        col3.image(
            threed,
            caption="3D Depth View",
            use_container_width=True,
        )

        prop_id = prop_choice.split(" - ")[0]

        if st.button("Publish Visuals to Property Portal"):

            if prop_id not in my_props["ID"].values:
                st.error(
                    "You can only publish images to your own listings."
                )
                st.stop()

            save_upload(
                prop_id,
                orig,
                blueprint,
                threed,
                auth["username"],
            )

            st.success(
                f"Published to {prop_id}! "
                "See it in 'My Uploaded Images'."
            )


def page_owner_my_images(auth):
    require_role(ROLE_OWNER)

    st.title("My Uploaded Images")

    uploads = list_uploads(
        uploader=auth["username"]
    )

    if not uploads:
        st.info("You haven't uploaded any images yet.")
        return

    lookup = property_lookup()

    st.caption(
        f"You have uploaded {len(uploads)} image set(s), newest first."
    )

    for upload in paginate(uploads, "owner_images"):
        render_upload(
            upload,
            row_for(lookup, upload["prop_id"]),
            "owner",
            pdf_recipient_email=auth["email"],
        )
