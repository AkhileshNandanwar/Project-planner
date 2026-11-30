import streamlit as st
import pandas as pd
from datetime import date, timedelta
from database import init_db, entities, resources, db
import planner as p
from calendar_view import calendar_data, styled
from excel_utils import template, import_bookings, export
import auth
import roadmap
import time

st.set_page_config(
    page_title="Security Project Planner",
    layout="wide",
    page_icon="🗓️"
)

from ui import apply_theme

apply_theme()
init_db()

# Roadmap synchronization is not performed during startup.


# ==========================================
# INITIAL ADMIN SETUP
# ==========================================

if not auth.has_users():

    st.title("🔐 Project Planner — Initial Setup")

    st.info(
        "Create the first administrator account. "
        "This setup screen disappears after the first "
        "account is created."
    )

    with st.form("first_admin"):

        username = st.text_input("Admin username")
        fullname = st.text_input("Full name")
        email = st.text_input("Email (optional)")

        password = st.text_input(
            "Password", type="password"
        )

        confirm = st.text_input(
            "Confirm password", type="password"
        )

        submit = st.form_submit_button(
            "Create administrator"
        )

    if submit:

        try:

            if password != confirm:
                raise ValueError("Passwords do not match.")

            auth.create_user(
                username,
                fullname,
                email,
                password,
                "SYSTEM_ADMIN"
            )

            st.success(
                "Administrator created. "
                "Refresh the page to log in."
            )

        except Exception as e:
            st.error(str(e))

    st.stop()


# ==========================================
# LOGIN
# ==========================================

if "user" not in st.session_state:

    st.markdown(
        '<div class="login-brand">PROJECTPLANNER</div>',
        unsafe_allow_html=True
    )

    st.title("Sign in")

    st.caption(
        "Security Assessment Booking Portal · "
        "Authorized users only"
    )

    with st.form("login"):

        username = st.text_input("Username")

        password = st.text_input(
            "Password",
            type="password"
        )

        submit = st.form_submit_button(
            "Sign in",
            use_container_width=True,
            type="primary"
        )

    if submit:

        u = auth.authenticate(username, password)

        if u:

            st.session_state.user = u

            st.session_state.last_activity = time.time()

            st.session_state.password_version = (
                auth.user_by_username(
                    u["username"]
                )["password_hash"]
            )

            auth.log_action(
                u["username"], "LOGIN"
            )

            st.rerun()

        else:

            st.error(
                "Incorrect username/password "
                "or account disabled."
            )

    st.stop()


# ==========================================
# SESSION VALIDATION
# ==========================================

user = st.session_state.user

fresh = auth.user_by_username(user["username"])

if (
    not fresh
    or not fresh["active"]
    or time.time()
    - st.session_state.get("last_activity", 0) > 1800
    or fresh["password_hash"]
    != st.session_state.get("password_version")
):

    st.session_state.clear()
    st.rerun()

st.session_state.last_activity = time.time()

user.update({
    k: fresh[k]
    for k in (
        "role",
        "entities",
        "must_change_password",
        "full_name"
    )
})


# ==========================================
# SIDEBAR
# ==========================================

st.sidebar.markdown("### ProjectPlanner")

st.sidebar.caption("SECURITY ASSESSMENT PORTAL")

st.sidebar.write(f"**{user['full_name']}**")

st.sidebar.caption(
    f"Role: {user['role'].replace('_', ' ').title()}"
)

if st.sidebar.button("Log out"):

    auth.log_action(
        user["username"], "LOGOUT"
    )

    st.session_state.clear()
    st.rerun()


# ==========================================
# COMMON DATA
# ==========================================

ents = entities()
people = resources()

names = [
    e["name"] for e in ents
]

labels = {
    r["id"]: r["name"] + " (" + r["manager"] + ")"
    for r in people
}


# ==========================================
# COMMON FUNCTIONS
# ==========================================

def table(records):

    if records:

        st.dataframe(
            records,
            hide_index=True,
            use_container_width=True
        )

    else:
        st.info("No records.")


def done(message):

    roadmap.sync()

    st.session_state.notice = message

    st.rerun()


def filters():

    a, b, c, d = st.columns(4)

    manager = a.selectbox(
        "Manager",
        ["All"] + sorted({
            e["manager"] for e in ents
        })
    )

    entity = b.selectbox(
        "Entity",
        ["All"] + [
            e["name"]
            for e in ents
            if manager == "All"
            or e["manager"] == manager
        ]
    )

    year = c.number_input(
        "Year",
        2000,
        2100,
        date.today().year
    )

    month = d.selectbox(
        "Month",
        range(1, 13),
        index=date.today().month - 1
    )

    return (
        int(year),
        month,
        None if manager == "All" else manager,
        None if entity == "All" else entity
    )


if "notice" in st.session_state:

    st.success(
        st.session_state.pop("notice")
    )


# ==========================================
# ROLE BASED ACCESS
# ==========================================

role = user["role"]

is_spoc = role == "ENTITY_SPOC"

internal = role in auth.INTERNAL

can_manage = role in {
    "INTERNAL_MANAGER",
    "SYSTEM_ADMIN"
}

admin = role == "SYSTEM_ADMIN"


# ==========================================
# NAVIGATION
# ==========================================

if is_spoc:

    nav = [
        "Client Dashboard",
        "Book a Slot",
        "My Bookings"
    ]

elif role == "INTERNAL_VIEWER":

    nav = [
        "Dashboard",
        "Team Planner"
    ]

elif can_manage:

    nav = [
        "Dashboard",
        "New Booking",
        "Team Planner",
        "Manage Bookings",
        "Leave & Holidays",
        "Excel Import / Export",
        "Roadmap Sync"
    ]

    if admin:

        nav += [
            "User Management",
            "Entity & Resource Management",
            "Audit Log"
        ]

else:

    st.error("Invalid user role.")
    st.stop()


page = st.sidebar.radio(
    "Navigation",
    nav,
    key="nav_page"
)


try:

    # ======================================
    # CLIENT SPOC PORTAL
    # ======================================

    if is_spoc:

        allowed = user["entities"]

        if not allowed:

            st.error(
                "Your account has no entity assignment. "
                "Contact the administrator."
            )

            st.stop()


        # ==================================
        # CLIENT DASHBOARD
        # ==================================

        if page == "Client Dashboard":

            scoped = [
                b for b in p.bookings()
                if b["entity"] in allowed
                and b["status"] == "Confirmed"
            ]

            st.title(
                f"Welcome, {user['full_name']} 👋"
            )

            st.caption(
                "Book and track security assessments "
                "for your assigned entity/entities."
            )

            upcoming_dates = sorted(
                bk["start_date"]
                for bk in scoped
                if bk["start_date"] >= str(date.today())
            )

            a, b, c = st.columns(3)

            a.metric(
                "Active Bookings",
                sum(
                    bk["end_date"] >= str(date.today())
                    for bk in scoped
                )
            )

            b.metric(
                "Applications",
                len({
                    (
                        bk["entity"],
                        bk["application_id"]
                    )
                    for bk in scoped
                })
            )

            c.metric(
                "Next Assessment",
                p.day(
                    upcoming_dates[0]
                ).strftime("%d %b")
                if upcoming_dates
                else "—"
            )

            st.subheader("Upcoming assessments")

            upcoming = sorted(
                [
                    bk for bk in scoped
                    if bk["end_date"] >= str(date.today())
                ],
                key=lambda x: x["start_date"]
            )

            # Tester names are intentionally hidden.

            table([
                {
                    k: bk[k]
                    for k in [
                        "entity",
                        "application_name",
                        "start_date",
                        "end_date",
                        "status"
                    ]
                }
                for bk in upcoming[:10]
            ])

            st.subheader("Quick actions")

            a, b = st.columns(2)

            a.button(
                "＋ Book an Assessment",
                type="primary",
                on_click=lambda: st.session_state.update(
                    nav_page="Book a Slot"
                )
            )

            b.button(
                "View All Bookings",
                on_click=lambda: st.session_state.update(
                    nav_page="My Bookings"
                )
            )

            st.caption(
                "Assigned entities: "
                + ", ".join(allowed)
            )


        # ==================================
        # CLIENT SLOT BOOKING
        # ==================================

        elif page == "Book a Slot":

            st.title("Book a Security Assessment")

            entity = st.selectbox(
                "Entity",
                allowed
            )

            eligible_apps = st.text_input(
                "Application ID",
                placeholder="e.g. BNL-APP-001"
            )

            appname = st.text_input(
                "Application name"
            )

            a, b = st.columns(2)

            start = a.date_input(
                "Preferred start date",
                min_value=date.today(),
                value=date.today() + timedelta(days=7)
            )

            duration = b.number_input(
                "Duration (working days)",
                1,
                90,
                5
            )

            end = p.end_for_duration(
                start,
                int(duration)
            )

            st.caption(
                f"Assessment ends on {end:%d %b %Y}."
            )

            st.caption(
                "Only dates with full assessment "
                "availability can be booked. "
                "Weekends and configured holidays "
                "are excluded."
            )

            searchkey = (
                entity,
                eligible_apps,
                appname,
                start,
                end
            )

            if st.button(
                "Check available slots",
                type="primary"
            ):

                if (
                    not eligible_apps.strip()
                    or not appname.strip()
                ):

                    st.error(
                        "Application ID and name are required."
                    )

                else:

                    st.session_state.spoc_search = (
                        searchkey
                    )

            if (
                st.session_state.get("spoc_search")
                == searchkey
            ):

                result = p.availability(
                    entity,
                    start,
                    end
                )

                st.caption(
                    "Available assessment windows "
                    "are shown below."
                )

                choices = [
                    {
                        **r,
                        "start_date": start,
                        "end_date": end
                    }
                    for r in result
                    if r["available"]
                ]

                if not choices:

                    st.warning(
                        "Requested dates unavailable. "
                        "Showing alternative slots "
                        "within the next 90 days."
                    )

                    choices = p.alternatives(
                        entity,
                        start,
                        end
                    )

                # Display each date range only once.

                choices = sorted(
                    {
                        (
                            str(r["start_date"]),
                            str(r["end_date"])
                        ): r
                        for r in choices
                    }.values(),
                    key=lambda r: (
                        r["start_date"],
                        r["end_date"]
                    )
                )

                if choices:

                    idx = st.selectbox(
                        "Select slot",
                        range(len(choices)),
                        format_func=lambda i: (
                            f"{choices[i]['start_date']} "
                            f"to {choices[i]['end_date']}"
                        )
                    )

                    if st.button(
                        "Submit booking",
                        type="primary"
                    ):

                        r = choices[idx]

                        bid = p.spoc_book(
                            user["id"],
                            entity,
                            eligible_apps,
                            appname,
                            r["start_date"],
                            r["end_date"]
                        )

                        auth.log_action(
                            user["username"],
                            "BOOKING_CREATED",
                            f"BK-{bid:05d}; "
                            f"{entity}; {appname}"
                        )

                        st.session_state.pop(
                            "spoc_search",
                            None
                        )

                        done(
                            f"Booking BK-{bid:05d} "
                            "created and confirmed."
                        )

                else:

                    st.warning(
                        "No suitable dates found. "
                        "Please contact the internal planner."
                    )


        # ==================================
        # CLIENT BOOKING HISTORY
        # ==================================

        elif page == "My Bookings":

            st.title("My Entity Bookings")

            scoped = [
                b for b in p.bookings()
                if b["entity"] in allowed
            ]

            # Do not display tester names or resource IDs.

            table([
                {
                    k: b[k]
                    for k in [
                        "id",
                        "entity",
                        "application_id",
                        "application_name",
                        "start_date",
                        "end_date",
                        "status"
                    ]
                }
                for b in scoped
            ])

            active = [
                b for b in scoped
                if b["status"] == "Confirmed"
            ]

            if active:

                st.subheader("Request cancellation")

                bid = st.selectbox(
                    "Booking",
                    [b["id"] for b in active],
                    format_func=lambda i: next(
                        f"BK-{i:05d} | "
                        f"{b['entity']} | "
                        f"{b['application_name']}"
                        for b in active
                        if b["id"] == i
                    )
                )

                st.warning(
                    "Cancellation is immediate "
                    "in this prototype."
                )

                if (
                    st.checkbox("Confirm cancellation")
                    and st.button("Cancel booking")
                ):

                    p.spoc_cancel(
                        user["id"],
                        bid
                    )

                    auth.log_action(
                        user["username"],
                        "BOOKING_CANCELLED",
                        f"BK-{bid:05d}"
                    )

                    done("Booking cancelled.")


    # ======================================
    # INTERNAL DASHBOARD
    # ======================================

    elif page == "Dashboard":

        bs = p.bookings()

        st.title("Internal Dashboard")

        a, b, c, d = st.columns(4)

        a.metric(
            "Managers",
            len({
                e["manager"] for e in ents
            })
        )

        b.metric(
            "Entities",
            len(ents)
        )

        c.metric(
            "Resources",
            len(people)
        )

        d.metric(
            "Confirmed bookings",
            sum(
                x["status"] == "Confirmed"
                for x in bs
            )
        )

        st.subheader("Recent bookings")

        table(bs[:10])


    # ======================================
    # INTERNAL NEW BOOKING
    # ======================================

    elif page == "New Booking":

        st.title("New Booking")

        entity = st.selectbox(
            "Entity",
            names
        )

        st.write(
            "Manager:",
            next(
                e["manager"]
                for e in ents
                if e["name"] == entity
            )
        )

        a, b = st.columns(2)

        aid = a.text_input(
            "Application ID"
        )

        name = b.text_input(
            "Application name"
        )

        start = a.date_input(
            "Start date"
        )

        end = b.date_input(
            "End date",
            date.today() + timedelta(days=4)
        )

        by = st.text_input(
            "Booked by",
            user["full_name"]
        )

        key = (
            entity,
            aid,
            name,
            start,
            end,
            by
        )

        if st.button("Check availability"):

            st.session_state.search = key

        if st.session_state.get("search") == key:

            result = p.availability(
                entity,
                start,
                end
            )

            table([
                {
                    k: r[k]
                    for k in [
                        "name",
                        "manager",
                        "available",
                        "projects",
                        "existing",
                        "leave"
                    ]
                }
                for r in result
            ])

            options = [
                {
                    **r,
                    "start_date": start,
                    "end_date": end
                }
                for r in result
                if r["available"]
            ]

            if not options:

                st.warning(
                    "No eligible resource available. "
                    "Searching next 90 days."
                )

                options = p.alternatives(
                    entity,
                    start,
                    end
                )

            if options:

                i = st.selectbox(
                    "Select allocation",
                    range(len(options)),
                    format_func=lambda i: (
                        f"{options[i]['name']} | "
                        f"{options[i]['start_date']} to "
                        f"{options[i]['end_date']} | "
                        f"{options[i]['projects']} "
                        "existing projects"
                    )
                )

                if st.button("Confirm booking"):

                    r = options[i]

                    bid = p.book(
                        entity,
                        r["id"],
                        aid,
                        name,
                        r["start_date"],
                        r["end_date"],
                        by
                    )

                    done(
                        f"Booking BK-{bid:05d} confirmed."
                    )


    # ======================================
    # TEAM PLANNER
    # ======================================

    elif page == "Team Planner":

        year, month, manager, entity = filters()

        data, states, summary = calendar_data(
            year,
            month,
            manager,
            entity
        )

        st.caption(
            "Green free, blue allocated, "
            "purple multiple, red leave, "
            "orange conflict, grey weekend, "
            "yellow holiday."
        )

        if not data.empty:

            st.dataframe(
                styled(data, states),
                hide_index=True,
                use_container_width=True
            )

            table(summary)

        else:

            st.info("No resources.")


    # ======================================
    # MANAGE BOOKINGS
    # ======================================

    elif page == "Manage Bookings":

        bs = p.bookings()

        manager = st.selectbox(
            "Manager",
            ["All"] + sorted({
                r["manager"]
                for r in people
            })
        )

        bs = [
            b for b in bs
            if manager == "All"
            or b["manager"] == manager
        ]

        table(bs)

        active = {
            b["id"]: b
            for b in bs
            if b["status"] == "Confirmed"
        }

        if active:

            i = st.selectbox(
                "Booking",
                list(active),
                format_func=lambda i: (
                    f"BK-{i:05d} | "
                    f"{active[i]['application_name']}"
                )
            )

            r = active[i]

            action = st.radio(
                "Action",
                [
                    "Edit / reassign",
                    "Cancel"
                ],
                horizontal=True
            )

            with st.form(f"manage_{i}_{action}"):

                if action != "Cancel":

                    ids = [
                        x["id"]
                        for x in resources(r["entity"])
                    ]

                    rid = st.selectbox(
                        "Resource",
                        ids,
                        index=ids.index(r["resource_id"]),
                        format_func=lambda i: labels[i]
                    )

                    aid = st.text_input(
                        "Application ID",
                        r["application_id"]
                    )

                    name = st.text_input(
                        "Application name",
                        r["application_name"]
                    )

                    a = st.date_input(
                        "Start",
                        p.day(r["start_date"])
                    )

                    b = st.date_input(
                        "End",
                        p.day(r["end_date"])
                    )

                    by = st.text_input(
                        "Booked by",
                        r["booked_by"]
                    )

                reason = st.text_input(
                    "Reason for change"
                )

                confirm = st.checkbox(
                    "Confirm change"
                )

                submit = st.form_submit_button(
                    "Save"
                )

                if submit and confirm:

                    if not reason.strip():

                        raise ValueError(
                            "Enter a reason for the change."
                        )

                    if action == "Cancel":

                        p.cancel(i)

                        auth.log_action(
                            user["username"],
                            "BOOKING_CANCELLED",
                            f"BK-{i:05d}; reason: {reason}"
                        )

                    else:

                        p.book(
                            r["entity"],
                            rid,
                            aid,
                            name,
                            a,
                            b,
                            by,
                            booking_id=i
                        )

                        auth.log_action(
                            user["username"],
                            "BOOKING_UPDATED",
                            f"BK-{i:05d}; "
                            f"tester {r['resource_id']} "
                            f"-> {rid}; reason: {reason}"
                        )

                    done("Booking updated.")


    # ======================================
    # LEAVE AND HOLIDAY MANAGEMENT
    # ======================================

    elif page == "Leave & Holidays":

        l, h = st.tabs([
            "Leaves",
            "Holidays"
        ])

        with l:

            with st.form("leave"):

                rid = st.selectbox(
                    "Resource",
                    list(labels),
                    format_func=lambda i: labels[i]
                )

                a = st.date_input("Start")
                b = st.date_input("End")

                reason = st.text_input(
                    "Reason",
                    "Planned leave"
                )

                submit = st.form_submit_button(
                    "Add leave"
                )

                if submit:

                    n = p.add_leave(
                        rid,
                        a,
                        b,
                        reason
                    )

                    done(
                        f"Leave saved. "
                        f"{n} existing booking(s) overlap; "
                        "review calendar conflicts."
                    )

            ls = p.leaves()

            table(ls)

            if ls:

                i = st.selectbox(
                    "Leave to remove",
                    [r["id"] for r in ls],
                    format_func=lambda i: next(
                        f"{r['resource']} | "
                        f"{r['start_date']} to "
                        f"{r['end_date']}"
                        for r in ls
                        if r["id"] == i
                    )
                )

                if (
                    st.checkbox("Confirm leave removal")
                    and st.button("Remove leave")
                ):

                    p.remove_leave(i)

                    done("Leave removed.")

        with h:

            with st.form("holiday"):

                d = st.date_input(
                    "Holiday date"
                )

                name = st.text_input(
                    "Holiday name"
                )

                submit = st.form_submit_button(
                    "Add holiday"
                )

                if submit:

                    p.add_holiday(d, name)

                    done("Holiday saved.")

            hs = p.holidays()

            table(hs)

            if hs:

                d = st.selectbox(
                    "Holiday to remove",
                    [
                        r["holiday_date"]
                        for r in hs
                    ]
                )

                if (
                    st.checkbox("Confirm holiday removal")
                    and st.button("Remove holiday")
                ):

                    p.remove_holiday(d)

                    done("Holiday removed.")


    # ======================================
    # EXCEL IMPORT AND EXPORT
    # ======================================

    elif page == "Excel Import / Export":

        st.subheader("Import existing bookings")

        st.download_button(
            "Download import template",
            template(),
            "import_template.xlsx"
        )

        f = st.file_uploader(
            "Upload completed template",
            type=["xlsx"]
        )

        if f:

            content = f.getvalue()

            result = import_bookings(content)

            table(result)

            if result and all(
                r["Status"] == "Valid"
                for r in result
            ):

                if st.button("Confirm import"):

                    result = import_bookings(
                        content,
                        True
                    )

                    if all(
                        r["Status"] == "Valid"
                        for r in result
                    ):

                        done(
                            f"Imported {len(result)} bookings."
                        )

                    else:

                        st.error("Import rolled back.")

                        table(result)

            else:

                st.warning(
                    "Correct rejected rows before importing."
                )

        st.subheader("Export Excel")

        st.caption(
            "Calendar and summary follow filters; "
            "bookings, leaves and holidays "
            "include all records."
        )

        year, month, manager, entity = filters()

        st.download_button(
            "Download Excel report",
            export(
                year,
                month,
                manager,
                entity
            ),
            f"planner_{year}_{month:02}.xlsx"
        )


    # ======================================
    # USER MANAGEMENT
    # ======================================

    elif page == "User Management":

        st.title("User & Entity Access Management")

        with st.expander(
            "Create user",
            expanded=True
        ):

            with st.form("newuser"):

                a, b = st.columns(2)

                uname = a.text_input(
                    "Username"
                )

                fullname = b.text_input(
                    "Full name"
                )

                email = a.text_input(
                    "Email (optional)"
                )

                rolepick = b.selectbox(
                    "Role",
                    auth.ROLES
                )

                entitypick = st.multiselect(
                    "Assigned entity/entities",
                    names
                )

                temp = a.text_input(
                    "Password",
                    type="password"
                )

                temp2 = b.text_input(
                    "Confirm password",
                    type="password"
                )

                create = st.form_submit_button(
                    "Create account"
                )

            if create:

                try:

                    if temp != temp2:

                        raise ValueError(
                            "Passwords do not match."
                        )

                    auth.create_user(
                        uname,
                        fullname or uname,
                        email,
                        temp,
                        rolepick,
                        entitypick
                        if rolepick == "ENTITY_SPOC"
                        else []
                    )

                    done(
                        f"User {uname} created. "
                        "They can sign in immediately."
                    )

                except Exception as e:

                    st.error(str(e))

        users = auth.list_users()

        table([
            {
                k: v
                for k, v in u.items()
                if k not in (
                    "must_change_password",
                    "entities"
                )
            } | {
                "assigned_entities": ", ".join(
                    u["entities"]
                )
            }
            for u in users
        ])

        if users:

            selected = st.selectbox(
                "Manage user",
                [u["id"] for u in users],
                format_func=lambda i: next(
                    f"{u['username']} — {u['role']}"
                    for u in users
                    if u["id"] == i
                )
            )

            target = next(
                u for u in users
                if u["id"] == selected
            )

            with st.form("edituser"):

                assigned = st.multiselect(
                    "Entities",
                    names,
                    default=target["entities"],
                    disabled=(
                        target["role"] != "ENTITY_SPOC"
                    )
                )

                active = st.checkbox(
                    "Account active",
                    value=bool(target["active"])
                )

                newpw = st.text_input(
                    "Reset password (leave blank to keep)",
                    type="password"
                )

                save = st.form_submit_button(
                    "Save access changes"
                )

            if save:

                if selected == user["id"] and not active:

                    raise ValueError(
                        "Cannot disable your own account."
                    )

                if newpw and len(newpw) < 12:

                    raise ValueError(
                        "Password must be at least "
                        "12 characters."
                    )

                auth.set_user_entities(
                    selected,
                    assigned
                )

                auth.set_active(
                    selected,
                    active
                )

                if newpw:

                    auth.reset_password(
                        selected,
                        newpw
                    )

                done("User settings saved.")


    # ======================================
    # ROADMAP SYNCHRONIZATION
    # ======================================

    elif page == "Roadmap Sync":

        st.title("Roadmap Excel synchronization")

        state = roadmap.status()

        st.write(state)

        st.caption(
            "Exported means written locally, "
            "not verified in OneDrive cloud."
        )

        st.code(
            str(roadmap.target())
        )

        if st.button("Retry / rebuild workbook"):

            roadmap.sync(True)

            st.rerun()

        if roadmap.target().exists():

            st.download_button(
                "Download roadmap",
                roadmap.target().read_bytes(),
                "Roadmap.xlsx"
            )


    # ======================================
    # ENTITY AND RESOURCE MANAGEMENT
    # ======================================

    elif page == "Entity & Resource Management":

        st.title("Entity & Resource Management")

        table(ents)

        table(people)

        with st.form("add_entity"):

            en = st.text_input(
                "Entity name"
            )

            manager = st.text_input(
                "Entity manager"
            )

            submit = st.form_submit_button(
                "Add entity"
            )

            if submit:

                if not en.strip() or not manager.strip():

                    raise ValueError(
                        "Both fields required"
                    )

                with db(True) as c:

                    c.execute(
                        "INSERT INTO entities VALUES (?,?)",
                        (
                            en.strip(),
                            manager.strip()
                        )
                    )

                done("Entity added")

        with st.form("add_resource"):

            rn = st.text_input(
                "Resource name"
            )

            rm = st.text_input(
                "Resource manager"
            )

            submit = st.form_submit_button(
                "Add resource"
            )

            if submit:

                if not rn.strip() or not rm.strip():

                    raise ValueError(
                        "Both fields required"
                    )

                with db(True) as c:

                    c.execute(
                        "INSERT INTO resources(name,manager) "
                        "VALUES (?,?)",
                        (
                            rn.strip(),
                            rm.strip()
                        )
                    )

                done("Resource added")

        with st.form("mapping"):

            en = st.selectbox(
                "Entity",
                names
            )

            rid = st.selectbox(
                "Resource",
                list(labels),
                format_func=lambda i: labels[i]
            )

            submit = st.form_submit_button(
                "Assign resource"
            )

            if submit:

                with db(True) as c:

                    c.execute(
                        "INSERT OR IGNORE INTO eligibility "
                        "VALUES (?,?)",
                        (en, rid)
                    )

                done("Mapping saved")


    # ======================================
    # AUDIT LOG
    # ======================================

    elif page == "Audit Log":

        st.title("Audit Log")

        table(
            auth.audit_entries()
        )


# ==========================================
# ERROR HANDLING
# ==========================================

except ValueError as e:

    st.error(str(e))

except Exception as e:

    st.error(f"Operation failed: {e}")