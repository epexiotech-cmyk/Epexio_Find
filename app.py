"""
Epexio Find - Local Business B2B Lead Scraper, Qualification Engine & Mini-CRM
Built with Streamlit, 100% Offline Dual-Track AI Outreach Generator,
Native Windows WhatsApp Flow, Background Priority Guardrails, and Global Live Scraper Banner.
"""
import os
import sys
import time
import random
import subprocess
from datetime import date
import pandas as pd
import streamlit as st

# Ensure low process priority on launch (ASUS TUF Background Priority Guardrail)
from process_guard import set_low_priority, get_system_stats
set_low_priority()

from config import (
    TRACKS, LEAD_TRACKS, ASSET_SUBDIRS, DEFAULT_DB_PATH,
    DEFAULT_CSV_PATHS, init_directories
)
from export_handler import ExportHandler
from ai_generator import AIGenerator
from target_generator import TargetGenerator
from crawler_manager import crawler_manager
from email_sender import load_smtp_config, save_smtp_config, test_smtp_connection, generate_default_email, send_email
from social_finder import SocialFinder

# Page Configuration
st.set_page_config(
    page_title="Epexio Find | Local B2B Outreach Engine",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Disable Streamlit's stale-element dimming during live fragment refreshes
st.markdown(
    """
    <style>
    [data-stale="true"] {
        opacity: 1 !important;
        transition: none !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Initialize Storage, AI Engine & Social Harvester
init_directories()
db = ExportHandler(DEFAULT_DB_PATH)
ai = AIGenerator()
social_finder = SocialFinder()

# Helper: Open local folders in Windows File Explorer
def open_local_folder(path: str):
    if os.path.exists(path):
        if sys.platform == "win32":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])
    else:
        os.makedirs(path, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(path)

# Cached Postal Dataset for Cascading Filter
@st.cache_data(show_spinner="Loading Postal Dataset...")
def load_postal_metadata():
    tg = TargetGenerator()
    df = tg.load_and_preprocess()
    states = sorted([s for s in df["statename"].unique() if s])
    return df, states

# =========================================================================
# SIDEBAR: Strict Top-to-Bottom Layout with Geographic Validation
# =========================================================================
with st.sidebar:
    st.title("⚡ Epexio Find")
    st.caption("B2B Lead Qualification & Mini-CRM")
    
    st.markdown("---")
    # Section 1: Area Selection (Cascading Dropdowns)
    st.markdown("### 📍 1. Area Selection")
    try:
        postal_df, all_states = load_postal_metadata()
        selected_state = st.selectbox("State", ["All States"] + all_states, index=0)
        
        if selected_state != "All States":
            available_districts = sorted([
                d for d in postal_df[postal_df["statename"] == selected_state]["district"].unique() if d
            ])
        else:
            available_districts = sorted([d for d in postal_df["district"].unique() if d])
            
        selected_district = st.selectbox("District", ["All Districts"] + available_districts, index=0)
        
        if selected_district != "All Districts":
            available_pincodes = sorted([
                str(p) for p in postal_df[postal_df["district"] == selected_district]["pincode"].unique() if p
            ])
            selected_pincode = st.selectbox("Pincode", ["All Pincodes"] + available_pincodes, index=0)
        else:
            selected_pincode = "All Pincodes"
    except Exception as e:
        st.warning(f"Postal CSV lookup note: {e}")
        selected_state = "All States"
        selected_district = "All Districts"
        selected_pincode = "All Pincodes"

    st.markdown("---")
    # Section 2: Campaign Track
    st.markdown("### 🎯 2. Campaign Track")
    track_keys = list(TRACKS.keys())
    selected_track = st.selectbox(
        "Service Offering",
        track_keys,
        format_func=lambda k: f"{k} - {TRACKS[k]['track_name']}"
    )

    custom_keywords = []
    if selected_track == "CUSTOM":
        custom_input = st.text_area(
            "Enter Custom Business Keywords (comma-separated):",
            placeholder="e.g. gym, furniture showroom, tile dealer, cafe, hardware shop",
            help="Type any business niche or keyword. Scraper will hunt for these exact businesses."
        )
        custom_keywords = [kw.strip() for kw in custom_input.split(",") if kw.strip()]

    st.markdown("---")
    # Section 3: Lead Funnel
    st.markdown("### 🔍 3. Lead Funnel")
    selected_lead_type = st.radio(
        "Funnel Category",
        ["ALL", "AUTHORITY", "GROWING", "FRESH"],
        format_func=lambda x: "🌟 All Qualified Leads" if x == "ALL" else (
            "⭐ Authority Upgrade (15+ reviews, 4.2★+)" if x == "AUTHORITY" else (
                "📈 Growing (6-14 reviews / <4.2★)" if x == "GROWING" else "🚀 Fresh Launch (0-5 reviews)"
            )
        )
    )

    st.markdown("---")
    # Section 4: Scraper Controls
    st.markdown("### ⚙️ 4. Scraper Controls")
    limit_pincodes_slider = st.slider("Limit Pincodes to Scan", 1, 500, 3)
    max_leads_slider = st.slider("Max leads per keyword", 2, 10000, 20)
    headless_check = st.checkbox("Headless Browser", value=True)
    deep_rescan_check = st.checkbox(
        "🔄 Deep Rescan",
        value=False,
        help="Re-opens completed pincodes, scrolls past all existing businesses, and uncovers deeper uncollected leads."
    )

    crawler_state = crawler_manager.get_snapshot()

    if crawler_state["is_running"]:
        st.warning("⚡ Crawler Active in Background")
        if st.button("🛑 Stop Scraper", type="secondary", width="stretch", key="side_stop_btn"):
            crawler_manager.stop_crawl()
            st.rerun()
    else:
        if st.button("🚀 Start Local Scraper", type="primary", width="stretch", key="side_start_btn"):
            if selected_district == "All Districts" and selected_pincode == "All Pincodes":
                st.warning("⚠️ Please select a District or Pincode first to start targeted scraping!")
            elif selected_track == "CUSTOM" and not custom_keywords:
                st.warning("Please enter at least one custom keyword!")
            else:
                success = crawler_manager.start_crawl(
                    track=selected_track,
                    state=selected_state,
                    district=selected_district,
                    pincode=selected_pincode,
                    max_leads=max_leads_slider,
                    headless=headless_check,
                    lead_type=selected_lead_type,
                    limit_pincodes=limit_pincodes_slider,
                    deep_rescan=deep_rescan_check,
                    custom_keywords=custom_keywords
                )
                if success:
                    st.toast("Scraper started in background!", icon="🚀")
                    st.rerun()
                else:
                    st.error("Crawler is already running!")

    st.markdown("---")
    # Daily Outbound Quota Meter
    st.markdown("### 📊 Daily Outbound Quota")
    contacted_today = db.get_daily_contacted_count()
    daily_quota = 30
    quota_ratio = min(contacted_today / daily_quota, 1.0)
    st.progress(quota_ratio)
    if contacted_today >= daily_quota:
        st.error(f"Daily Cap Reached: {contacted_today} / {daily_quota} Contacted! Stop for today to protect WhatsApp.")
    else:
        st.info(f"Today's Progress: **{contacted_today} / {daily_quota}** Contacted ({daily_quota - contacted_today} remaining)")

    # System Stats
    st.markdown("---")
    st.markdown("### 💻 Hardware & AI Guard")
    stats = get_system_stats()
    col_c, col_r = st.columns(2)
    col_c.metric("CPU", f"{stats['cpu_percent']}%")
    col_r.metric("RAM", f"{stats['ram_used_gb']}G / {stats['ram_total_gb']}G")
    st.caption("🔒 Priority: `BELOW_NORMAL` (TUF Guard Active)")
    if ai.llm is not None:
        st.caption("🟢 Local GGUF LLM Active (Qwen 0.5B)")
    else:
        st.caption("⚡ Algorithmic Fallback Active")

# =========================================================================
# 1. GLOBAL SCRAPER PROGRESS BANNER (Visible on EVERY Tab)
# =========================================================================
def _render_banner_content():
    snap = crawler_manager.get_snapshot()

    if snap["last_error"]:
        st.error(f"⚠️ Crawler Reported Error: {snap['last_error']}")

    if snap["is_running"]:
        with st.status(f"⚡ Scraper Working: {snap['current_stage']}", expanded=True):
            st.markdown(f"**Action:** `{snap['current_task_info']}`")
            st.progress(snap["progress"])

            c1, c2, c3, c4, c5, c6, c7 = st.columns([2.0, 1.1, 1.2, 1.2, 1.5, 1.2, 1.1])
            with c1:
                st.caption("Current Task Query")
                st.markdown(f"**{snap.get('current_query', 'Scanning')[:30]}**")
            with c2:
                st.metric("Cards Checked", snap["stats"]["cards_checked"])
            with c3:
                st.metric("Skipped (Website)", snap["stats"].get("skipped_website", snap["stats"].get("filtered_website", 0)))
            with c4:
                st.metric("Skipped (In DB)", snap["stats"].get("already_in_db", 0))
            with c5:
                st.metric("Skipped (No Phone / Other)", snap["stats"].get("skipped_no_phone", 0))
            with c6:
                st.metric("Leads Extracted", snap["stats"]["leads_qualified"])
            with c7:
                st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
                if st.button("🛑 Stop Scraper", type="secondary", key="global_banner_stop_btn", width="stretch"):
                    crawler_manager.stop_crawl()
                    st.rerun()
    elif snap["current_stage"] == "Crawl Completed Successfully":
        st.success(f"✔ Crawl Completed! Harvested {snap['stats']['leads_qualified']} new leads ({snap['stats'].get('already_in_db', 0)} previously known leads bypassed).")
    elif snap["current_stage"] == "Stopped by User":
        st.warning("🛑 Scraper was stopped cleanly by operator.")

# Single Top-Level Poller: Polls every 2s when crawler is actively running, static when idle
if crawler_manager.is_active:
    @st.fragment(run_every="2s")
    def render_global_scraper_banner():
        _render_banner_content()
        if not crawler_manager.is_active:
            st.rerun()
    render_global_scraper_banner()
else:
    _render_banner_content()

# =========================================================================
# MAIN INTERFACE TABS
# =========================================================================
tab_queue, tab_email, tab_crm, tab_console, tab_export = st.tabs([
    "🔥 Daily Outreach Queue",
    "📧 Email Outreach Hub",
    "📋 Mini-CRM Pipeline",
    "🖥️ Live Scraper Console",
    "💾 Export Data"
])

# -------------------------------------------------------------------------
# TAB 1: DAILY OUTREACH QUEUE (Multi-Filter & Full Pagination Hub)
# -------------------------------------------------------------------------
with tab_queue:
    q_hdr_col1, q_hdr_col2, q_hdr_col3 = st.columns([3, 2, 1])
    with q_hdr_col1:
        st.markdown("## 🎯 Top Priority Outreach Queue")
        st.caption("High-priority Pending leads with multi-filter search, page-by-page outreach, and consultative WhatsApp pitches.")
    with q_hdr_col2:
        if st.button("✨ Update All to New Consultative Pitch", key="btn_regen_all_pitches", width="stretch"):
            with st.spinner("Regenerating legacy messages to consultative format..."):
                up_cnt = db.regenerate_all_outreach_messages(force=False)
                st.toast(f"Updated {up_cnt} leads to new consultative pitch! 🎉", icon="✅")
                st.rerun()
    with q_hdr_col3:
        if st.button("🔄 Refresh Queue", key="ref_queue_btn", width="stretch"):
            st.rerun()

    # Dynamic Multi-Filter Panel: State, District, Pincode, Date, and Track (Cascading from SQLite)
    with st.container(border=True):
        st.markdown("##### 🔍 Queue Filters")
        f_col1, f_col2, f_col3, f_col4, f_col5 = st.columns(5)

        with f_col5:
            q_track = st.selectbox(
                "🎯 Track",
                ["All Tracks", "WEB_DEV", "ECOMM_APP", "DIGITAL_MKTG", "CUSTOM"],
                index=0,
                key="q_filter_track"
            )
        track_filter = None if q_track == "All Tracks" else q_track

        base_opts = db.get_filter_options(status="Pending", target_track=track_filter)
        state_opts = ["All States"] + base_opts["states"]
        date_opts = ["All Dates"] + base_opts["dates"]
        if st.session_state.get("q_filter_state") not in state_opts:
            st.session_state["q_filter_state"] = "All States"

        with f_col1:
            q_state = st.selectbox("🗺️ State", state_opts, key="q_filter_state")

        state_val = None if q_state == "All States" else q_state
        dist_opts_data = db.get_filter_options(status="Pending", state=state_val, target_track=track_filter)
        district_opts = ["All Districts"] + dist_opts_data["districts"]
        if st.session_state.get("q_filter_district") not in district_opts:
            st.session_state["q_filter_district"] = "All Districts"

        with f_col2:
            q_district = st.selectbox("📍 District", district_opts, key="q_filter_district")

        dist_val = None if q_district == "All Districts" else q_district
        pin_opts_data = db.get_filter_options(status="Pending", state=state_val, district=dist_val, target_track=track_filter)
        pincode_opts = ["All Pincodes"] + [str(p) for p in pin_opts_data["pincodes"]]
        if st.session_state.get("q_filter_pincode") not in pincode_opts:
            st.session_state["q_filter_pincode"] = "All Pincodes"

        with f_col3:
            q_pincode = st.selectbox("📮 Pincode", pincode_opts, key="q_filter_pincode")
        with f_col4:
            if st.session_state.get("q_filter_date") not in date_opts:
                st.session_state["q_filter_date"] = "All Dates"
            q_date = st.selectbox("📅 Scraped Date", date_opts, key="q_filter_date")

    # Filter query parameters
    pin_val = int(q_pincode) if q_pincode != "All Pincodes" else None
    date_val = None if q_date == "All Dates" else q_date

    # Calculate counts for each funnel tab with active filters
    total_matching = db.get_leads_count(status="Pending", target_track=track_filter, state=state_val, district=dist_val, pincode=pin_val, date_str=date_val)
    auth_matching = db.get_leads_count(status="Pending", lead_track="AUTHORITY", target_track=track_filter, state=state_val, district=dist_val, pincode=pin_val, date_str=date_val)
    growing_matching = db.get_leads_count(status="Pending", lead_track="GROWING", target_track=track_filter, state=state_val, district=dist_val, pincode=pin_val, date_str=date_val)
    fresh_matching = db.get_leads_count(status="Pending", lead_track="FRESH", target_track=track_filter, state=state_val, district=dist_val, pincode=pin_val, date_str=date_val)

    q_tab_all, q_tab_auth, q_tab_growing, q_tab_fresh = st.tabs([
        f"🌟 All Pending ({total_matching})",
        f"⭐ Authority Upgrade ({auth_matching})",
        f"📈 Growing ({growing_matching})",
        f"🚀 Fresh Launch ({fresh_matching})"
    ])

    def render_lead_card(lead, key_prefix: str = "q"):
        lead_id = lead["lead_id"]
        with st.container(border=True):
            # Header row
            col1, col2, col3 = st.columns([3, 1.8, 1])
            with col1:
                if lead["lead_track"] == "AUTHORITY":
                    badge = "⭐ AUTHORITY UPGRADE"
                elif lead["lead_track"] == "GROWING":
                    badge = "📈 GROWING"
                else:
                    badge = "🚀 FRESH LAUNCH"
                track_badge = lead.get("target_track") or "WEB_DEV"
                st.markdown(f"### {lead['business_name']}")
                st.caption(f"**{badge}** · 🎯 `{track_badge}` | {lead['industry_category']} | {lead['district']}, {lead['state']} ({lead['pincode']})")
                if lead.get("email"):
                    st.markdown(f"📧 **Verified Email:** `{lead['email']}`")
            with col2:
                st.markdown(f"**Rating:** {lead['rating']}★ ({lead['review_count']} reviews)")
                st.markdown(f"**Phone:** `{lead['mobile_clean'] or lead['phone_raw'] or 'N/A'}`")
                if not lead.get("email"):
                    if st.button("🔍 Find Email", key=f"{key_prefix}_find_email_{lead_id}", width="stretch"):
                        with st.spinner(f"Harvesting email for {lead['business_name']}..."):
                            found_email = social_finder.harvest_deep_email(lead["business_name"], lead["district"])
                            if found_email:
                                db.update_lead_email(lead_id, found_email)
                                st.toast(f"Found email: {found_email} 🎉", icon="📧")
                                st.rerun()
                            else:
                                st.toast("No verified business email found online.", icon="ℹ️")
            with col3:
                st.metric("Lead Score", f"{lead['lead_score']}/100")

            # Editable Outreach Message with auto-upgrade to new consultative format
            msg_key = f"{key_prefix}_wa_msg_{lead_id}"
            current_msg = lead.get("personalized_message") or ""
            if (
                not current_msg
                or len(current_msg.strip()) < 30
                or "Epexio Techno Solutions" not in current_msg
                or current_msg.strip().startswith("Hi ")
                or "losing high-intent bookings" in current_msg
            ):
                current_msg = ai.generate_outreach(lead)
                db.update_lead_message(lead_id, current_msg)

            edited_msg = st.text_area(
                "Personalized Outreach (Editable):",
                value=current_msg,
                key=msg_key,
                height=180
            )

            if edited_msg != current_msg:
                db.update_lead_message(lead_id, edited_msg)

            # Action Buttons Row
            b_col1, b_col2, b_col3, b_col4, b_col5, b_col6 = st.columns([1.5, 1.8, 1.5, 1.5, 1.5, 1.5])

            with b_col1:
                if st.button("📋 Copy Message", key=f"{key_prefix}_cp_{lead_id}", width="stretch"):
                    try:
                        import pyperclip
                        pyperclip.copy(edited_msg)
                        st.toast("Message copied to clipboard! 📋", icon="✅")
                    except Exception:
                        st.code(edited_msg, language="text")
                        st.toast("Select and copy text above", icon="ℹ️")

            with b_col2:
                clean_mob = lead.get("mobile_clean", "")
                if clean_mob:
                    import urllib.parse
                    encoded_msg = urllib.parse.quote(edited_msg)
                    wa_native_uri = f"whatsapp://send?phone=91{clean_mob}&text={encoded_msg}"
                    st.markdown(
                        f'<a href="{wa_native_uri}" target="_blank" style="text-decoration:none;">'
                        f'<button style="width:100%;height:38px;background-color:#25D366;color:white;border:none;border-radius:4px;cursor:pointer;font-weight:600;">'
                        f'💬 WhatsApp App</button></a>',
                        unsafe_allow_html=True
                    )
                else:
                    st.button("No Mobile", disabled=True, key=f"{key_prefix}_nowa_{lead_id}", width="stretch")

            with b_col3:
                sample_dir = ASSET_SUBDIRS.get(lead["target_track"], ASSET_SUBDIRS["WEB_DEV"])
                if st.button("📁 Assets", key=f"{key_prefix}_ast_{lead_id}", width="stretch"):
                    open_local_folder(sample_dir)
                    st.toast(f"Opened sample assets: {os.path.basename(sample_dir)}", icon="📂")

            with b_col4:
                if st.button("✅ Contacted", key=f"{key_prefix}_cnt_{lead_id}", width="stretch"):
                    # Record adaptive learning memory
                    db.record_learning(
                        lead_id=lead_id,
                        track=lead.get("target_track", "WEB_DEV"),
                        industry=lead.get("industry_category", "General"),
                        original_ai_msg=lead.get("personalized_message") or current_msg,
                        user_edited_msg=edited_msg,
                        user_action="Contacted"
                    )
                    db.update_lead_status(lead_id, "Contacted", channel="WhatsApp")
                    st.toast("Marked Contacted! Learned outreach style. 🎯", icon="✅")
                    st.rerun()

            with b_col5:
                if st.button("⭐ Interested", key=f"{key_prefix}_int_{lead_id}", width="stretch"):
                    # Record adaptive learning memory
                    db.record_learning(
                        lead_id=lead_id,
                        track=lead.get("target_track", "WEB_DEV"),
                        industry=lead.get("industry_category", "General"),
                        original_ai_msg=lead.get("personalized_message") or current_msg,
                        user_edited_msg=edited_msg,
                        user_action="Interested"
                    )
                    db.update_lead_status(lead_id, "Interested", channel="WhatsApp")
                    st.toast("Marked Interested! Learned outreach style. ⭐", icon="🌟")
                    st.rerun()

            with b_col6:
                with st.popover("⚙️ Flag"):
                    if st.button("📞 Invalid Number", key=f"{key_prefix}_inv_{lead_id}", width="stretch"):
                        db.update_lead_status(lead_id, "Invalid Number", "Flagged from WhatsApp Queue")
                        st.toast("Flagged as Invalid Number", icon="⚠️")
                        st.rerun()
                    if st.button("❌ Not Interested", key=f"{key_prefix}_rej_{lead_id}", width="stretch"):
                        db.update_lead_status(lead_id, "Not Interested", "Flagged from WhatsApp Queue")
                        st.toast("Flagged as Not Interested", icon="❌")
                        st.rerun()

    def render_paginated_queue(tab_obj, filter_lead_track, total_count, tab_key_suffix):
        with tab_obj:
            if total_count == 0:
                st.info("No pending leads found matching the selected filters.")
                return

            page_key = f"page_{tab_key_suffix}"
            size_key = f"size_{tab_key_suffix}"

            if page_key not in st.session_state:
                st.session_state[page_key] = 1

            p_col1, p_col2, p_col3, p_col4 = st.columns([1.2, 2.6, 1.2, 1.2])

            with p_col4:
                page_size = st.selectbox(
                    "Per Page",
                    [15, 30, 50, 100],
                    index=1,
                    key=size_key
                )

            total_pages = max(1, (total_count + page_size - 1) // page_size)

            # Clamp page index safely
            if st.session_state[page_key] > total_pages:
                st.session_state[page_key] = total_pages
            if st.session_state[page_key] < 1:
                st.session_state[page_key] = 1

            cur_page = st.session_state[page_key]
            start_num = (cur_page - 1) * page_size + 1
            end_num = min(cur_page * page_size, total_count)

            with p_col1:
                if st.button("◀ Prev Page", disabled=(cur_page <= 1), key=f"btn_prev_{tab_key_suffix}", width="stretch"):
                    st.session_state[page_key] -= 1
                    st.rerun()

            with p_col2:
                st.markdown(
                    f"<div style='text-align:center;padding-top:6px;font-weight:600;font-size:14px;'>"
                    f"Page {cur_page} of {total_pages} &nbsp;|&nbsp; Showing {start_num}–{end_num} of {total_count} Leads"
                    f"</div>",
                    unsafe_allow_html=True
                )

            with p_col3:
                if st.button("Next Page ▶", disabled=(cur_page >= total_pages), key=f"btn_next_{tab_key_suffix}", width="stretch"):
                    st.session_state[page_key] += 1
                    st.rerun()

            # Query the precise page slice from SQLite
            offset = (cur_page - 1) * page_size
            page_leads = db.get_leads(
                status="Pending",
                lead_track=filter_lead_track,
                target_track=track_filter,
                state=state_val,
                district=dist_val,
                pincode=pin_val,
                date_str=date_val,
                limit=page_size,
                offset=offset,
                order_by="lead_score DESC"
            )

            for lead in page_leads:
                render_lead_card(lead, key_prefix=tab_key_suffix)

    # Render each tab with independent pagination
    render_paginated_queue(q_tab_all, None, total_matching, "all")
    render_paginated_queue(q_tab_auth, "AUTHORITY", auth_matching, "auth")
    render_paginated_queue(q_tab_growing, "GROWING", growing_matching, "growing")
    render_paginated_queue(q_tab_fresh, "FRESH", fresh_matching, "fresh")

# -------------------------------------------------------------------------
# TAB 2: EMAIL OUTREACH HUB (1-Click SMTP Dispatcher & Deep Harvesting)
# -------------------------------------------------------------------------
with tab_email:
    st.markdown("## 📧 Email Outreach Hub")
    st.caption("1-Click SMTP Batch Dispatcher, Deep Email Discovery, and Consultative Email Outreach.")

    # High level email statistics
    all_leads_list = db.get_leads(limit=5000)
    total_leads_count = len(all_leads_list)
    emails_found_count = sum(1 for l in all_leads_list if l.get("email"))
    pending_email_leads = db.get_pending_email_leads(limit=100)
    contacted_email_count = sum(1 for l in all_leads_list if l.get("outreach_channel") == "Email" or (l.get("status") == "Contacted" and l.get("notes") and "Email" in str(l.get("notes"))))

    em_col1, em_col2, em_col3, em_col4 = st.columns(4)
    em_col1.metric("Total DB Leads", total_leads_count)
    em_col2.metric("Discovered Emails", emails_found_count)
    em_col3.metric("Ready for Email Outreach", len(pending_email_leads))
    em_col4.metric("Sent via Email", contacted_email_count)

    st.markdown("---")

    # SMTP Configuration Panel
    with st.expander("⚙️ SMTP Dispatcher Configuration (Gmail / Hostinger / Custom)", expanded=False):
        smtp_cfg = load_smtp_config()
        cfg_col1, cfg_col2 = st.columns(2)
        with cfg_col1:
            cfg_host = st.text_input("SMTP Host", value=smtp_cfg.get("smtp_host", "smtp.gmail.com"), key="smtp_host_in")
            cfg_port = st.number_input("SMTP Port", value=int(smtp_cfg.get("smtp_port", 587)), min_value=1, max_value=65535, key="smtp_port_in")
            cfg_user = st.text_input("SMTP User / Email", value=smtp_cfg.get("smtp_user", ""), placeholder="you@gmail.com", key="smtp_user_in")
        with cfg_col2:
            cfg_pass = st.text_input("App Password / Password", value=smtp_cfg.get("smtp_password", ""), type="password", key="smtp_pass_in", help="For Gmail, create an App Password in your Google Account security settings.")
            cfg_sender = st.text_input("Sender Display Name", value=smtp_cfg.get("sender_name", "Harsh Patel | Epexio Techno Solutions"), key="smtp_sender_in")
            cfg_tls = st.checkbox("Use TLS", value=smtp_cfg.get("use_tls", True), key="smtp_tls_in")

        test_col1, test_col2 = st.columns([1, 1])
        with test_col1:
            if st.button("🧪 Test SMTP Connection", key="btn_test_smtp", width="stretch"):
                test_dict = {
                    "smtp_host": cfg_host,
                    "smtp_port": int(cfg_port),
                    "smtp_user": cfg_user,
                    "smtp_password": cfg_pass,
                    "sender_name": cfg_sender,
                    "use_tls": cfg_tls
                }
                success, test_msg = test_smtp_connection(test_dict)
                if success:
                    st.success(f"✅ Connection successful: {test_msg}")
                else:
                    st.error(f"❌ Connection failed: {test_msg}")

        with test_col2:
            if st.button("💾 Save SMTP Settings", key="btn_save_smtp", width="stretch"):
                save_smtp_config({
                    "smtp_host": cfg_host,
                    "smtp_port": int(cfg_port),
                    "smtp_user": cfg_user,
                    "smtp_password": cfg_pass,
                    "sender_name": cfg_sender,
                    "use_tls": cfg_tls
                })
                st.toast("SMTP settings saved successfully! 💾", icon="✅")

    # Batch Actions Row: Deep Harvesting & 1-Click Dispatcher
    action_box1, action_box2 = st.columns([1.5, 2])

    with action_box1:
        with st.container(border=True):
            st.markdown("### 🔍 Deep Email Harvester")
            pending_no_email = [l for l in db.get_leads(status="Pending", limit=200) if not l.get("email")]
            st.caption(f"There are **{len(pending_no_email)}** pending leads without emails. Scans search engines and directory records.")
            if st.button(f"Scan Top 10 Missing Emails", disabled=len(pending_no_email) == 0, key="btn_harvest_batch", width="stretch"):
                h_prog = st.progress(0.0)
                harvested_count = 0
                for idx, lead_item in enumerate(pending_no_email[:10]):
                    h_prog.progress((idx + 1) / min(10, len(pending_no_email)))
                    found = social_finder.harvest_deep_email(lead_item["business_name"], lead_item["district"])
                    if found:
                        db.update_lead_email(lead_item["lead_id"], found)
                        harvested_count += 1
                    time.sleep(0.5)
                h_prog.empty()
                st.toast(f"Harvest complete! Discovered {harvested_count} new emails. 🎉", icon="📧")
                st.rerun()

    with action_box2:
        with st.container(border=True):
            st.markdown("### 🚀 1-Click Batch Dispatcher")
            st.caption(f"**{len(pending_email_leads)}** verified business emails waiting in queue. Employs 2-4s randomized anti-spam delays.")
            if st.button(f"🚀 Send All Verified Emails ({len(pending_email_leads)})", type="primary", disabled=len(pending_email_leads) == 0, key="btn_batch_dispatch_all", width="stretch"):
                send_prog = st.progress(0.0)
                send_status = st.empty()
                sent_ok = 0
                sent_fail = 0

                for idx, em_lead in enumerate(pending_email_leads):
                    send_status.markdown(f"Sending ({idx + 1}/{len(pending_email_leads)}): **{em_lead['business_name']}** (`{em_lead['email']}`)...")
                    send_prog.progress((idx + 1) / len(pending_email_leads))

                    em_content = generate_default_email(em_lead)
                    ok, res_text = send_email(
                        to_email=em_lead["email"],
                        subject=em_content["subject"],
                        body_text=em_content["body_text"],
                        body_html=em_content["body_html"]
                    )

                    if ok:
                        db.mark_email_sent(em_lead["lead_id"], "Contacted", "Sent via 1-Click Batch Email Dispatcher")
                        sent_ok += 1
                    else:
                        sent_fail += 1

                    # Polite randomized delay between sends
                    time.sleep(random.uniform(2.0, 4.0))

                send_prog.empty()
                send_status.empty()
                st.success(f"Batch dispatch complete: {sent_ok} sent successfully, {sent_fail} failed.")
                st.rerun()

    st.markdown("---")

    # Individual Email Review & Send Cards
    st.markdown("### 📨 Review & Send Individual Emails")

    if not pending_email_leads:
        st.info("No pending leads with verified emails in queue. Harvest emails or scrape new leads to populate this queue!")
    else:
        for idx, e_lead in enumerate(pending_email_leads[:20]):
            e_id = e_lead["lead_id"]
            default_e = generate_default_email(e_lead)

            with st.container(border=True):
                e_h1, e_h2 = st.columns([3, 1])
                with e_h1:
                    st.markdown(f"#### {e_lead['business_name']}")
                    st.caption(f"**{e_lead['industry_category']}** | {e_lead['district']}, {e_lead['state']} | Rating: {e_lead['rating']}★ | Phone: `{e_lead['mobile_clean'] or 'N/A'}`")
                    st.markdown(f"📧 **Recipient:** `{e_lead['email']}`")
                with e_h2:
                    st.metric("Lead Score", f"{e_lead['lead_score']}/100")

                subj_input = st.text_input("Subject:", value=default_e["subject"], key=f"e_subj_{e_id}")
                body_input = st.text_area("Email Content (Plain Text):", value=default_e["body_text"], key=f"e_body_{e_id}", height=140)

                with st.expander("👁️ Preview Responsive HTML Layout"):
                    st.components.v1.html(default_e["body_html"], height=260, scrolling=True)

                e_btn1, e_btn2 = st.columns([2, 1])
                with e_btn2:
                    if st.button(f"🚀 Send Email", key=f"btn_send_ind_{e_id}", type="primary", width="stretch"):
                        with st.spinner("Dispatching email..."):
                            html_custom = body_input.replace("\n", "<br>")
                            ok, resp = send_email(e_lead["email"], subj_input, body_input, html_custom)
                            if ok:
                                db.mark_email_sent(e_id, "Contacted", "Sent individual consultative email")
                                st.toast(f"Email sent to {e_lead['business_name']}! 🚀", icon="✅")
                                st.rerun()
                            else:
                                st.error(f"Failed to send email: {resp}")

# -------------------------------------------------------------------------
# TAB 3: MINI-CRM PIPELINE
# -------------------------------------------------------------------------
with tab_crm:
    st.markdown("## 📋 Lead Pipeline & CRM Management")

    all_leads = db.get_leads(limit=1000)
    total_count = len(all_leads)
    pending_count = sum(1 for l in all_leads if l["status"] == "Pending")
    contacted_count = sum(1 for l in all_leads if l["status"] == "Contacted")
    interested_count = sum(1 for l in all_leads if l["status"] == "Interested")

    kpi1, kpi2, kpi3, kpi4, kpi5 = st.columns(5)
    kpi1.metric("Total Leads", total_count)
    kpi2.metric("Pending", pending_count)
    kpi3.metric("Contacted", contacted_count)
    kpi4.metric("Interested", interested_count)
    conv_rate = round((interested_count / contacted_count * 100), 1) if contacted_count > 0 else 0.0
    kpi5.metric("Conversion Rate", f"{conv_rate}%")

    st.markdown("---")

    f_col1, f_col2, f_col3, f_col4 = st.columns(4)
    with f_col1:
        status_filter = st.selectbox("Status Filter", ["All", "Pending", "Contacted", "Interested", "Follow-up", "Not Interested", "Invalid Number"])
    with f_col2:
        track_filter = st.selectbox("Track Filter", ["All"] + list(TRACKS.keys()))
    with f_col3:
        funnel_filter = st.selectbox("Funnel Filter", ["All", "AUTHORITY", "FRESH"])
    with f_col4:
        search_query = st.text_input("🔍 Search Name / District / Phone", "")

    filtered = all_leads
    if status_filter != "All":
        filtered = [l for l in filtered if l["status"] == status_filter]
    if track_filter != "All":
        filtered = [l for l in filtered if l["target_track"] == track_filter]
    if funnel_filter != "All":
        filtered = [l for l in filtered if l["lead_track"] == funnel_filter]
    if search_query:
        sq = search_query.lower()
        filtered = [
            l for l in filtered if sq in l["business_name"].lower() or sq in l["district"].lower() or sq in str(l["mobile_clean"])
        ]

    st.caption(f"Showing {len(filtered)} leads:")

    if filtered:
        crm_df = pd.DataFrame([{
            "Score": l["lead_score"],
            "Status": l["status"],
            "Track": l["lead_track"],
            "Service": l["target_track"],
            "Business Name": l["business_name"],
            "Rating": f"{l['rating']}★ ({l['review_count']})",
            "Mobile": l["mobile_clean"],
            "Email": l.get("email") or "",
            "Channel": l.get("outreach_channel") or "WhatsApp",
            "District": l["district"],
            "Notes": l["notes"],
            "lead_id": l["lead_id"]
        } for l in filtered])

        st.dataframe(
            crm_df.drop(columns=["lead_id"]),
            width="stretch",
            height=380
        )

        st.markdown("### ✏️ Quick Lead Status & Notes Update")
        up_col1, up_col2, up_col3, up_col4 = st.columns([3, 2, 3, 1.5])

        lead_options = {f"{l['business_name']} ({l['district']}) - {l['status']}": l["lead_id"] for l in filtered}
        with up_col1:
            sel_lead_label = st.selectbox("Select Lead to Update", list(lead_options.keys()))
        with up_col2:
            new_st = st.selectbox("New Status", ["Pending", "Contacted", "Interested", "Follow-up", "Not Interested", "Invalid Number"])
        with up_col3:
            lead_obj = next(l for l in filtered if l["lead_id"] == lead_options[sel_lead_label])
            custom_note = st.text_input("Notes", value=lead_obj.get("notes") or "")
        with up_col4:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            if st.button("Save Update", width="stretch"):
                db.update_lead_status(lead_options[sel_lead_label], new_st, custom_note)
                st.toast("Status updated successfully! ✅", icon="💾")
                st.rerun()

# -------------------------------------------------------------------------
# TAB 4: LIVE SCRAPER CONSOLE & REAL-TIME PROGRESS
# -------------------------------------------------------------------------
with tab_console:
    col_c_hdr1, col_c_hdr2 = st.columns([4, 1])
    with col_c_hdr1:
        st.markdown("## 🖥️ Live Scraper Console & Checkpoints")
        st.caption("Inspect background crawler terminal output and saved resume checkpoints.")
    with col_c_hdr2:
        if st.button("🔄 Refresh Console", key="ref_console_btn", width="stretch"):
            st.rerun()

    snap = crawler_manager.get_snapshot()

    if snap["last_error"]:
        st.error(f"⚠️ Crawler Reported Error: {snap['last_error']}")

    # Live Scraper Summary Metrics
    c_m1, c_m2, c_m3, c_m4, c_m5 = st.columns(5)
    c_m1.metric("Tasks Completed", f"{snap['stats']['tasks_completed']} / {snap['stats']['tasks_total']}")
    c_m2.metric("Cards Checked", snap["stats"]["cards_checked"])
    c_m3.metric("Skipped (Website)", snap["stats"]["filtered_website"])
    c_m4.metric("Already in DB (Skipped)", snap["stats"].get("already_in_db", 0))
    c_m5.metric("Leads Extracted", snap["stats"]["leads_qualified"])

    st.markdown("---")

    col_logs, col_checkpoints = st.columns([1.2, 1])

    with col_logs:
        st.markdown("### Real-time Terminal Logs")
        logs = crawler_manager.get_logs()
        log_text = "\n".join(logs[-60:]) if logs else "No crawler logs yet. Start the scraper from the sidebar."
        st.text_area("Console Output", log_text, height=420, key="realtime_logs_area")

        c_btn1, c_btn2 = st.columns(2)
        with c_btn1:
            if st.button("🔄 Refresh Logs", key="refresh_logs_btn", width="stretch"):
                st.rerun()
        with c_btn2:
            if st.button("🗑️ Clear Logs", key="clr_logs_btn", width="stretch"):
                crawler_manager.clear_logs()
                st.rerun()

    with col_checkpoints:
        st.markdown("### Checkpoint Coverage Metrics")
        cp_list = db.get_checkpoints(limit=15)

        if cp_list:
            cp_df = pd.DataFrame(cp_list)
            st.dataframe(cp_df, width="stretch", height=420)
        else:
            st.info("No checkpoints recorded yet. Completed pincode clusters are saved automatically.")

# -------------------------------------------------------------------------
# TAB 5: EXPORT DATA
# -------------------------------------------------------------------------
with tab_export:
    st.markdown("## 💾 Export Verified Leads to CSV")
    st.caption("Exports full schema with lead scores, funnel tracks, contact information, and personalized outreach pitches.")

    exp_col1, exp_col2 = st.columns(2)
    with exp_col1:
        exp_status = st.selectbox("Filter Status for Export", ["All", "Pending", "Contacted", "Interested", "Follow-up"])
    with exp_col2:
        exp_track = st.selectbox("Filter Track for Export", ["All"] + list(TRACKS.keys()))

    export_filename = f"epexio_leads_{exp_status.lower()}_{int(time.time())}.csv"

    leads_to_export = db.get_leads(
        status=None if exp_status == "All" else exp_status,
        target_track=None if exp_track == "All" else exp_track,
        limit=5000
    )

    if leads_to_export:
        export_df = pd.DataFrame(leads_to_export)
        csv_data = export_df.to_csv(index=False).encode("utf-8")

        st.download_button(
            label=f"📥 Download CSV ({len(leads_to_export)} leads)",
            data=csv_data,
            file_name=export_filename,
            mime="text/csv",
            type="primary"
        )
        st.dataframe(export_df.head(10), width="stretch")
    else:
        st.warning("No leads found matching the selected export filters.")
