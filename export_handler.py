"""
Module 5: Storage & Mini-CRM Exporter (export_handler.py)
Handles SQLite persistence, schema migrations, dual-track scoring,
daily quota counters, and quick CRM status actions.
"""
import os
import re
import sqlite3
import hashlib
import csv
from datetime import datetime, date
from typing import Dict, Any, List, Optional
from config import DEFAULT_DB_PATH, DEFAULT_EXPORT_CSV
from ai_generator import AIGenerator

class ExportHandler:
    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._init_db()
        self.ai = AIGenerator()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Enable Write-Ahead Logging (WAL) for safe multi-threaded concurrency
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=30000;")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                lead_id TEXT PRIMARY KEY,
                pincode INTEGER,
                district TEXT,
                state TEXT,
                business_name TEXT,
                industry_category TEXT,
                target_track TEXT,
                phone_raw TEXT,
                mobile_clean TEXT,
                is_mobile BOOLEAN,
                whatsapp_link TEXT,
                email TEXT,
                instagram_handle TEXT,
                facebook_url TEXT,
                full_address TEXT,
                rating REAL,
                review_count INTEGER,
                maps_url TEXT UNIQUE,
                has_website BOOLEAN DEFAULT 0,
                pitch_angle TEXT,
                lead_score INTEGER DEFAULT 0,
                lead_track TEXT DEFAULT 'FRESH',
                status TEXT DEFAULT 'Pending',
                personalized_message TEXT,
                notes TEXT DEFAULT '',
                contacted_date TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
            conn.commit()

        # Migrate any missing columns before creating indexes
        self._migrate_db()

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE leads SET district = 'Ahmedabad' WHERE LOWER(TRIM(district)) = 'ahmadabad'")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_mobile ON leads(mobile_clean) WHERE mobile_clean != ''")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_track ON leads(target_track)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_leads_lead_track ON leads(lead_track)")

            # Checkpoints Table for Resume Capability
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS checkpoints (
                pincode INTEGER,
                track TEXT,
                keyword TEXT,
                leads_found INTEGER,
                status TEXT,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (pincode, track, keyword)
            )
            """)

            # Outreach Learning Table for In-Context Memory & Continuous Tuning
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS outreach_learning (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT,
                track TEXT,
                industry TEXT,
                original_ai_msg TEXT,
                user_edited_msg TEXT,
                user_action TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_learning_track ON outreach_learning(track, industry)")
            conn.commit()

    def _migrate_db(self):
        """Seamlessly adds any missing CRM, Email and Dual-Track columns to existing databases."""
        expected_columns = {
            "lead_score": "INTEGER DEFAULT 0",
            "lead_track": "TEXT DEFAULT 'FRESH'",
            "status": "TEXT DEFAULT 'Pending'",
            "personalized_message": "TEXT",
            "notes": "TEXT DEFAULT ''",
            "contacted_date": "TEXT DEFAULT ''",
            "outreach_channel": "TEXT DEFAULT 'WhatsApp'"
        }
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(leads)")
            existing_cols = {row["name"] for row in cursor.fetchall()}

            for col_name, col_def in expected_columns.items():
                if col_name not in existing_cols:
                    try:
                        cursor.execute(f"ALTER TABLE leads ADD COLUMN {col_name} {col_def}")
                    except Exception:
                        pass
            conn.commit()

    @staticmethod
    def calculate_lead_score_and_track(lead: Dict[str, Any]) -> tuple[int, str]:
        """
        Classifies lead into 3-Tier Qualification Funnel and computes prioritization score [0-100].
        - FRESH: 0 to 5 reviews
        - AUTHORITY: 15+ reviews AND rating >= 4.2
        - GROWING: Everything else (6 to 14 reviews, or 15+ reviews with rating < 4.2)
        """
        rating = float(lead.get("rating", 0.0) or 0.0)
        reviews = int(lead.get("review_count", 0) or 0)
        is_mobile = bool(lead.get("is_mobile", False))
        address = str(lead.get("full_address", "") or "")

        # 1. Determine Lead Funnel Track
        if reviews <= 5:
            lead_track = "FRESH"
        elif reviews >= 15 and rating >= 4.2:
            lead_track = "AUTHORITY"
        else:
            lead_track = "GROWING"

        # 2. Compute Prioritization Score
        score = 50
        if is_mobile:
            score += 25
        if len(address) > 15:
            score += 10

        if lead_track == "AUTHORITY":
            if rating >= 4.7:
                score += 15
            elif rating >= 4.3:
                score += 10
            if reviews >= 50:
                score += 15
            elif reviews >= 20:
                score += 10
        elif lead_track == "GROWING":
            if not lead.get("has_website", False):
                score += 5
        else:
            if reviews <= 2:
                score += 15
            if not lead.get("has_website", False):
                score += 10

        return min(max(score, 10), 100), lead_track

    @staticmethod
    def normalize_district(district: Optional[str]) -> str:
        """Normalizes known district spelling variants (e.g. Ahmadabad -> Ahmedabad)."""
        if not district:
            return ""
        cleaned = str(district).strip()
        if cleaned.lower() == "ahmadabad":
            return "Ahmedabad"
        return cleaned

    @staticmethod
    def generate_lead_id(name: str, phone: str, maps_url: str = "") -> str:
        seed = f"{name.strip().lower()}_{phone.strip()}_{maps_url.strip()}"
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:16]

    def is_duplicate(self, mobile_clean: str, maps_url: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if maps_url:
                cursor.execute("SELECT 1 FROM leads WHERE maps_url = ?", (maps_url,))
                if cursor.fetchone():
                    return True
            if mobile_clean:
                cursor.execute("SELECT 1 FROM leads WHERE mobile_clean = ?", (mobile_clean,))
                if cursor.fetchone():
                    return True
        return False

    def get_existing_identifiers(self) -> tuple[set, set]:
        """
        Returns sets of (canonical_maps_urls, normalized_names) for instant O(1) deduplication.
        Queries existing maps_url and business_name from the leads table.
        """
        existing_urls = set()
        existing_names = set()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT maps_url, business_name FROM leads")
            rows = cursor.fetchall()

            for row in rows:
                url = row["maps_url"]
                name = row["business_name"]
                if url:
                    # Strip dynamic URL parameters for canonical match
                    clean_url = url.split("?")[0].strip()
                    if clean_url:
                        existing_urls.add(clean_url)
                if name:
                    # Strip punctuation and whitespace for fuzzy name match
                    norm_name = re.sub(r'[^\w\s]', '', name).strip().lower()
                    if norm_name:
                        existing_names.add(norm_name)

        return existing_urls, existing_names

    def is_checkpoint_completed(self, pincode: int, track: str, keyword: str, deep_rescan: bool = False) -> bool:
        """Checks if a pincode/keyword task was previously completed. Bypasses check if deep_rescan=True."""
        if deep_rescan:
            return False

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT 1 FROM checkpoints WHERE pincode = ? AND track = ? AND keyword = ? AND status = 'COMPLETED'",
                (pincode, track, keyword)
            )
            return cursor.fetchone() is not None

    def record_checkpoint(self, pincode: int, track: str, keyword: str, leads_found: int, status: str = "COMPLETED"):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO checkpoints (pincode, track, keyword, leads_found, status, completed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (pincode, track, keyword, leads_found, status, datetime.now().isoformat()))
            conn.commit()

    def save_lead(self, lead_data: Dict[str, Any]) -> bool:
        lead_id = lead_data.get("lead_id") or self.generate_lead_id(
            lead_data.get("business_name", ""),
            lead_data.get("mobile_clean", "") or lead_data.get("phone_raw", ""),
            lead_data.get("maps_url", "")
        )
        lead_data["lead_id"] = lead_id

        mobile_clean = lead_data.get("mobile_clean", "")
        maps_url = lead_data.get("maps_url", "")

        if self.is_duplicate(mobile_clean, maps_url):
            return False

        # Calculate score and track
        score, track = self.calculate_lead_score_and_track(lead_data)
        lead_data["lead_score"] = score
        lead_data["lead_track"] = track

        # Normalize track and industry fields so custom callers using track/industry/category work seamlessly
        resolved_track = lead_data.get("target_track") or lead_data.get("track") or ""
        resolved_industry = (
            lead_data.get("industry_category")
            or lead_data.get("industry")
            or lead_data.get("category")
            or ""
        )
        lead_data["target_track"] = resolved_track
        lead_data["industry_category"] = resolved_industry

        # Generate personalized message if not already present
        if not lead_data.get("personalized_message"):
            lead_data["personalized_message"] = self.ai.generate_outreach(lead_data)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("""
                INSERT OR IGNORE INTO leads (
                    lead_id, pincode, district, state, business_name, industry_category,
                    target_track, phone_raw, mobile_clean, is_mobile, whatsapp_link,
                    email, instagram_handle, facebook_url, full_address, rating,
                    review_count, maps_url, has_website, pitch_angle,
                    lead_score, lead_track, status, personalized_message, notes, contacted_date
                ) VALUES (
                    :lead_id, :pincode, :district, :state, :business_name, :industry_category,
                    :target_track, :phone_raw, :mobile_clean, :is_mobile, :whatsapp_link,
                    :email, :instagram_handle, :facebook_url, :full_address, :rating,
                    :review_count, :maps_url, :has_website, :pitch_angle,
                    :lead_score, :lead_track, :status, :personalized_message, :notes, :contacted_date
                )
                """, {
                    "lead_id": lead_id,
                    "pincode": int(lead_data.get("pincode", 0)),
                    "district": self.normalize_district(lead_data.get("district", "")),
                    "state": lead_data.get("state", ""),
                    "business_name": lead_data.get("business_name", ""),
                    "industry_category": resolved_industry,
                    "target_track": resolved_track,
                    "phone_raw": lead_data.get("phone_raw", ""),
                    "mobile_clean": mobile_clean,
                    "is_mobile": 1 if lead_data.get("is_mobile") else 0,
                    "whatsapp_link": lead_data.get("whatsapp_link", ""),
                    "email": lead_data.get("email", ""),
                    "instagram_handle": lead_data.get("instagram_handle", ""),
                    "facebook_url": lead_data.get("facebook_url", ""),
                    "full_address": lead_data.get("full_address", ""),
                    "rating": float(lead_data.get("rating", 0.0) or 0.0),
                    "review_count": int(lead_data.get("review_count", 0) or 0),
                    "maps_url": maps_url.strip() if maps_url and maps_url.strip() else None,
                    "has_website": 1 if lead_data.get("has_website") else 0,
                    "pitch_angle": lead_data.get("pitch_angle", ""),
                    "lead_score": score,
                    "lead_track": track,
                    "status": lead_data.get("status", "Pending"),
                    "personalized_message": lead_data.get("personalized_message", ""),
                    "notes": lead_data.get("notes", ""),
                    "contacted_date": lead_data.get("contacted_date", "")
                })
                conn.commit()
                return cursor.rowcount > 0
            except Exception:
                return False

    def update_lead_status(self, lead_id: str, new_status: str, notes: Optional[str] = None, channel: Optional[str] = None) -> bool:
        """Updates status, optional channel, and tracks contacted_date for the daily quota."""
        today_str = date.today().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            ch_clause = ", outreach_channel = ?" if channel else ""
            params = [new_status]
            if channel:
                params.append(channel)
            if notes is not None:
                query = f"""
                UPDATE leads
                SET status = ?{ch_clause}, notes = ?,
                    contacted_date = CASE WHEN ? IN ('Contacted', 'Interested', 'Follow-up') AND (contacted_date = '' OR contacted_date IS NULL) THEN ? ELSE contacted_date END
                WHERE lead_id = ?
                """
                params.extend([notes, new_status, today_str, lead_id])
            else:
                query = f"""
                UPDATE leads
                SET status = ?{ch_clause},
                    contacted_date = CASE WHEN ? IN ('Contacted', 'Interested', 'Follow-up') AND (contacted_date = '' OR contacted_date IS NULL) THEN ? ELSE contacted_date END
                WHERE lead_id = ?
                """
                params.extend([new_status, today_str, lead_id])
            cursor.execute(query, params)
            conn.commit()
            return cursor.rowcount > 0

    def update_lead_message(self, lead_id: str, new_message: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE leads SET personalized_message = ? WHERE lead_id = ?", (new_message, lead_id))
            conn.commit()
            return cursor.rowcount > 0

    def update_lead_email(self, lead_id: str, email: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE leads SET email = ? WHERE lead_id = ?", (email.strip(), lead_id))
            conn.commit()
            return cursor.rowcount > 0

    def mark_email_sent(self, lead_id: str, status: str = "Contacted", notes: str = "Dispatched via SMTP Outreach Hub") -> bool:
        return self.update_lead_status(lead_id, status, notes=notes, channel="Email")

    def get_pending_email_leads(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieves pending leads that have a valid verified email address."""
        query = """
        SELECT * FROM leads 
        WHERE status = 'Pending' 
          AND email IS NOT NULL 
          AND email != ''
          AND email LIKE '%@%.%'
        ORDER BY lead_score DESC
        LIMIT ?
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return [dict(r) for r in cursor.fetchall()]

    def record_learning(
        self,
        lead_id: str,
        track: str,
        industry: str,
        original_ai_msg: str,
        user_edited_msg: str,
        user_action: str = "Contacted"
    ) -> bool:
        """Stores user manual edits and outreach feedback in memory for continuous behavioral tuning."""
        if not user_edited_msg or user_edited_msg.strip() == (original_ai_msg or "").strip():
            return False # No edits made, skip recording duplicate
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO outreach_learning (lead_id, track, industry, original_ai_msg, user_edited_msg, user_action)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (lead_id, track, industry, original_ai_msg, user_edited_msg.strip(), user_action))
            conn.commit()
            return True

    def get_learning_examples(self, track: Optional[str] = None, industry: Optional[str] = None, limit: int = 3) -> List[Dict[str, Any]]:
        """Retrieves recent high-converting human-edited message samples for in-context prompting."""
        query = "SELECT * FROM outreach_learning WHERE 1=1"
        params = []
        if track:
            query += " AND track = ?"
            params.append(track)
        if industry:
            query += " AND (industry LIKE ? OR industry = '')"
            params.append(f"%{industry}%")
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()
            if not rows and track:
                cursor.execute("SELECT * FROM outreach_learning WHERE track = ? ORDER BY id DESC LIMIT ?", (track, limit))
                rows = cursor.fetchall()
            return [dict(r) for r in rows]

    def get_daily_contacted_count(self) -> int:
        """Counts how many leads were marked Contacted today."""
        today_str = date.today().isoformat()
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM leads WHERE contacted_date = ?", (today_str,))
            return cursor.fetchone()[0]

    def get_filter_options(
        self,
        status: str = "Pending",
        state: Optional[str] = None,
        district: Optional[str] = None,
        target_track: Optional[str] = None
    ) -> Dict[str, List[Any]]:
        """Returns distinct states, districts, pincodes, and dates available in leads for UI filters."""
        with self._get_connection() as conn:
            cursor = conn.cursor()

            state_query = "SELECT DISTINCT state FROM leads WHERE status = ? AND state != ''"
            state_params: List[Any] = [status]
            if target_track:
                state_query += " AND target_track = ?"
                state_params.append(target_track)
            state_query += " ORDER BY state ASC"
            cursor.execute(state_query, state_params)
            states = [r["state"] for r in cursor.fetchall()]

            dist_query = "SELECT DISTINCT district FROM leads WHERE status = ? AND district != ''"
            dist_params: List[Any] = [status]
            if target_track:
                dist_query += " AND target_track = ?"
                dist_params.append(target_track)
            if state:
                dist_query += " AND state = ?"
                dist_params.append(state)
            dist_query += " ORDER BY district ASC"
            cursor.execute(dist_query, dist_params)
            districts = sorted({
                self.normalize_district(r["district"])
                for r in cursor.fetchall()
                if self.normalize_district(r["district"])
            })

            pin_query = "SELECT DISTINCT pincode FROM leads WHERE status = ? AND pincode > 0"
            pin_params: List[Any] = [status]
            if target_track:
                pin_query += " AND target_track = ?"
                pin_params.append(target_track)
            if state:
                pin_query += " AND state = ?"
                pin_params.append(state)
            if district:
                norm_dist = self.normalize_district(district)
                if norm_dist.lower() == "ahmedabad":
                    pin_query += " AND LOWER(TRIM(district)) IN ('ahmedabad', 'ahmadabad')"
                else:
                    pin_query += " AND district = ?"
                    pin_params.append(norm_dist)
            pin_query += " ORDER BY pincode ASC"
            cursor.execute(pin_query, pin_params)
            pincodes = [r["pincode"] for r in cursor.fetchall()]

            date_query = "SELECT DISTINCT DATE(created_at) as cdate FROM leads WHERE status = ? AND created_at != ''"
            date_params: List[Any] = [status]
            if target_track:
                date_query += " AND target_track = ?"
                date_params.append(target_track)
            date_query += " ORDER BY cdate DESC"
            cursor.execute(date_query, date_params)
            dates = [str(r["cdate"]) for r in cursor.fetchall() if r["cdate"]]

            return {
                "states": states,
                "districts": districts,
                "pincodes": pincodes,
                "dates": dates
            }

    def get_leads_count(
        self,
        status: Optional[str] = None,
        lead_track: Optional[str] = None,
        target_track: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        pincode: Optional[int] = None,
        date_str: Optional[str] = None
    ) -> int:
        query = "SELECT COUNT(*) FROM leads WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if lead_track:
            query += " AND lead_track = ?"
            params.append(lead_track)
        if target_track:
            query += " AND target_track = ?"
            params.append(target_track)
        if state:
            query += " AND state LIKE ?"
            params.append(f"%{state}%")
        if district:
            query += " AND district LIKE ?"
            params.append(f"%{district}%")
        if pincode:
            query += " AND pincode = ?"
            params.append(pincode)
        if date_str:
            query += " AND DATE(created_at) = ?"
            params.append(date_str)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchone()[0]

    def get_leads(
        self,
        status: Optional[str] = None,
        lead_track: Optional[str] = None,
        target_track: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        pincode: Optional[int] = None,
        date_str: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        order_by: str = "lead_score DESC"
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM leads WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if lead_track:
            query += " AND lead_track = ?"
            params.append(lead_track)
        if target_track:
            query += " AND target_track = ?"
            params.append(target_track)
        if state:
            query += " AND state LIKE ?"
            params.append(f"%{state}%")
        if district:
            query += " AND district LIKE ?"
            params.append(f"%{district}%")
        if pincode:
            query += " AND pincode = ?"
            params.append(pincode)
        if date_str:
            query += " AND DATE(created_at) = ?"
            params.append(date_str)

        query += f" ORDER BY {order_by}"
        if limit:
            query += " LIMIT ?"
            params.append(limit)
            if offset:
                query += " OFFSET ?"
                params.append(offset)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def regenerate_all_outreach_messages(self, force: bool = False) -> int:
        """
        Regenerates personalized outreach pitches for leads in the database using the new consultative prompt formula.
        If force=False: updates any lead whose message is empty, < 30 chars, starts with 'Hi ', or lacks 'Epexio Techno Solutions'.
        If force=True: updates all Pending leads.
        Returns the count of updated leads.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM leads WHERE status = 'Pending'")
            leads = [dict(r) for r in cursor.fetchall()]

            updated_count = 0
            for lead in leads:
                current_msg = lead.get("personalized_message") or ""
                needs_update = False
                if force:
                    needs_update = True
                elif (
                    not current_msg
                    or len(current_msg.strip()) < 30
                    or "Epexio Techno Solutions" not in current_msg
                    or current_msg.strip().startswith("Hi ")
                    or "losing high-intent bookings" in current_msg
                ):
                    needs_update = True

                if needs_update:
                    new_msg = self.ai.generate_outreach(lead)
                    cursor.execute(
                        "UPDATE leads SET personalized_message = ? WHERE lead_id = ?",
                        (new_msg, lead["lead_id"])
                    )
                    updated_count += 1

            conn.commit()
            return updated_count

    def export_to_csv(self, export_path: str = DEFAULT_EXPORT_CSV, status_filter: Optional[str] = None, track_filter: Optional[str] = None) -> int:
        columns = [
            "lead_id", "lead_score", "lead_track", "status", "pincode", "district", "state",
            "business_name", "industry_category", "target_track", "phone_raw", "mobile_clean",
            "is_mobile", "whatsapp_link", "personalized_message", "email", "instagram_handle",
            "facebook_url", "full_address", "rating", "review_count", "maps_url",
            "has_website", "pitch_angle", "notes", "contacted_date", "created_at"
        ]

        query = f"SELECT {', '.join(columns)} FROM leads WHERE 1=1"
        params = []
        if status_filter:
            query += " AND status = ?"
            params.append(status_filter)
        if track_filter:
            query += " AND target_track = ?"
            params.append(track_filter)
        query += " ORDER BY lead_score DESC"

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()

            with open(export_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                for row in rows:
                    writer.writerow([
                        bool(val) if col in ("is_mobile", "has_website") else val
                        for col, val in zip(columns, row)
                    ])

        return len(rows)

    def get_lead_count(self, status: Optional[str] = None) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if status:
                cursor.execute("SELECT COUNT(*) FROM leads WHERE status = ?", (status,))
            else:
                cursor.execute("SELECT COUNT(*) FROM leads")
            return cursor.fetchone()[0]

    def get_checkpoints(self, limit: int = 15) -> List[Dict[str, Any]]:
        """Returns recent crawler checkpoints safely without blocking."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM checkpoints ORDER BY completed_at DESC LIMIT ?",
                (limit,)
            )
            return [dict(r) for r in cursor.fetchall()]
