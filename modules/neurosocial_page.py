"""Unwired Streamlit UI adapter for the isolated NeuroSocial services.

The app entry point must not import this module until a separate staging
database, authenticated connection factory, and end-to-end tests are approved.
"""

import uuid

from modules.authenticated_context import is_verified_authenticated_context
from modules.legacy_friend_store import (
    FriendStoreError,
    accept_friend_request,
    block_user,
    cancel_friend_request,
    decline_friend_request,
    get_discovery_preference,
    get_request_preference,
    list_blocked_users,
    list_friends,
    list_muted_users,
    list_incoming_requests,
    list_outgoing_requests,
    remove_friend,
    report_user,
    mute_user,
    search_friend_candidates,
    send_friend_request,
    unblock_user,
    set_discovery_preference,
    set_request_preference,
    unmute_user,
)
from modules.friend_minigames import (
    FriendGameError,
    accept_game_challenge,
    create_game_challenge,
    decline_game_challenge,
    get_game_session,
    list_game_sessions,
    submit_game_answer,
)


def _show_error(st, error):
    if isinstance(error, (FriendStoreError, FriendGameError)):
        st.error(str(error))
    else:
        st.error("NeuroSocial could not complete that action. Please try again.")


def _account_label(connection, user_id):
    row = connection.execute(
        "SELECT username, display_name FROM users WHERE id = ? AND active = 1",
        (user_id,),
    ).fetchone()
    if row is None:
        return "Unavailable account"
    return row[1] or row[0] or "NeuroLens member"


def render_neurosocial(st, connection, authenticated_context):
    """Render NeuroSocial only for a server-verified legacy account context."""
    if not is_verified_authenticated_context(authenticated_context):
        raise FriendStoreError("A verified NeuroLens account is required.")
    st.title("NeuroSocial")
    st.caption(
        "Connect with friends, share small learning games, and manage your privacy. "
        "Mini-games are for casual play, not cognitive or clinical assessment."
    )

    st.subheader("Privacy controls")
    allow_requests = get_request_preference(connection, authenticated_context)
    discoverable = get_discovery_preference(connection, authenticated_context)
    allow_choice = st.checkbox(
        "Allow incoming friend requests",
        value=allow_requests,
        key="neurosocial_allow_requests",
    )
    if allow_choice != allow_requests:
        try:
            set_request_preference(connection, authenticated_context, allow_choice)
            st.success("Friend request preference saved.")
        except Exception as exc:
            _show_error(st, exc)

    discover_choice = st.checkbox(
        "Let other members find my account in friend search",
        value=discoverable,
        key="neurosocial_discoverable",
        help="Off by default. Your account stays out of friend search until you opt in.",
    )
    if discover_choice != discoverable:
        try:
            set_discovery_preference(connection, authenticated_context, discover_choice)
            st.success("Discovery preference saved.")
        except Exception as exc:
            _show_error(st, exc)

    st.divider()
    st.subheader("Find friends")
    with st.form("neurosocial_friend_search_form"):
        query = st.text_input(
            "Search opted-in members by username or display name",
            max_chars=64,
        )
        search_submitted = st.form_submit_button("Search")
    if search_submitted:
        try:
            candidates = search_friend_candidates(
                connection, authenticated_context, query
            )
            if not candidates:
                st.info("No discoverable members matched that search.")
            for candidate in candidates:
                member_id, username, display_name = candidate
                left, add_col, mute_col = st.columns([4, 1, 1])
                left.write(f"**{display_name or username}**")
                left.caption(username)
                if add_col.button("Add", key=f"neurosocial_add_{member_id}"):
                    try:
                        send_friend_request(
                            connection,
                            authenticated_context,
                            member_id,
                            uuid.uuid4().hex,
                        )
                        st.success("Friend request sent.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                if mute_col.button("Mute", key=f"neurosocial_search_mute_{member_id}"):
                    try:
                        mute_user(connection, authenticated_context, member_id)
                        st.success("Member muted and hidden from discovery and requests.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
        except Exception as exc:
            _show_error(st, exc)

    st.divider()
    st.subheader("Incoming requests")
    try:
        incoming = list_incoming_requests(connection, authenticated_context)
        if not incoming:
            st.caption("No incoming requests.")
        for request in incoming:
            request_id, requester_id, _created = request
            with st.container(border=True):
                st.write(_account_label(connection, requester_id))
                st.caption("Wants to connect with you")
                accept_col, decline_col = st.columns(2)
                if accept_col.button("Accept", key=f"neurosocial_accept_{request_id}"):
                    try:
                        accept_friend_request(connection, authenticated_context, request_id)
                        st.success("You are now friends.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                if decline_col.button("Decline", key=f"neurosocial_decline_{request_id}"):
                    try:
                        decline_friend_request(connection, authenticated_context, request_id)
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
    except Exception as exc:
        _show_error(st, exc)

    st.subheader("Outgoing requests")
    try:
        outgoing = list_outgoing_requests(connection, authenticated_context)
        if not outgoing:
            st.caption("No pending outgoing requests.")
        for request in outgoing:
            request_id, recipient_id, _created = request
            left, right = st.columns([4, 1])
            left.write(_account_label(connection, recipient_id))
            if right.button("Cancel", key=f"neurosocial_cancel_{request_id}"):
                try:
                    cancel_friend_request(connection, authenticated_context, request_id)
                    st.rerun()
                except Exception as exc:
                    _show_error(st, exc)
    except Exception as exc:
        _show_error(st, exc)

    st.divider()
    st.subheader("Your friends")
    try:
        friends = list_friends(connection, authenticated_context)
        if not friends:
            st.caption("Your friends list is empty.")
        for friend in friends:
            friend_id = friend[0]
            with st.container(border=True):
                st.write(_account_label(connection, friend_id))
                remove_col, block_col, mute_col, report_col = st.columns(4)
                if remove_col.button("Remove", key=f"neurosocial_remove_{friend_id}"):
                    try:
                        remove_friend(connection, authenticated_context, friend_id)
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                if block_col.button("Block", key=f"neurosocial_block_{friend_id}"):
                    try:
                        block_user(connection, authenticated_context, friend_id)
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                if mute_col.button("Mute", key=f"neurosocial_mute_{friend_id}"):
                    try:
                        mute_user(connection, authenticated_context, friend_id)
                        st.success("Member muted. Their requests and discovery are hidden from you.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                with report_col:
                    with st.popover("Report"):
                        with st.form(f"neurosocial_report_form_{friend_id}"):
                            category = st.selectbox(
                                "Reason",
                                [
                                    "spam",
                                    "harassment",
                                    "impersonation",
                                    "inappropriate_content",
                                    "other",
                                ],
                                key=f"neurosocial_report_category_{friend_id}",
                            )
                            details = st.text_area(
                                "Details (optional, max 500 characters)",
                                max_chars=500,
                                key=f"neurosocial_report_details_{friend_id}",
                            )
                            if st.form_submit_button("Submit report"):
                                try:
                                    report_user(
                                        connection,
                                        authenticated_context,
                                        friend_id,
                                        category,
                                        details,
                                    )
                                    st.success("Report submitted privately.")
                                except Exception as exc:
                                    _show_error(st, exc)
                game_col1, game_col2 = st.columns(2)
                if game_col1.button(
                    "Challenge: Memory",
                    key=f"neurosocial_memory_{friend_id}",
                ):
                    try:
                        create_game_challenge(
                            connection,
                            authenticated_context,
                            friend_id,
                            "memory_sequence",
                        )
                        st.success("Memory challenge sent.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
                if game_col2.button(
                    "Challenge: Attention",
                    key=f"neurosocial_attention_{friend_id}",
                ):
                    try:
                        create_game_challenge(
                            connection,
                            authenticated_context,
                            friend_id,
                            "attention_search",
                        )
                        st.success("Attention challenge sent.")
                        st.rerun()
                    except Exception as exc:
                        _show_error(st, exc)
    except Exception as exc:
        _show_error(st, exc)

    st.divider()
    st.subheader("Friend game challenges")
    try:
        sessions = list_game_sessions(connection, authenticated_context)
        if not sessions:
            st.caption("No friend game challenges yet.")
        for summary in sessions:
            game_id = summary["id"]
            try:
                session = get_game_session(connection, authenticated_context, game_id)
            except FriendGameError as exc:
                # A legacy or revoked session must not hide other valid challenges.
                st.caption(str(exc))
                continue
            with st.container(border=True):
                st.write(
                    f"{session['game_type'].replace('_', ' ').title()} · "
                    f"{session['status'].title()}"
                )
                if session["status"] == "pending" and session["opponent_id"] == authenticated_context.legacy_user_id:
                    accept_col, decline_col = st.columns(2)
                    if accept_col.button("Accept game", key=f"neurosocial_game_accept_{game_id}"):
                        try:
                            accept_game_challenge(connection, authenticated_context, game_id)
                            st.rerun()
                        except Exception as exc:
                            _show_error(st, exc)
                    if decline_col.button("Decline game", key=f"neurosocial_game_decline_{game_id}"):
                        try:
                            decline_game_challenge(connection, authenticated_context, game_id)
                            st.rerun()
                        except Exception as exc:
                            _show_error(st, exc)
                elif session["status"] == "active":
                    if session["my_score"] is None:
                        with st.form(f"neurosocial_game_answer_{game_id}"):
                            if session["game_type"] == "memory_sequence":
                                st.write("Memorize the sequence, then enter it below.")
                                st.code(session["challenge"]["sequence"])
                                answer = st.text_input(
                                    "Six-digit sequence",
                                    max_chars=6,
                                    key=f"neurosocial_memory_answer_{game_id}",
                                )
                            else:
                                symbols = session["challenge"]["symbols"]
                                target_symbol = session["challenge"].get("target_symbol", "◆")
                                st.write(f"Find the target symbol: {target_symbol}")
                                answer = st.selectbox(
                                    "Choose its position",
                                    options=list(range(4)),
                                    format_func=lambda index: f"{index + 1}. {symbols[index]}",
                                    key=f"neurosocial_attention_answer_{game_id}",
                                )
                            if st.form_submit_button("Submit answer"):
                                try:
                                    submit_game_answer(
                                        connection, authenticated_context, game_id, answer
                                    )
                                    st.success("Your score has been recorded.")
                                    st.rerun()
                                except Exception as exc:
                                    _show_error(st, exc)
                    else:
                        st.write(f"Your score: {session['my_score']}")
                        st.write(
                            "Friend's score: "
                            + ("Waiting for answer" if session["friend_score"] is None else str(session["friend_score"]))
                        )
                elif session["status"] == "completed":
                    st.write(
                        f"Scores — You: {session['my_score']} · "
                        f"Friend: {session['friend_score']}"
                    )
    except Exception as exc:
        _show_error(st, exc)

    st.divider()
    st.subheader("Muted accounts")
    st.caption("Mute hides a member from discovery and requests without blocking them or removing an existing friendship.")
    try:
        muted = list_muted_users(connection, authenticated_context)
        if not muted:
            st.caption("You have not muted any accounts.")
        for muted_id, _created in muted:
            left, right = st.columns([4, 1])
            left.write(_account_label(connection, muted_id))
            if right.button("Unmute", key=f"neurosocial_unmute_{muted_id}"):
                try:
                    unmute_user(connection, authenticated_context, muted_id)
                    st.rerun()
                except Exception as exc:
                    _show_error(st, exc)
    except Exception as exc:
        _show_error(st, exc)

    st.divider()
    st.subheader("Blocked accounts")
    try:
        blocked = list_blocked_users(connection, authenticated_context)
        if not blocked:
            st.caption("You have not blocked any accounts.")
        for blocked_id, _created in blocked:
            left, right = st.columns([4, 1])
            left.write(_account_label(connection, blocked_id))
            if right.button("Unblock", key=f"neurosocial_unblock_{blocked_id}"):
                try:
                    unblock_user(connection, authenticated_context, blocked_id)
                    st.rerun()
                except Exception as exc:
                    _show_error(st, exc)
    except Exception as exc:
        _show_error(st, exc)
