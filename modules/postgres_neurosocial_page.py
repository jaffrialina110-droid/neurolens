"""PostgreSQL-backed NeuroSocial UI adapter for isolated staging.

This module is intentionally not imported by app.py. The caller must provide
an approved staging connection, PostgresNeuroSocialServices instance, and a
server-verified legacy account context. Each successful mutation is committed
here; failed mutations are rolled back. No SQLite repository is used.
"""

from modules.authenticated_context import is_verified_authenticated_context
from modules.postgres_friend_repository import PostgresFriendRepositoryError
from modules.postgres_friend_game_repository import PostgresFriendGameError


def _safe_error(st, exc):
    # Only show controlled validation messages. Database/driver exceptions can
    # contain hostnames, SQL, schema details, or connection metadata.
    if isinstance(exc, (PostgresFriendRepositoryError, PostgresFriendGameError)):
        message = str(exc).strip()
        if message and len(message) <= 180:
            st.error(message)
            return
    st.error("NeuroSocial could not complete that action. Please try again.")


def _mutate(st, connection, action, success_message=None):
    try:
        result = action()
        connection.commit()
        if success_message:
            st.success(success_message)
        return result
    except Exception as exc:
        try:
            connection.rollback()
        except Exception:
            pass
        _safe_error(st, exc)
        return None


def render_postgres_neurosocial(st, connection, services, authenticated_context):
    """Render core friend and mini-game workflows against PostgreSQL services."""
    if not is_verified_authenticated_context(authenticated_context):
        raise ValueError("A verified NeuroLens account is required.")
    if connection is None or not callable(getattr(connection, "commit", None)):
        raise ValueError("An approved staging database connection is required.")
    if not callable(getattr(services, "is_bound_to", None)) or not services.is_bound_to(connection):
        raise ValueError("NeuroSocial services must use the same staging connection as the UI.")

    st.title("NeuroSocial")
    st.caption(
        "Connect with friends and play small learning games. Mini-games are "
        "for casual interaction, not cognitive or clinical assessment."
    )

    st.subheader("Privacy preferences")
    try:
        allow_requests = services.get_request_preference(authenticated_context)
        discoverable = services.get_discovery_preference(authenticated_context)
        allow_choice = st.checkbox("Allow incoming friend requests", value=allow_requests,
                                   key="pg_neurosocial_allow_requests")
        if allow_choice != allow_requests:
            _mutate(st, connection,
                    lambda: services.set_request_preference(authenticated_context, allow_choice),
                    "Friend request preference saved.")
        discover_choice = st.checkbox(
            "Let members find me in friend search", value=discoverable,
            key="pg_neurosocial_discoverable",
            help="Off by default. You can opt in whenever you choose.",
        )
        if discover_choice != discoverable:
            _mutate(st, connection,
                    lambda: services.set_discovery_preference(authenticated_context, discover_choice),
                    "Discovery preference saved.")
    except Exception as exc:
        _safe_error(st, exc)

    st.divider()
    st.subheader("Find friends")
    with st.form("pg_neurosocial_search_form"):
        query = st.text_input("Search opted-in members", max_chars=64)
        search = st.form_submit_button("Search")
    if search:
        try:
            candidates = services.search_friend_candidates(authenticated_context, query)
            if not candidates:
                st.info("No discoverable members matched that search.")
            for member_id, username, display_name in candidates:
                left, add_col, mute_col = st.columns([4, 1, 1])
                left.write(display_name or username or "NeuroLens member")
                left.caption(username or "")
                if add_col.button("Add", key=f"pg_neurosocial_add_{member_id}"):
                    result = _mutate(
                        st, connection,
                        lambda mid=member_id: services.send_friend_request(authenticated_context, mid),
                        "Friend request sent.",
                    )
                    if result is not None:
                        st.rerun()
                if mute_col.button("Mute", key=f"pg_neurosocial_search_mute_{member_id}"):
                    result = _mutate(
                        st, connection,
                        lambda mid=member_id: services.mute_user(authenticated_context, mid),
                        "Member muted.",
                    )
                    if result is not None:
                        st.rerun()
        except Exception as exc:
            _safe_error(st, exc)

    st.divider()
    st.subheader("Incoming friend requests")
    try:
        for request_id, requester_id, _created in services.list_incoming_requests(authenticated_context):
            with st.container(border=True):
                st.write(services.account_label(authenticated_context, requester_id))
                accept_col, decline_col = st.columns(2)
                if accept_col.button("Accept", key=f"pg_neurosocial_accept_{request_id}"):
                    result = _mutate(
                        st, connection,
                        lambda rid=request_id: services.accept_friend_request(authenticated_context, rid),
                        "Friend request accepted.",
                    )
                    if result is not None:
                        st.rerun()
                if decline_col.button("Decline", key=f"pg_neurosocial_decline_{request_id}"):
                    result = _mutate(
                        st, connection,
                        lambda rid=request_id: services.decline_friend_request(authenticated_context, rid),
                    )
                    if result is not None:
                        st.rerun()
    except Exception as exc:
        _safe_error(st, exc)

    st.subheader("Outgoing requests")
    try:
        for request_id, recipient_id, _created in services.list_outgoing_requests(authenticated_context):
            left, right = st.columns([4, 1])
            left.write(services.account_label(authenticated_context, recipient_id))
            if right.button("Cancel", key=f"pg_neurosocial_cancel_{request_id}"):
                result = _mutate(
                    st, connection,
                    lambda rid=request_id: services.cancel_friend_request(authenticated_context, rid),
                )
                if result is not None:
                    st.rerun()
    except Exception as exc:
        _safe_error(st, exc)

    st.divider()
    st.subheader("Your friends")
    try:
        friends = services.list_friends(authenticated_context)
        if not friends:
            st.caption("Your friends list is empty.")
        for friend_id, username, display_name, _created in friends:
            with st.container(border=True):
                st.write(display_name or username or "NeuroLens member")
                game_col, mute_col, remove_col, block_col, report_col = st.columns(5)
                with game_col:
                    with st.form(f"pg_neurosocial_challenge_form_{friend_id}"):
                        game_type = st.selectbox(
                            "Mini-game",
                            ["memory_sequence", "attention_search"],
                            key=f"pg_neurosocial_game_type_{friend_id}",
                        )
                        challenge_submitted = st.form_submit_button("Challenge")
                    if challenge_submitted:
                        result = _mutate(
                            st, connection,
                            lambda fid=friend_id, kind=game_type: services.create_game_challenge(
                                authenticated_context, fid, kind
                            ),
                            "Mini-game challenge sent.",
                        )
                        if result is not None:
                            st.rerun()
                if mute_col.button("Mute", key=f"pg_neurosocial_friend_mute_{friend_id}"):
                    result = _mutate(
                        st, connection,
                        lambda fid=friend_id: services.mute_user(authenticated_context, fid),
                        "Member muted. Existing friendship remains unchanged.",
                    )
                    if result is not None:
                        st.rerun()
                if remove_col.button("Remove", key=f"pg_neurosocial_remove_{friend_id}"):
                    result = _mutate(
                        st, connection,
                        lambda fid=friend_id: services.remove_friend(authenticated_context, fid),
                    )
                    if result is not None:
                        st.rerun()
                if block_col.button("Block", key=f"pg_neurosocial_block_{friend_id}"):
                    result = _mutate(
                        st, connection,
                        lambda fid=friend_id: services.block_user(authenticated_context, fid),
                        "Member blocked and friend connection removed.",
                    )
                    if result is not None:
                        st.rerun()
                with report_col:
                    with st.popover("Report"):
                        with st.form(f"pg_neurosocial_report_form_{friend_id}"):
                            category = st.selectbox(
                                "Reason",
                                ["spam", "harassment", "impersonation", "inappropriate_content", "other"],
                                key=f"pg_neurosocial_report_category_{friend_id}",
                            )
                            details = st.text_area(
                                "Details (optional)", max_chars=500,
                                key=f"pg_neurosocial_report_details_{friend_id}",
                            )
                            if st.form_submit_button("Submit report"):
                                result = _mutate(
                                    st, connection,
                                    lambda fid=friend_id, cat=category, note=details:
                                        services.report_user(authenticated_context, fid, cat, note),
                                    "Report submitted privately.",
                                )
                                if result is not None:
                                    st.rerun()
    except Exception as exc:
        _safe_error(st, exc)

    st.divider()
    st.subheader("Muted accounts")
    try:
        muted = services.list_muted_users(authenticated_context)
        if not muted:
            st.caption("You have not muted any accounts.")
        for muted_id, username, display_name, _created in muted:
            left, right = st.columns([4, 1])
            left.write(display_name or username or "NeuroLens member")
            if right.button("Unmute", key=f"pg_neurosocial_unmute_{muted_id}"):
                result = _mutate(
                    st, connection,
                    lambda mid=muted_id: services.unmute_user(authenticated_context, mid),
                    "Account unmuted.",
                )
                if result is not None:
                    st.rerun()
    except Exception as exc:
        _safe_error(st, exc)

    st.divider()
    st.subheader("Blocked accounts")
    try:
        blocked_accounts = services.list_blocked_users(authenticated_context)
        if not blocked_accounts:
            st.caption("You have not blocked any accounts.")
        for blocked_id, _created in blocked_accounts:
            left, right = st.columns([4, 1])
            left.write("Blocked NeuroLens member")
            if right.button("Unblock", key=f"pg_neurosocial_unblock_{blocked_id}"):
                result = _mutate(
                    st, connection,
                    lambda bid=blocked_id: services.unblock_user(authenticated_context, bid),
                    "Account unblocked.",
                )
                if result is not None:
                    st.rerun()
    except Exception as exc:
        _safe_error(st, exc)

    st.divider()
    st.subheader("Friend mini-games")
    try:
        sessions = services.list_game_sessions(authenticated_context)
        if not sessions:
            st.caption("No mini-game challenges yet. Challenge a friend to start.")
        for session in sessions:
            st.write(
                f"{session['game_type'].replace('_', ' ').title()} · "
                f"{session['status'].title()}"
            )
            if session["status"] == "pending":
                game_id = session["id"]
                accept_col, decline_col = st.columns(2)
                if accept_col.button("Accept game", key=f"pg_neurosocial_game_accept_{game_id}"):
                    result = _mutate(
                        st, connection,
                        lambda gid=game_id: services.accept_game_challenge(authenticated_context, gid),
                        "Game challenge accepted.",
                    )
                    if result is not None:
                        st.rerun()
                if decline_col.button("Decline game", key=f"pg_neurosocial_game_decline_{game_id}"):
                    result = _mutate(
                        st, connection,
                        lambda gid=game_id: services.decline_game_challenge(authenticated_context, gid),
                    )
                    if result is not None:
                        st.rerun()
            elif session["status"] == "active":
                game_id = session["id"]
                try:
                    detail = services.get_game_session(authenticated_context, game_id)
                    challenge = detail.get("challenge") or {}
                    if session.get("my_score") is not None:
                        st.info("Answer recorded — waiting for your friend to submit.")
                    elif detail["game_type"] == "memory_sequence":
                        st.caption("Memory challenge: sequence ko yaad karke enter karein.")
                        reveal_key = f"pg_neurosocial_memory_revealed_{game_id}"
                        if st.session_state.get(reveal_key, False):
                            st.code(challenge.get("sequence", ""))
                            if st.button("Hide sequence", key=f"pg_neurosocial_memory_hide_{game_id}"):
                                st.session_state[reveal_key] = False
                                st.rerun()
                        elif st.button("Reveal sequence", key=f"pg_neurosocial_memory_reveal_{game_id}"):
                            st.session_state[reveal_key] = True
                            st.rerun()
                        if not st.session_state.get(reveal_key, False):
                            with st.form(f"pg_neurosocial_memory_answer_{game_id}"):
                                answer = st.text_input("Your six-digit answer", max_chars=6)
                                submitted = st.form_submit_button("Submit answer")
                            if submitted:
                                result = _mutate(
                                    st, connection,
                                    lambda gid=game_id, value=answer:
                                        services.submit_game_answer(authenticated_context, gid, value),
                                    "Your answer was recorded.",
                                )
                                if result is not None:
                                    st.rerun()
                    elif detail["game_type"] == "attention_search":
                        symbols = challenge.get("symbols", [])
                        st.caption("Find the ◆ symbol. Choose its position.")
                        st.write("   ·   ".join(f"{index + 1}: {symbol}" for index, symbol in enumerate(symbols)))
                        with st.form(f"pg_neurosocial_attention_answer_{game_id}"):
                            position = st.radio("Target position", [0, 1, 2, 3],
                                                format_func=lambda value: str(value + 1),
                                                horizontal=True)
                            submitted = st.form_submit_button("Submit answer")
                        if submitted:
                            result = _mutate(
                                st, connection,
                                lambda gid=game_id, value=position:
                                    services.submit_game_answer(authenticated_context, gid, value),
                                "Your answer was recorded.",
                            )
                            if result is not None:
                                st.rerun()
                except Exception as exc:
                    _safe_error(st, exc)
            else:
                st.caption(f"Your score: {session['my_score']} · Friend score: {session['friend_score']}")
    except Exception as exc:
        _safe_error(st, exc)
