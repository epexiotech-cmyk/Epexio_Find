"""
Module 2: Maps Crawler Engine (2-Pass Decoupled Architecture)
Permanently eliminates virtual DOM recycling and 'click-back' state loss:
- Pass 1 (URL Harvester): Incrementally scrolls div[role="feed"] and collects unique place URLs into an in-memory dictionary.
- Pass 2 (Direct Extractor): Directly navigates to each collected URL individually, extracting exact phone, address, and ratings without detached DOM errors.
"""
import re
import time
import random
import logging
from typing import List, Dict, Any, Optional
from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext, TimeoutError as PlaywrightTimeoutError
from config import TRACKS, USER_AGENTS
from phone_parser import sanitize_phone
from process_guard import set_low_priority

logger = logging.getLogger("MapsCrawler")

class MapsCrawler:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._pass2_leads_processed: int = 0
        self._last_pass2_skip_reason: Optional[str] = None

    def start(self):
        """Initializes Playwright browser session with anti-detection and minimal memory flags."""
        set_low_priority()
        if self.browser is not None:
            return

        self.playwright = sync_playwright().start()

        # Launch Chromium with anti-bot bypass & background priority flags
        self.browser = self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-software-rasterizer",
                "--disable-infobars",
                "--disable-extensions",
                "--lang=en-IN,en;q=0.9"
            ]
        )

        self._reset_context()

    def _reset_context(self):
        """Closes and recreates BrowserContext and Page to clear accumulated Service Worker and renderer memory."""
        try:
            if self.page:
                self.page.close()
        except Exception:
            pass
        self.page = None

        try:
            if self.context:
                self.context.close()
        except Exception:
            pass
        self.context = None

        if self.browser:
            user_agent = random.choice(USER_AGENTS)
            self.context = self.browser.new_context(
                user_agent=user_agent,
                viewport={"width": 1366, "height": 768},
                locale="en-IN",
                geolocation={"latitude": 18.5204, "longitude": 73.8567},
                permissions=["geolocation"]
            )

            # Remove navigator.webdriver footprint
            self.context.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
                window.chrome = {
                    runtime: {}
                };
            """)

            self._reset_page()

    def _reset_page(self):
        """Creates a fresh page with heavy resource blocking (images, media, fonts) to prevent memory leaks."""
        try:
            if self.page:
                self.page.close()
        except Exception:
            pass
        if self.context:
            self.page = self.context.new_page()
            self.page.set_default_timeout(7000)
            self.page.set_default_navigation_timeout(8000)
            try:
                self.page.route(
                    "**/*",
                    lambda route: route.abort() if route.request.resource_type in ["image", "media", "font"] else route.continue_()
                )
            except Exception:
                pass

    def stop(self):
        """Clean up browser instances."""
        try:
            if self.context:
                self.context.close()
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass
        finally:
            self.page = None
            self.context = None
            self.browser = None
            self.playwright = None

    def _human_delay(self, min_s: float = 1.0, max_s: float = 2.2):
        """Randomized human-like wait between operations."""
        time.sleep(random.uniform(min_s, max_s))

    def _dismiss_consent_or_dialogs(self):
        """Dismisses Google cookie/consent dialogs if prompted."""
        try:
            consent_btn = self.page.locator(
                'button:has-text("Accept all"), button:has-text("I agree"), form[action*="consent"] button'
            )
            if consent_btn.count() > 0:
                consent_btn.first.click()
                self._human_delay(0.8, 1.5)
        except Exception:
            pass

    # =========================================================================
    # PASS 1: URL & Metadata Harvester (Feed Only - Zero In-Page Card Clicking)
    # =========================================================================
    def harvest_business_urls(
        self,
        maps_search_url: str,
        max_targets: int = 15,
        existing_urls: Optional[set] = None,
        existing_names: Optional[set] = None,
        on_progress=None,
        cancellation_token=None
    ) -> tuple[List[Dict[str, Any]], int, int, int]:
        """
        Navigates to search feed, locks onto div[role='feed'], scrolls incrementally (600px),
        and collects place URLs into an in-memory dictionary.
        Discards cards displaying a visible website button or matching existing DB footprints on the fly.
        Returns: (qualified_targets, cards_checked_count, filtered_website_count, already_in_db_count)
        """
        existing_urls = existing_urls or set()
        existing_names = existing_names or set()

        logger.info(f"[Pass 1] Navigating to Maps search: {maps_search_url}")
        if on_progress:
            on_progress("Stage 2: [Pass 1] Navigating to Maps Search", f"Opening coordinate search: {maps_search_url}")

        self.page.goto(maps_search_url, wait_until="domcontentloaded", timeout=25000)
        self._human_delay(1.5, 2.5)
        self._dismiss_consent_or_dialogs()

        feed_selector = 'div[role="feed"]'
        try:
            self.page.wait_for_selector(feed_selector, timeout=8000)
        except Exception:
            # Check if search directly resolved to a single place page
            if self.page.locator('h1.DUwDvf, h1').count() > 0:
                current_url = self.page.url
                if "/maps/place/" in current_url:
                    name = self.page.locator('h1').first.inner_text().strip()
                    clean_u = current_url.split("?")[0].strip()
                    norm_n = re.sub(r'[^\w\s]', '', name).strip().lower()
                    if clean_u in existing_urls or norm_n in existing_names:
                        logger.info(f"[Pass 1] Single result resolved to '{name}' which is already in DB. Skipping.")
                        return [], 1, 0, 1
                    return [{"url": current_url, "name": name, "has_website": False}], 1, 0, 0
            logger.warning("[Pass 1] Results feed not found.")
            return [], 0, 0, 0

        collected_targets: Dict[str, Dict[str, Any]] = {}
        stuck_counter = 0
        last_count = 0
        scroll_attempts = 0
        max_scroll_attempts = max(35, max_targets)
        cards_checked = 0
        filtered_website = 0
        already_in_db = 0

        while scroll_attempts < max_scroll_attempts:
            if cancellation_token and cancellation_token():
                logger.info("[Pass 1] Cancellation requested. Stopping feed harvest.")
                break

            scroll_attempts += 1

            # 1. Query visible listing cards currently attached in virtual DOM
            cards = self.page.locator('div[role="feed"] div.Nv2PK, div[role="feed"] div[role="article"]').all()

            for card in cards:
                if cancellation_token and cancellation_token():
                    break
                try:
                    link_el = card.locator('a[href*="/maps/place/"]').first
                    if link_el.count() == 0:
                        continue

                    raw_href = link_el.get_attribute("href")
                    if not raw_href or "/maps/place/" not in raw_href:
                        continue

                    # Canonicalize URL (keep path up to data parameters)
                    clean_url = raw_href.split("?")[0] if "?" in raw_href else raw_href

                    if clean_url not in collected_targets:
                        cards_checked += 1
                        # Fast Card-Level Gatekeeper: check website anchor on card
                        has_web = card.locator(
                            'a[data-value="Website"], button[data-value="Website"], '
                            'a[aria-label*="Website" i], a[data-tooltip*="Website" i]'
                        ).count() > 0

                        if has_web:
                            filtered_website += 1

                        # Fast check for business name from card
                        aria_label = card.get_attribute("aria-label") or ""
                        if not aria_label:
                            name_el = card.locator('.qBF1Pd, [role="heading"]').first
                            if name_el.count() > 0:
                                aria_label = name_el.inner_text().strip()

                        # Normalize name for instant DB footprint check
                        norm_name = re.sub(r'[^\w\s]', '', aria_label).strip().lower()

                        # Check if card is already known in DB footprints
                        is_in_db = False
                        if clean_url in existing_urls:
                            is_in_db = True
                        elif norm_name and norm_name in existing_names:
                            is_in_db = True

                        if is_in_db:
                            already_in_db += 1
                        elif has_web:
                            filtered_website += 1

                        collected_targets[clean_url] = {
                            "url": raw_href,  # Keep full canonical place URL
                            "name": aria_label,
                            "has_website": has_web,
                            "already_in_db": is_in_db
                        }

                        if on_progress:
                            status_label = "Skipped (Already in DB)" if is_in_db else ("Skipped (Has Website)" if has_web else "✔ New Candidate")
                            on_progress(
                                "Stage 2: [Pass 1] Harvesting place URLs",
                                f"{status_label}: {aria_label[:24]}",
                                {
                                    "cards_checked": 1,
                                    "filtered_website": 1 if (has_web and not is_in_db) else 0,
                                    "skipped_website": 1 if (has_web and not is_in_db) else 0,
                                    "already_in_db": 1 if is_in_db else 0
                                }
                            )
                except Exception:
                    continue

            # Check if we have gathered enough genuinely NEW non-website candidates
            new_qual_count = sum(
                1 for item in collected_targets.values()
                if not item["has_website"] and not item.get("already_in_db") and item.get("name")
            )
            already_count = sum(1 for item in collected_targets.values() if item.get("already_in_db"))

            if new_qual_count >= max_targets:
                logger.info(f"[Pass 1] Reached target candidate quota ({new_qual_count} new non-website items | {already_count} skipped from DB).")
                break

            # 2. Check if end of list is reached
            try:
                end_banner = self.page.locator('text="You\'ve reached the end of the list", p:has-text("You\'ve reached the end")')
                if end_banner.count() > 0 and end_banner.first.is_visible():
                    logger.info("[Pass 1] Reached end of listing feed.")
                    break
            except Exception:
                pass

            # 3. Scroll the specific div[role="feed"] element incrementally by 600px
            try:
                self.page.evaluate('''() => {
                    const feed = document.querySelector('div[role="feed"]');
                    if (feed) {
                        feed.scrollBy(0, 600);
                    }
                }''')
            except Exception:
                pass

            self._human_delay(1.2, 1.8)

            # Safety check: if count hasn't changed across 4 consecutive scrolls
            current_count = len(collected_targets)
            if current_count == last_count:
                stuck_counter += 1
                if stuck_counter >= 4:
                    logger.info(f"[Pass 1] Feed scroll reached steady state after {scroll_attempts} scrolls.")
                    break
            else:
                stuck_counter = 0
                last_count = current_count

        # Filter out listings that had website or were already present in DB
        qualified_targets = [
            item for item in collected_targets.values()
            if not item["has_website"] and not item.get("already_in_db") and item.get("name")
        ]
        logger.info(
            f"[Pass 1 Complete] Harvested {len(collected_targets)} total listings -> "
            f"{len(qualified_targets)} NEW qualified candidates | {already_in_db} bypassed (already in DB)."
        )
        return qualified_targets, cards_checked, filtered_website, already_in_db

    # =========================================================================
    # PASS 2: Detail Extractor (Direct URL Navigation - Zero Scroll/DOM Drift)
    # =========================================================================
    def extract_lead_details(
        self,
        target: Dict[str, Any],
        track: str,
        track_cfg: Dict[str, Any],
        pincode: int,
        district: str,
        state: str,
        lead_type_filter: str = "ALL",
        timeout: float = 10.0
    ) -> Optional[Dict[str, Any]]:
        """
        Directly navigates to the place URL, verifies absence of website button,
        and extracts exact phone, address, rating, review count, and category.
        Guarded by strict per-lead watchdog timeout.
        """
        start_time = time.time()
        self._last_pass2_skip_reason = None
        url = target.get("url")
        if not url:
            self._last_pass2_skip_reason = "no_phone"
            return None

        # Enforce strict per-lead timeouts on page
        self.page.set_default_timeout(7000)
        self.page.set_default_navigation_timeout(8000)

        # 1. Direct navigation to place URL with strict 8000ms timeout & /sorry/ guard
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=8000)
        except Exception as nav_err:
            logger.warning(f"[Pass 2] Navigation stalled or failed for {target.get('name')}: {nav_err}")
            self._last_pass2_skip_reason = "no_phone"
            self._reset_page()
            return None

        if "/sorry/" in (self.page.url or "").lower():
            logger.warning(f"[Pass 2] Hit Google /sorry/ gate on {target.get('name')}. Resetting page and skipping.")
            self._last_pass2_skip_reason = "no_phone"
            self._reset_page()
            return None

        if time.time() - start_time > timeout:
            raise PlaywrightTimeoutError(f"Watchdog exceeded {timeout}s navigating to {target.get('name')}")

        self._human_delay(0.3, 0.6)
        self._dismiss_consent_or_dialogs()

        # 2. Wait for main place heading
        try:
            self.page.wait_for_selector('h1', timeout=2500)
        except Exception:
            pass

        if time.time() - start_time > timeout:
            raise PlaywrightTimeoutError(f"Watchdog exceeded {timeout}s loading heading for {target.get('name')}")

        # 3. Final Gatekeeper: Discard if authority website button exists
        website_el = self.page.locator(
            'a[data-item-id="authority"], a[data-tooltip*="website" i], '
            '[aria-label*="Website:" i], a[aria-label*="website" i]'
        )
        if website_el.count() > 0:
            logger.debug(f"[Pass 2] Discarding {target['name']}: has website on detail page.")
            self._last_pass2_skip_reason = "website"
            return None

        # 4. Extract Business Name
        name = target.get("name", "")
        heading = self.page.locator('h1.DUwDvf, h1').first
        if heading.count() > 0:
            try:
                h_text = heading.inner_text(timeout=2000).strip()
                if h_text:
                    name = h_text
            except Exception:
                pass

        # 5. Extract Rating & Review Count
        rating = 0.0
        review_count = 0

        rating_el = self.page.locator('div.F7nice span[aria-hidden="true"], span.ceNzKf').first
        if rating_el.count() > 0:
            try:
                r_text = rating_el.inner_text(timeout=2000).strip()
                m = re.search(r'([\d.]+)', r_text)
                if m:
                    rating = float(m.group(1))
            except Exception:
                pass

        reviews_el = self.page.locator('div.F7nice span[aria-label*="reviews"], div.F7nice span:has-text("(")').first
        if reviews_el.count() > 0:
            try:
                rev_text = reviews_el.inner_text(timeout=2000)
                digits = re.sub(r'\D', '', rev_text)
                if digits:
                    review_count = int(digits)
            except Exception:
                pass

        # 6. 3-Tier Qualification Check (Keep ALL no-website leads unless explicitly narrowed)
        if lead_type_filter == "FRESH":
            if review_count > 5:
                self._last_pass2_skip_reason = "no_phone"
                return None
        elif lead_type_filter == "AUTHORITY":
            if review_count < 15 or rating < 4.2:
                self._last_pass2_skip_reason = "no_phone"
                return None
        elif lead_type_filter == "GROWING":
            if review_count <= 5 or (review_count >= 15 and rating >= 4.2):
                self._last_pass2_skip_reason = "no_phone"
                return None

        if time.time() - start_time > timeout:
            raise PlaywrightTimeoutError(f"Watchdog exceeded {timeout}s during qualification for {target.get('name')}")

        # 7. Extract Industry Category
        category = ""
        cat_el = self.page.locator('button.DkEaL, button[jsaction*="category"]').first
        if cat_el.count() > 0:
            try:
                category = cat_el.inner_text(timeout=2000).strip()
            except Exception:
                pass

        # 8. Extract Full Address
        address = ""
        addr_el = self.page.locator('button[data-item-id="address"], [aria-label^="Address:"]').first
        if addr_el.count() > 0:
            try:
                raw_addr = addr_el.inner_text(timeout=2000).replace("Address:", "")
                address = re.sub(r'[\ue000-\uf8ff\u200b-\u200f]', '', raw_addr).strip()
            except Exception:
                pass

        # 9. Extract Phone Number
        raw_phone = ""
        phone_el = self.page.locator('button[data-item-id^="phone:tel:"], button[data-item-id^="phone:"], [aria-label^="Phone:"]').first
        if phone_el.count() > 0:
            try:
                data_attr = phone_el.get_attribute("data-item-id") or ""
                if "phone:tel:" in data_attr:
                    raw_phone = data_attr.replace("phone:tel:", "").strip()
                else:
                    raw_phone = phone_el.inner_text(timeout=2000).replace("Phone:", "").strip()
                raw_phone = re.sub(r'[\ue000-\uf8ff\u200b-\u200f]', '', raw_phone).strip()
            except Exception:
                pass
        else:
            # Scan main container text for Indian phone pattern
            main_el = self.page.locator('div[role="main"]')
            if main_el.count() > 0:
                try:
                    pane_text = main_el.inner_text(timeout=2000)
                    phone_match = re.search(r'(?:(?:\+91|0)?\s*)?[6-9]\d{4}\s*\d{5}', pane_text)
                    if phone_match:
                        raw_phone = phone_match.group(0)
                except Exception:
                    pass

        # Sanitize Phone Details
        phone_data = sanitize_phone(raw_phone)
        has_valid_phone = bool(phone_data["mobile_clean"]) or len(re.sub(r'\D', '', phone_data["phone_raw"])) >= 8
        if not has_valid_phone:
            logger.debug(f"[Pass 2] Discarding {name}: no valid phone number found.")
            self._last_pass2_skip_reason = "no_phone"
            return None

        # Generate Sales Pitch Hook
        pitch_template = track_cfg.get("pitch_template", "High-rated local business in {district} with zero website.")
        pitch_angle = pitch_template.format(
            rating=rating,
            review_count=review_count,
            business_name=name,
            district=district,
            category=category or "business"
        )

        canonical_url = self.page.url

        return {
            "pincode": pincode,
            "district": district,
            "state": state,
            "business_name": name,
            "industry_category": category,
            "target_track": track,
            "phone_raw": phone_data["phone_raw"],
            "mobile_clean": phone_data["mobile_clean"],
            "is_mobile": phone_data["is_mobile"],
            "whatsapp_link": phone_data["whatsapp_link"],
            "email": "",
            "instagram_handle": "",
            "facebook_url": "",
            "full_address": address,
            "rating": rating,
            "review_count": review_count,
            "maps_url": canonical_url,
            "has_website": False,
            "pitch_angle": pitch_angle
        }

    # =========================================================================
    # High-Level Orchestrator: Combines Pass 1 & Pass 2
    # =========================================================================
    def crawl_task(
        self,
        maps_search_url: str,
        track: str,
        pincode: int,
        district: str,
        state: str,
        max_results_per_query: int = 10,
        lead_type_filter: str = "ALL",
        existing_urls: Optional[set] = None,
        existing_names: Optional[set] = None,
        on_progress=None,
        cancellation_token=None
    ) -> List[Dict[str, Any]]:
        """
        Executes the 2-Pass Decoupled extraction:
        1. Pass 1: Harvests URLs from feed via incremental scrolling with O(1) Pre-Pass DB deduplication.
        2. Pass 2: Visits ONLY 100% brand-new candidate URLs directly and extracts clean details
           with jitter delay and strict per-lead watchdog timeouts.
        """
        self.start()
        track_cfg = TRACKS.get(track, TRACKS["WEB_DEV"])
        qualified_leads: List[Dict[str, Any]] = []

        try:
            if cancellation_token and cancellation_token():
                return qualified_leads

            # Pass 1: URL & Metadata Harvester with instant DB footprint deduplication
            targets, cards_checked, filtered_website, already_in_db = self.harvest_business_urls(
                maps_search_url=maps_search_url,
                max_targets=max_results_per_query * 2,
                existing_urls=existing_urls,
                existing_names=existing_names,
                on_progress=on_progress,
                cancellation_token=cancellation_token
            )

            if not targets or (cancellation_token and cancellation_token()):
                logger.info(f"No qualifying targets found or cancelled for {maps_search_url}")
                return qualified_leads

            msg = f"[Pass 2 Starting] Extracting details for {len(targets)} targets (Quota: {max_results_per_query})..."
            logger.info(msg)
            if on_progress:
                on_progress("Stage 3: [Pass 2] Extracting details", msg)

            # Pass 2: Direct Page Extractor with clean page recycling
            self._reset_page()

            for idx, target in enumerate(targets, 1):
                if cancellation_token and cancellation_token():
                    logger.info("[Pass 2] Cancellation requested. Exiting.")
                    break

                if len(qualified_leads) >= max_results_per_query:
                    break

                # Recycle BrowserContext & Page every 10 leads to clear Service Worker / renderer memory
                if self._pass2_leads_processed > 0 and self._pass2_leads_processed % 10 == 0:
                    logger.info(f"[Pass 2] Recycling BrowserContext & Page after {self._pass2_leads_processed} leads...")
                    if on_progress:
                        on_progress(
                            "Stage 3: [Pass 2] Extracting details",
                            f"♻️ Recycling browser context after {self._pass2_leads_processed} leads..."
                        )
                    self._reset_context()

                self._pass2_leads_processed += 1

                target_name = target.get("name") or "Unknown Business"
                if on_progress:
                    on_progress(
                        "Stage 3: [Pass 2] Extracting details",
                        f"Extracting [{idx}/{len(targets)}]: {target_name}"
                    )

                try:
                    lead = self.extract_lead_details(
                        target=target,
                        track=track,
                        track_cfg=track_cfg,
                        pincode=pincode,
                        district=district,
                        state=state,
                        lead_type_filter=lead_type_filter,
                        timeout=10.0
                    )
                except (PlaywrightTimeoutError, TimeoutError, Exception) as e:
                    skip_msg = f"⚠️ Stalled or timed out on '{target_name}', skipping to next..."
                    logger.warning(f"{skip_msg} ({e})")
                    if on_progress:
                        on_progress("Stage 3: [Pass 2] Extracting details", skip_msg, {"skipped_no_phone": 1})
                    # Instantly recycle page so next item starts with fresh unpolluted renderer
                    self._reset_page()
                    continue

                if lead:
                    qualified_leads.append(lead)
                    logger.info(
                        f"  ✔ [Lead Extracted] {lead['business_name']} | "
                        f"Rating: {lead['rating']}★ ({lead['review_count']}) | "
                        f"Mobile: {lead['mobile_clean'] or 'Landline'}"
                    )
                    if on_progress:
                        on_progress(
                            "Stage 3: [Pass 2] Extracting details",
                            f"✔ Qualified: {lead['business_name']} | {lead['rating']}★ | Phone: {lead['mobile_clean'] or 'Landline'}"
                        )
                elif on_progress:
                    if self._last_pass2_skip_reason == "website":
                        on_progress(
                            "Stage 3: [Pass 2] Extracting details",
                            f"Skipped (Website): {target_name}",
                            {"skipped_website": 1, "filtered_website": 1}
                        )
                    else:
                        on_progress(
                            "Stage 3: [Pass 2] Extracting details",
                            f"Skipped (No Phone / Other): {target_name}",
                            {"skipped_no_phone": 1}
                        )

                # 1-second random jitter delay between Pass 2 direct navigations
                self._human_delay(0.8, 1.5)

        except Exception as e:
            logger.error(f"Error in crawl_task: {e}")

        return qualified_leads
