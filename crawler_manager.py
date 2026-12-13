"""
Thread-Safe Crawler Lifecycle & Status Manager (crawler_manager.py)
Provides thread-safe state, real-time logging, cancellation tokens,
immediate micro-step logging, and robust error isolation for the Streamlit UI.
"""
import os
import sys
import time
import logging
import threading
from collections import deque
from typing import Dict, Any, List, Optional
from process_guard import set_low_priority

logger = logging.getLogger("CrawlerManager")

class CrawlerManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(CrawlerManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.state_lock = threading.Lock()
        self.is_running: bool = False
        self.stop_requested: bool = False
        self.current_stage: str = "Idle"
        self.current_task_info: str = ""
        self.current_query: str = "None"
        self.progress: float = 0.0
        self.stats: Dict[str, int] = {
            "cards_checked": 0,
            "filtered_website": 0,
            "skipped_website": 0,
            "skipped_no_phone": 0,
            "already_in_db": 0,
            "leads_qualified": 0,
            "tasks_total": 0,
            "tasks_completed": 0
        }
        self.logs: deque = deque(maxlen=200)
        self.last_error: Optional[str] = None
        self._worker_thread: Optional[threading.Thread] = None
        self._active_crawler = None

    @property
    def is_active(self) -> bool:
        with self.state_lock:
            return self.is_running

    def log(self, message: str):
        timestamp = time.strftime("%H:%M:%S")
        entry = f"[{timestamp}] {message}"
        with self.state_lock:
            self.logs.append(entry)
        logger.info(message)

    def get_logs(self) -> List[str]:
        """Returns a thread-safe snapshot copy of current logs without mutating or clearing buffer."""
        with self.state_lock:
            return list(self.logs)

    def get_snapshot(self) -> Dict[str, Any]:
        with self.state_lock:
            return {
                "is_running": self.is_running,
                "is_active": self.is_running,
                "stop_requested": self.stop_requested,
                "current_stage": self.current_stage,
                "current_task_info": self.current_task_info,
                "current_query": self.current_query,
                "progress": self.progress,
                "stats": dict(self.stats),
                "logs": list(self.logs),
                "last_error": self.last_error
            }

    def clear_logs(self):
        with self.state_lock:
            self.logs.clear()

    def stop_crawl(self):
        with self.state_lock:
            if self.is_running:
                self.stop_requested = True
                self.current_stage = "🛑 Stopping Scraper..."
                self.logs.append(f"[{time.strftime('%H:%M:%S')}] User requested stop. Exiting cleanly...")

    def is_cancelled(self) -> bool:
        with self.state_lock:
            return self.stop_requested

    def start_crawl(
        self,
        track: str,
        state: Optional[str],
        district: Optional[str],
        pincode: Optional[str],
        max_leads: int,
        headless: bool,
        lead_type: str,
        limit_pincodes: int = 3,
        deep_rescan: bool = False,
        custom_keywords: Optional[List[str]] = None
    ) -> bool:
        with self.state_lock:
            if self.is_running:
                return False
            self.is_running = True
            self.stop_requested = False
            self.last_error = None
            self.current_stage = "Step 1: Loading Pincodes & Coordinates"
            self.current_task_info = f"Querying postal dataset for {district or state or 'India'}"
            self.current_query = f"{track} in {district or state or 'India'}"
            self.progress = 0.05
            self.stats = {
                "cards_checked": 0,
                "filtered_website": 0,
                "skipped_website": 0,
                "skipped_no_phone": 0,
                "already_in_db": 0,
                "leads_qualified": 0,
                "tasks_total": 0,
                "tasks_completed": 0
            }

        # Immediate Step-0 Logging: Pushed synchronously within milliseconds
        rescan_badge = " [Deep Rescan Active]" if deep_rescan else ""
        self.log(f"Starting scraper for Track: {track}{rescan_badge} | Filter: {district or state} (Pincode: {pincode or 'All'})")
        self.log("Step 1: Reading postal coordinates for selected area...")

        thread = threading.Thread(
            target=self._run_worker,
            args=(track, state, district, pincode, max_leads, headless, lead_type, limit_pincodes, deep_rescan, custom_keywords),
            daemon=True
        )
        self._worker_thread = thread
        thread.start()
        return True

    def _run_worker(
        self,
        track: str,
        state: Optional[str],
        district: Optional[str],
        pincode: Optional[str],
        max_leads: int,
        headless: bool,
        lead_type: str,
        limit_pincodes: int,
        deep_rescan: bool = False,
        custom_keywords: Optional[List[str]] = None
    ):
        import re
        from maps_crawler import MapsCrawler
        from target_generator import TargetGenerator
        from export_handler import ExportHandler
        from social_finder import SocialFinder

        set_low_priority()
        crawler = None

        try:
            db = ExportHandler()
            social = SocialFinder()
            tg = TargetGenerator()

            # Step 0: Pre-load existing footprints from DB for instant O(1) deduplication
            existing_urls, existing_names = db.get_existing_identifiers()
            self.log(f"Step 0: Pre-loaded {len(existing_urls)} URLs and {len(existing_names)} names for O(1) deduplication.")

            # Stage 1: Build target queue
            pincodes_list = [int(pincode)] if pincode and pincode != "All Pincodes" else None
            state_val = state if state and state != "All States" else None
            district_val = district if district and district != "All Districts" else None

            tasks = tg.get_target_queue(
                track=track,
                state=state_val,
                district=district_val,
                pincodes=pincodes_list,
                keywords=custom_keywords if track == "CUSTOM" else None,
                limit_pincodes=limit_pincodes
            )

            if not tasks:
                with self.state_lock:
                    self.current_stage = "No Tasks Found"
                    self.last_error = "No matching pincodes found for the selected area filters."
                    self.log("No tasks found matching criteria. Stopping.")
                return

            with self.state_lock:
                self.stats["tasks_total"] = len(tasks)
                self.progress = 0.10
                self.current_stage = f"Step 2: Target Queue Generated ({len(tasks)} queries)"
            self.log(f"Step 2: Target queue generated: {len(tasks)} search queries to run.")

            # Stage 2: Launch Chromium browser
            with self.state_lock:
                self.current_stage = f"Step 3: Launching Chromium Browser (Headless = {headless})"
            self.log(f"Step 3: Launching Chromium browser (Headless = {headless})...")

            crawler = MapsCrawler(headless=headless)
            self._active_crawler = crawler
            crawler.start()

            for idx, task in enumerate(tasks, 1):
                if self.is_cancelled():
                    self.log("Scraper cancellation detected. Exiting queue.")
                    break

                # Checkpoint verification: bypass completed tasks unless Deep Rescan is requested
                if not deep_rescan and db.is_checkpoint_completed(task.pincode, task.track, task.keyword):
                    self.log(f"Checkpoint already COMPLETED for {task.pincode} ({task.keyword}). Skipping. (Toggle 'Deep Rescan' to dig deeper)")
                    with self.state_lock:
                        self.stats["tasks_completed"] = idx
                        self.progress = 0.10 + (idx / len(tasks)) * 0.90
                    continue

                with self.state_lock:
                    self.current_query = f"{task.keyword} ({task.pincode})"
                    self.current_stage = f"Step 4: [Pass 1] Harvesting URLs [{idx}/{len(tasks)}]"
                    self.current_task_info = f"Query '{task.keyword}' near {task.pincode} ({task.district})"
                    self.progress = 0.10 + (idx - 1) / len(tasks) * 0.90

                self.log(f"Step 4: Navigating to Google Maps viewport URL: {task.maps_search_url}")

                def progress_cb(stage: str, msg: str, extra_stats: Optional[Dict[str, int]] = None):
                    with self.state_lock:
                        self.current_stage = stage
                        self.current_task_info = msg
                        if extra_stats:
                            if "cards_checked" in extra_stats:
                                self.stats["cards_checked"] += extra_stats["cards_checked"]
                            if "filtered_website" in extra_stats:
                                self.stats["filtered_website"] += extra_stats["filtered_website"]
                            if "skipped_website" in extra_stats:
                                self.stats["skipped_website"] += extra_stats["skipped_website"]
                            if "skipped_no_phone" in extra_stats:
                                self.stats["skipped_no_phone"] += extra_stats["skipped_no_phone"]
                            if "already_in_db" in extra_stats:
                                self.stats["already_in_db"] += extra_stats["already_in_db"]
                    self.log(f"  {msg}")

                leads = crawler.crawl_task(
                    maps_search_url=task.maps_search_url,
                    track=task.track,
                    pincode=task.pincode,
                    district=task.district,
                    state=task.state,
                    max_results_per_query=max_leads,
                    lead_type_filter=lead_type,
                    existing_urls=existing_urls,
                    existing_names=existing_names,
                    on_progress=progress_cb,
                    cancellation_token=self.is_cancelled
                )

                if self.is_cancelled():
                    break

                saved_count = 0
                for lead in leads:
                    if self.is_cancelled():
                        break

                    if task.track == "CUSTOM" and not (lead.get("industry_category") or "").strip():
                        lead["industry_category"] = task.keyword

                    # Fast, non-blocking OSINT Social lookup (1.5s max, never hang crawler)
                    try:
                        soc = social.harvest_quick(lead["business_name"], lead["district"], timeout=1.5)
                        lead["instagram_handle"] = soc.get("instagram_handle", "")
                        lead["facebook_url"] = soc.get("facebook_url", "")
                        lead["email"] = soc.get("email", "")
                    except Exception:
                        pass

                    if db.save_lead(lead):
                        saved_count += 1
                        # Update in-memory footprint sets immediately
                        if lead.get("maps_url"):
                            existing_urls.add(lead["maps_url"].split("?")[0].strip())
                        if lead.get("business_name"):
                            norm = re.sub(r'[^\w\s]', '', lead["business_name"]).strip().lower()
                            if norm:
                                existing_names.add(norm)

                        with self.state_lock:
                            self.stats["leads_qualified"] += 1
                            self.current_stage = f"Pass 2: Extracted {lead['business_name']}"
                            self.current_task_info = f"Saved: {lead['business_name']} ({lead['rating']}★)"
                        self.log(f"  ✔ [Lead Saved] {lead['business_name']} ({lead['rating']}★) | WA: {lead['whatsapp_link']}")
                    else:
                        with self.state_lock:
                            self.stats["already_in_db"] += 1

                db.record_checkpoint(task.pincode, task.track, task.keyword, saved_count)

                with self.state_lock:
                    self.stats["tasks_completed"] = idx
                    self.progress = 0.10 + (idx / len(tasks)) * 0.90

            with self.state_lock:
                if self.stop_requested:
                    self.current_stage = "Stopped by User"
                    self.log("Scrape run stopped cleanly by operator.")
                else:
                    self.current_stage = "Crawl Completed Successfully"
                    self.progress = 1.0
                    self.log(f"All {len(tasks)} tasks finished! Total qualified leads added: {self.stats['leads_qualified']}")

        except Exception as e:
            with self.state_lock:
                self.current_stage = "Error"
                self.last_error = str(e)
                self.log(f"CRITICAL CRAWLER EXCEPTION: {e}")
        finally:
            with self.state_lock:
                self.is_running = False
                self._active_crawler = None
            if crawler:
                try:
                    crawler.stop()
                except Exception:
                    pass

crawler_manager = CrawlerManager()
