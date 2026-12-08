import html
import json
import pandas as pd
import streamlit as st
from sqlalchemy import text
from agent import load_config, CONFIG_PATH, engine, run_pipeline, init_db, validate_safe_url


import os
import hmac
import html
import json
import pandas as pd
import streamlit as st
from sqlalchemy import text
from agent import load_config, CONFIG_PATH, engine, run_pipeline, init_db, validate_safe_url

st.set_page_config(page_title="AI Job Hunter & Application Tracker", page_icon="🎯", layout="wide")


def check_password():
    expected_pwd = st.secrets.get("APP_PASSWORD") or os.getenv("APP_PASSWORD", "")
    if not expected_pwd:
        return  # Skip gate only if no password is configured
    if st.session_state.get("authenticated"):
        return

    st.title("🔒 Job Hunter Control Center")
    pwd = st.text_input("Enter Dashboard Password", type="password")
    if st.button("Unlock", type="primary"):
        if hmac.compare_digest(pwd, expected_pwd):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()


check_password()
init_db()

st.set_page_config(page_title="AI Job Hunter & Application Tracker", page_icon="🎯", layout="wide")
init_db()

# Custom CSS for clean, high-contrast job cards & badges
st.markdown("""
<style>
.job-card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 18px 22px;
    margin-bottom: 14px;
}
.job-card-top {
    border-left: 5px solid #2ea043;
}
.job-card-mid {
    border-left: 5px solid #d29922;
}
.job-title {
    font-size: 1.22rem;
    font-weight: 700;
    color: #f0f6fc;
    margin-bottom: 4px;
}
.job-meta {
    font-size: 0.92rem;
    color: #8b949e;
    margin-bottom: 10px;
}
.badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 700;
    margin-right: 6px;
    letter-spacing: 0.3px;
}
.badge-high { background: rgba(46, 160, 67, 0.2); color: #3fb950; border: 1px solid #2ea043; }
.badge-mid  { background: rgba(210, 153, 34, 0.2); color: #e3b341; border: 1px solid #d29922; }
.badge-src  { background: rgba(56, 139, 253, 0.18); color: #58a6ff; border: 1px solid #1f6feb; }
.badge-loc  { background: rgba(139, 148, 158, 0.15); color: #c9d1d9; border: 1px solid #30363d; }
</style>
""", unsafe_allow_html=True)

ALLOWED_STATUSES = {"Yet to Apply", "Applied", "Ignored"}


def update_status(job_hash: str, new_status: str):
    if new_status not in ALLOWED_STATUSES:
        return
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE jobs SET status = :s WHERE job_hash = :h"),
            {"s": new_status, "h": str(job_hash)[:64]},
        )


st.title("🎯 Automated Job Discovery & Application Tracker")
st.caption("100% Official Public APIs & RSS • Telegram push alerts • Auto-deletes unapplied jobs after 14 days • Runs every 4 hours")

tab_jobs, tab_settings = st.tabs(["📋 Curated Matches & Tracker", "⚙️ Search, Feeds & Resume Settings"])

with tab_jobs:
    df = pd.read_sql_query("SELECT * FROM jobs ORDER BY match_score DESC, created_at DESC", engine)

    if df.empty:
        st.info("No jobs scanned yet. Go to 'Search, Feeds & Resume Settings' and click 'Run API Fetch & Scorer Now'.")
    else:
        df["status"] = df["status"].fillna("Yet to Apply")
        df["site"] = df["site"].fillna("other").str.lower()

        yet_to_apply_df = df[(df["status"] == "Yet to Apply") & (df["match_score"] >= 7)]
        applied_df = df[df["status"] == "Applied"]
        top_unapplied = df[(df["status"] == "Yet to Apply") & (df["match_score"] >= 8)]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("🔥 Top Unapplied (8+)", len(top_unapplied))
        m2.metric("⏳ Yet to Apply (7+)", len(yet_to_apply_df))
        m3.metric("✅ Applied", len(applied_df))
        m4.metric("🗄️ Active DB Rows (14d TTL)", len(df))

        if not top_unapplied.empty:
            st.warning(
                f"⏰ **Action Nudge:** You have **{len(top_unapplied)} high-match (8+/10)** roles waiting in **Yet to Apply**."
            )

        # Clean Filter Bar
        f1, f2, f3, f4 = st.columns([2, 1.5, 1.5, 2])
        search_q = f1.text_input("🔍 Search Role, Company, or Skill", placeholder="e.g. AI, Spark, Python, Remote...")
        status_filter = f2.selectbox("Status", ["Yet to Apply", "Applied", "Ignored", "All"], index=0)
        min_filter = f3.slider("Min Score", 1, 10, 7)
        available_sources = sorted(df["site"].unique().tolist())
        board_filter = f4.multiselect("Source Feeds", options=available_sources, default=available_sources)

        filtered = df[df["match_score"] >= min_filter]
        if board_filter:
            filtered = filtered[filtered["site"].isin(board_filter)]
        if status_filter != "All":
            filtered = filtered[filtered["status"] == status_filter]
        if search_q.strip():
            q = search_q.strip().lower()
            filtered = filtered[
                filtered["title"].str.lower().str.contains(q, na=False)
                | filtered["company"].str.lower().str.contains(q, na=False)
                | filtered["summary"].str.lower().str.contains(q, na=False)
            ]

        st.markdown(f"#### Showing **{len(filtered)}** matching opportunities")

        for _, row in filtered.iterrows():
            score = int(row["match_score"])
            card_cls = "job-card-top" if score >= 8 else "job-card-mid"
            score_badge_cls = "badge-high" if score >= 8 else "badge-mid"
            esc = html.escape

            st.markdown(
                f"""
                <div class="job-card {card_cls}">
                    <div style="margin-bottom: 8px;">
                        <span class="badge {score_badge_cls}">⭐ {score}/10 MATCH</span>
                        <span class="badge badge-src">{esc(row['site'].upper())}</span>
                        <span class="badge badge-loc">📍 {esc(str(row['location']))}</span>
                        <span class="badge badge-loc">🕒 {esc(str(row['created_at'])[:10])}</span>
                    </div>
                    <div class="job-title">{esc(str(row['title']))}</div>
                    <div class="job-meta">🏢 <strong>{esc(str(row['company']))}</strong> • Status: <strong>{esc(str(row['status']))}</strong></div>
                    <div style="color: #d0d7de; font-size: 0.96rem; line-height: 1.5;">{esc(str(row['summary']))}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            col_left, col_right = st.columns([3.2, 1])
            with col_left:
                gaps = json.loads(row["missing_skills"]) if row["missing_skills"] else []
                if gaps:
                    st.caption(f"⚠️ **Keywords / Skills to Bridge:** {', '.join(gaps)}")

                with st.expander("✨ View Tailored Resume Bullets & Quick Cover Pitch", expanded=(score >= 9)):
                    bullets = json.loads(row["tailored_bullets"]) if row["tailored_bullets"] else []
                    st.markdown("**Tailored Resume Bullets:**")
                    st.code("\n".join([f"• {b}" for b in bullets]), language="markdown")
                    st.markdown("**Quick Recruiter DM / Cover Note:**")
                    st.info(row["quick_pitch"])

            with col_right:
                safe_apply_url = validate_safe_url(str(row["job_url"]))
                if safe_apply_url:
                    st.link_button("🔗 Apply Now", safe_apply_url, type="primary", use_container_width=True)
                else:
                    st.error("Blocked unsafe URL")

                b1, b2 = st.columns(2)
                if row["status"] != "Applied":
                    if b1.button("✅ Applied", key=f"app_{row['job_hash']}", use_container_width=True):
                        update_status(row["job_hash"], "Applied")
                        st.rerun()
                else:
                    if b1.button("↩️ Undo", key=f"undo_{row['job_hash']}", use_container_width=True):
                        update_status(row["job_hash"], "Yet to Apply")
                        st.rerun()

                if row["status"] != "Ignored":
                    if b2.button("🚫 Skip", key=f"ign_{row['job_hash']}", use_container_width=True):
                        update_status(row["job_hash"], "Ignored")
                        st.rerun()

            st.markdown("<hr style='margin: 12px 0 22px 0; border-color: #21262d;'>", unsafe_allow_html=True)

        st.markdown("**⚡ Direct Browser Search Portals (Zero Scraping — Opens Normally in Browser):**")
        s1, s2, s3, s4 = st.columns(4)
        s1.link_button("💼 LinkedIn Entry-Level AI/Data", "https://www.linkedin.com/jobs/search/?keywords=Data%20Engineer%20OR%20AI%20Engineer&location=India&f_E=1%2C2&f_TPR=r86400", use_container_width=True)
        s2.link_button("🚀 Y Combinator Startups", "https://www.workatastartup.com/jobs?role=eng&demographic=any", use_container_width=True)
        s3.link_button("🇮🇳 Wellfound India AI/Data", "https://wellfound.com/role/l/data-engineer/india", use_container_width=True)
        s4.link_button("🎓 Unstop Live Tech Jobs", "https://unstop.com/jobs?oppstatus=open", use_container_width=True)

with tab_settings:
    config = load_config()
    st.subheader("Customize Target Roles, Official API Feeds & Resume")

    col1, col2 = st.columns(2)
    with col1:
        titles_str = st.text_area("Target Job Titles (one per line)", value="\n".join(config["job_titles"]), height=120)
        locations_str = st.text_area("Preferred Locations (for scoring context)", value="\n".join(config["locations"]), height=100)
        all_board_opts = ["remotive_api", "arbeitnow_api", "himalayas_api", "wwr_rss"]
        saved_boards = [b for b in config.get("job_boards", []) if b in all_board_opts]
        boards = st.multiselect(
            "Official Public APIs & RSS Feeds",
            options=all_board_opts,
            default=saved_boards or all_board_opts,
            help="All selected feeds are 100% official public APIs/RSS with zero Terms-of-Service friction.",
        )

    with col2:
        exp_level = st.text_input("Target Experience Level", value=config["experience_level"])
        excluded_str = st.text_input("Excluded Title Keywords", value=", ".join(config["excluded_keywords"]))
        c1, c2 = st.columns(2)
        hours_old = c1.number_input("Max Job Age (hours)", min_value=1, max_value=72, value=config["hours_old"])
        min_score = c2.slider("Telegram Alert Threshold", min_value=1, max_value=10, value=config["min_match_score"])

    resume_text = st.text_area("Your Master Resume / Profile Summary", value=config["resume_text"], height=160)

    col_save, col_run = st.columns([1, 1])
    if col_save.button("💾 Save Configuration", type="primary", use_container_width=True):
        updated = {
            "job_titles": [t.strip() for t in titles_str.splitlines() if t.strip()],
            "locations": [l.strip() for l in locations_str.splitlines() if l.strip()],
            "job_boards": boards,
            "experience_level": exp_level.strip(),
            "hours_old": int(hours_old),
            "min_match_score": int(min_score),
            "excluded_keywords": [k.strip() for k in excluded_str.split(",") if k.strip()],
            "resume_text": resume_text.strip(),
        }
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(updated, f, indent=2)
        st.success("Configuration saved!")

    if col_run.button("🚀 Run API Fetch & Scorer Now", use_container_width=True):
        with st.spinner("Fetching official job APIs/RSS and evaluating with Gemini 3.5 Flash-Lite..."):
            run_pipeline()
        st.success("Scan complete! Check Telegram and the 'Curated Matches & Tracker' tab.")