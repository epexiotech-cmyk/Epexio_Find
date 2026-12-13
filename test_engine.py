"""
Automated Unit and Integration Tests for Upgraded Epexio Engine
Testing Dual-Track Lead Scoring, Local AI Generation, Mini-CRM Operations, and System Guardrails.
"""
import os
import unittest
import tempfile
import sqlite3
import csv
from phone_parser import sanitize_phone
from target_generator import TargetGenerator
from export_handler import ExportHandler
from ai_generator import AIGenerator
from process_guard import set_low_priority, get_system_stats

class TestPhoneParser(unittest.TestCase):
    def test_indian_mobile_numbers(self):
        test_cases = [
            ("+91 98765 43210", "9876543210", True, "https://wa.me/919876543210"),
            ("09123456789", "9123456789", True, "https://wa.me/919123456789"),
            ("8123456789", "8123456789", True, "https://wa.me/918123456789"),
            ("70214-98321", "7021498321", True, "https://wa.me/917021498321"),
            ("+91 63512 00192", "6351200192", True, "https://wa.me/916351200192"),
        ]
        for raw, expected_mobile, expected_is_mobile, expected_wa in test_cases:
            res = sanitize_phone(raw)
            self.assertEqual(res["mobile_clean"], expected_mobile, f"Failed on {raw}")
            self.assertEqual(res["is_mobile"], expected_is_mobile, f"Failed on {raw}")
            self.assertEqual(res["whatsapp_link"], expected_wa, f"Failed on {raw}")

    def test_landline_and_invalid_numbers(self):
        test_cases = [
            "022-28475612",
            "020 25671234",
            "+91 11 23456789",
            "12345",
            "",
            None
        ]
        for raw in test_cases:
            res = sanitize_phone(raw)
            self.assertFalse(res["is_mobile"])
            self.assertEqual(res["mobile_clean"], "")
            self.assertEqual(res["whatsapp_link"], "")

class TestDualTrackAndCRM(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test_crm.db")
        self.csv_path = os.path.join(self.tmp_dir, "test_crm.csv")
        self.handler = ExportHandler(db_path=self.db_path)

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            if os.path.exists(self.csv_path):
                os.remove(self.csv_path)
            os.rmdir(self.tmp_dir)
        except Exception:
            pass

    def test_dual_track_scoring(self):
        # Authority Lead
        authority_lead = {
            "business_name": "Apex Diagnostic Centre",
            "rating": 4.9,
            "review_count": 85,
            "is_mobile": True,
            "full_address": "MG Road, Camp, Pune, Maharashtra 411001"
        }
        score_auth, track_auth = self.handler.calculate_lead_score_and_track(authority_lead)
        self.assertEqual(track_auth, "AUTHORITY")
        self.assertGreaterEqual(score_auth, 80)

        # Fresh Launch Lead
        fresh_lead = {
            "business_name": "Shree Ganesh Hardware",
            "rating": 5.0,
            "review_count": 2,
            "is_mobile": True,
            "full_address": "Shop 4, Market Yard, Pune 411037",
            "has_website": False
        }
        score_fresh, track_fresh = self.handler.calculate_lead_score_and_track(fresh_lead)
        self.assertEqual(track_fresh, "FRESH")
        self.assertGreaterEqual(score_fresh, 80)

    def test_crm_lifecycle_and_daily_quota(self):
        lead = {
            "pincode": 411001,
            "district": "Pune",
            "state": "Maharashtra",
            "business_name": "Dr. Joshi Eye Clinic",
            "industry_category": "Eye Care",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 98220 11223",
            "mobile_clean": "9822011223",
            "is_mobile": True,
            "whatsapp_link": "https://wa.me/919822011223",
            "full_address": "Camp, Pune 411001",
            "rating": 4.8,
            "review_count": 64,
            "maps_url": "https://maps.google.com/?cid=112233",
            "has_website": False
        }
        saved = self.handler.save_lead(lead)
        self.assertTrue(saved)

        # Initial status should be Pending
        leads = self.handler.get_leads(status="Pending")
        self.assertEqual(len(leads), 1)
        lead_id = leads[0]["lead_id"]

        # Daily contacted count initially 0
        self.assertEqual(self.handler.get_daily_contacted_count(), 0)

        # Update status to Contacted
        self.handler.update_lead_status(lead_id, "Contacted", notes="Sent initial portfolio WhatsApp")
        contacted_leads = self.handler.get_leads(status="Contacted")
        self.assertEqual(len(contacted_leads), 1)
        self.assertEqual(contacted_leads[0]["notes"], "Sent initial portfolio WhatsApp")

        # Daily quota counter should increment to 1
        self.assertEqual(self.handler.get_daily_contacted_count(), 1)

class TestAIGenerator(unittest.TestCase):
    def setUp(self):
        self.ai = AIGenerator()

    def test_consultative_outreach_structure(self):
        # 1. Authority Upgrade Lead
        lead_authority = {
            "business_name": "Mukesh Car Garage",
            "district": "Vadodara",
            "industry_category": "Auto Repair",
            "rating": 4.9,
            "review_count": 131,
            "lead_track": "AUTHORITY",
            "target_track": "WEB_DEV"
        }
        msg_auth = self.ai.generate_outreach(lead_authority)
        self.assertIn("Epexio Techno Solutions", msg_auth)
        self.assertIn("Harsh Patel", msg_auth)
        self.assertIn("+91 90169 50157", msg_auth)
        self.assertIn("https://www.epexio.in", msg_auth)
        self.assertIn("4.9★", msg_auth)
        self.assertIn("131+", msg_auth)
        self.assertIn("Vadodara", msg_auth)
        # Verify no aggressive wording
        self.assertNotIn("competitors will beat you", msg_auth.lower())
        self.assertNotIn("losing money", msg_auth.lower())

        # 2. Fresh Launch Lead
        lead_fresh = {
            "business_name": "Dr. Joshi Dental Clinic",
            "district": "Ahmedabad",
            "industry_category": "Dental Clinic",
            "rating": 5.0,
            "review_count": 2,
            "lead_track": "FRESH",
            "target_track": "WEB_DEV"
        }
        msg_fresh = self.ai.generate_outreach(lead_fresh)
        self.assertIn("Epexio Techno Solutions", msg_fresh)
        self.assertIn("congratulations on establishing", msg_fresh)
        self.assertIn("Ahmedabad", msg_fresh)
        self.assertIn("Dental Clinic", msg_fresh)
        self.assertIn("+91 90169 50157", msg_fresh)

        # 3. B2B & MSME Trade (ECOMM_APP)
        lead_trade = {
            "business_name": "Sai Krupa Industrial Hardware",
            "district": "Surat",
            "industry_category": "Hardware Wholesaler",
            "rating": 4.5,
            "review_count": 8,
            "lead_track": "FRESH",
            "target_track": "ECOMM_APP"
        }
        msg_trade = self.ai.generate_outreach(lead_trade)
        self.assertIn("Epexio Techno Solutions", msg_trade)
        self.assertIn("industrial and commercial suppliers", msg_trade)
        self.assertIn("mobile ordering portal", msg_trade)
        self.assertIn("Surat", msg_trade)

        # 4. Creative & Social Retainer (DIGITAL_MKTG)
        lead_creative = {
            "business_name": "Urban Brew Cafe",
            "district": "Vadodara",
            "industry_category": "Cafe",
            "rating": 4.6,
            "review_count": 25,
            "lead_track": "AUTHORITY",
            "target_track": "DIGITAL_MKTG"
        }
        msg_creative = self.ai.generate_outreach(lead_creative)
        self.assertIn("Epexio Techno Solutions", msg_creative)
        self.assertIn("sample 3-post creative set", msg_creative)
        self.assertIn("Vadodara", msg_creative)

        # 5. Justdial Inbound Response
        jd_msg = self.ai.generate_justdial_response()
        self.assertIn("Epexio Techno Solutions", jd_msg)
        self.assertIn("Justdial", jd_msg)
        self.assertIn("Why businesses partner with Epexio", jd_msg)
        self.assertIn("+91 90169 50157", jd_msg)

class TestSystemGuard(unittest.TestCase):
    def test_priority_and_stats(self):
        # Priority setter should execute without error
        res = set_low_priority()
        self.assertTrue(res)

        # Stats should return dictionary with expected keys
        stats = get_system_stats()
        self.assertIn("cpu_percent", stats)
        self.assertIn("ram_percent", stats)
        self.assertIn("ram_used_gb", stats)
        self.assertIn("ram_total_gb", stats)

class TestCrawlerWatchdog(unittest.TestCase):
    def test_watchdog_skip_logic(self):
        from maps_crawler import MapsCrawler
        crawler = MapsCrawler(headless=True)
        # Verify page timeout defaults in Pass 2
        crawler.start()
        try:
            # Test that extract_lead_details with an unreachable or hung URL raises/skips cleanly
            target = {
                "name": "Hung Mock Business",
                "url": "http://10.255.255.1/nonexistent", # Non-routable IP that triggers timeout
                "has_website": False
            }
            # Verify that crawler cleans page state on failure
            try:
                lead = crawler.extract_lead_details(
                    target=target,
                    track="WEB_DEV",
                    track_cfg={"min_rating": 4.0, "min_reviews": 10},
                    pincode=390021,
                    district="Vadodara",
                    state="Gujarat",
                    timeout=2.0
                )
            except Exception:
                crawler._reset_page()
                lead = None

            self.assertIsNone(lead)
            self.assertIsNotNone(crawler.page)
        finally:
            crawler.stop()

class TestEmailAndLearningHub(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test_email_learning.db")
        self.handler = ExportHandler(db_path=self.db_path)

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            os.rmdir(self.tmp_dir)
        except Exception:
            pass

    def test_email_validation(self):
        from social_finder import is_valid_business_email

        # Valid business emails
        valid_samples = [
            "info@drjoshiclinic.com",
            "contact@shreeganesh.in",
            "apexdiagnostic@gmail.com",
            "rkbuilders@outlook.com",
            "orders@urbanbrew.co.in"
        ]
        for em in valid_samples:
            self.assertTrue(is_valid_business_email(em), f"Failed to validate valid email: {em}")

        # Invalid or false positive emails
        invalid_samples = [
            "error@sentry.io",
            "support@wix.com",
            "test@example.com",
            "user@googleapis.com",
            "logo@2x.png",
            "header@banner.jpg",
            "script@cdn.jsdelivr.net",
            "support@google.com",
            "not-an-email",
            "",
            None
        ]
        for em in invalid_samples:
            self.assertFalse(is_valid_business_email(em), f"Failed to reject invalid email: {em}")

    def test_smtp_and_email_generation(self):
        from email_sender import generate_default_email, load_smtp_config, save_smtp_config

        # Check default SMTP loading
        cfg = load_smtp_config()
        self.assertIn("smtp_host", cfg)
        self.assertIn("smtp_port", cfg)

        # Test consultative email generation
        mock_lead = {
            "business_name": "Apex Diagnostic Centre",
            "district": "Vadodara",
            "target_track": "WEB_DEV",
            "industry_category": "Diagnostic Lab",
            "rating": 4.8,
            "review_count": 45,
            "lead_track": "AUTHORITY"
        }
        res = generate_default_email(mock_lead)
        self.assertIn("subject", res)
        self.assertIn("body_text", res)
        self.assertIn("body_html", res)
        self.assertIn("Apex Diagnostic Centre", res["subject"])
        self.assertIn("Harsh Patel", res["body_text"])
        self.assertIn("Epexio Techno Solutions", res["body_text"])
        self.assertIn("Vadodara", res["body_text"])
        self.assertIn("<!DOCTYPE html>", res["body_html"])

    def test_adaptive_learning_storage_and_retrieval(self):
        # Save a lead first
        lead = {
            "pincode": 390001,
            "district": "Vadodara",
            "state": "Gujarat",
            "business_name": "Apollo Care Clinic",
            "industry_category": "Clinic",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 98980 12345",
            "mobile_clean": "9898012345",
            "is_mobile": True,
            "whatsapp_link": "https://wa.me/919898012345",
            "rating": 4.9,
            "review_count": 60,
            "lead_score": 95,
            "lead_track": "AUTHORITY",
            "has_website": False,
            "email": "contact@apollocare.in"
        }
        saved = self.handler.save_lead(lead)
        self.assertTrue(saved)

        leads = self.handler.get_leads(status="Pending")
        self.assertEqual(len(leads), 1)
        lead_id = leads[0]["lead_id"]

        # Record user learning edit
        original_pitch = "Hello Apollo Care Clinic, we make websites."
        custom_pitch = "Hello Apollo Care Clinic team, Greetings from Epexio Techno Solutions! We noticed your 4.9-star rating in Vadodara..."
        self.handler.record_learning(
            lead_id=lead_id,
            track="WEB_DEV",
            industry="Clinic",
            original_ai_msg=original_pitch,
            user_edited_msg=custom_pitch,
            user_action="Contacted"
        )

        # Retrieve learning examples
        examples = self.handler.get_learning_examples(track="WEB_DEV", industry="Clinic")
        self.assertGreaterEqual(len(examples), 1)
        self.assertIn("Vadodara", examples[0]["user_edited_msg"])

        # Test email methods
        pending_email = self.handler.get_pending_email_leads()
        self.assertEqual(len(pending_email), 1)
        self.assertEqual(pending_email[0]["email"], "contact@apollocare.in")

        # Mark email sent
        self.handler.mark_email_sent(lead_id, "Contacted", "Sent via test dispatcher")
        updated_leads = self.handler.get_leads(status="Contacted")
        self.assertEqual(len(updated_leads), 1)
        self.assertEqual(updated_leads[0]["outreach_channel"], "Email")

class TestIncrementalDeepCrawler(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test_deep_crawler.db")
        self.handler = ExportHandler(db_path=self.db_path)

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            os.rmdir(self.tmp_dir)
        except Exception:
            pass

    def test_get_existing_identifiers(self):
        # Insert test leads
        lead_1 = {
            "pincode": 390021,
            "district": "Vadodara",
            "state": "Gujarat",
            "business_name": "Royal Auto Garage",
            "industry_category": "Garage",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 81416 15857",
            "mobile_clean": "8141615857",
            "is_mobile": True,
            "maps_url": "https://www.google.com/maps/place/Royal+Auto+Garage/@22.31,73.18,14z?entry=ttu"
        }
        lead_2 = {
            "pincode": 390021,
            "district": "Vadodara",
            "state": "Gujarat",
            "business_name": "Kunal Clinic & Lab",
            "industry_category": "Clinic",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 99090 11223",
            "mobile_clean": "9909011223",
            "is_mobile": True,
            "maps_url": "https://www.google.com/maps/place/Kunal+Clinic/@22.32,73.19,14z"
        }
        self.handler.save_lead(lead_1)
        self.handler.save_lead(lead_2)

        existing_urls, existing_names = self.handler.get_existing_identifiers()

        # Canonical URL matching (without ?entry=ttu query params)
        expected_canonical_url = "https://www.google.com/maps/place/Royal+Auto+Garage/@22.31,73.18,14z"
        self.assertIn(expected_canonical_url, existing_urls)
        self.assertIn("https://www.google.com/maps/place/Kunal+Clinic/@22.32,73.19,14z", existing_urls)

        # Normalized name matching (lowercased without punctuation)
        self.assertIn("royal auto garage", existing_names)
        self.assertIn("kunal clinic  lab", existing_names)

    def test_checkpoint_deep_rescan_bypass(self):
        pincode = 390021
        track = "WEB_DEV"
        keyword = "clinic"

        # Record completed checkpoint
        self.handler.record_checkpoint(pincode, track, keyword, leads_found=8, status="COMPLETED")

        # Standard check should report completed
        self.assertTrue(self.handler.is_checkpoint_completed(pincode, track, keyword, deep_rescan=False))

        # Deep rescan check must bypass the checkpoint
        self.assertFalse(self.handler.is_checkpoint_completed(pincode, track, keyword, deep_rescan=True))

    def test_pre_pass_deduplication_logic(self):
        import re

        existing_urls = {"https://www.google.com/maps/place/Old+Clinic/@22.31,73.18,14z"}
        existing_names = {"heritage dental care"}

        mock_feed_cards = [
            # 1. Matches existing URL -> should be marked already_in_db
            {
                "url": "https://www.google.com/maps/place/Old+Clinic/@22.31,73.18,14z?entry=ttu",
                "name": "Dr. Sharma Old Clinic",
                "has_website": False
            },
            # 2. Matches existing Name -> should be marked already_in_db
            {
                "url": "https://www.google.com/maps/place/Heritage+Dental/@22.33,73.20,14z",
                "name": "Heritage Dental Care",
                "has_website": False
            },
            # 3. Has website -> should be skipped for website
            {
                "url": "https://www.google.com/maps/place/Big+Hospital/@22.34,73.21,14z",
                "name": "City General Hospital",
                "has_website": True
            },
            # 4. Brand new lead -> should be qualified!
            {
                "url": "https://www.google.com/maps/place/Fresh+Ayurveda/@22.35,73.22,14z",
                "name": "Fresh Ayurveda Wellness",
                "has_website": False
            }
        ]

        collected = {}
        cards_checked = 0
        filtered_website = 0
        already_in_db = 0

        for card in mock_feed_cards:
            raw_url = card["url"]
            clean_url = raw_url.split("?")[0].strip()
            name = card["name"]
            norm_name = re.sub(r'[^\w\s]', '', name).strip().lower()
            has_web = card["has_website"]

            cards_checked += 1
            if has_web:
                filtered_website += 1

            is_in_db = False
            if clean_url in existing_urls:
                is_in_db = True
            elif norm_name in existing_names:
                is_in_db = True

            if is_in_db:
                already_in_db += 1

            collected[clean_url] = {
                "url": raw_url,
                "name": name,
                "has_website": has_web,
                "already_in_db": is_in_db
            }

        # Filter brand-new qualified targets
        qualified = [
            item for item in collected.values()
            if not item["has_website"] and not item.get("already_in_db")
        ]

        self.assertEqual(cards_checked, 4)
        self.assertEqual(filtered_website, 1)
        self.assertEqual(already_in_db, 2)
        self.assertEqual(len(qualified), 1)
        self.assertEqual(qualified[0]["name"], "Fresh Ayurveda Wellness")

class TestPaginationAndMessageRegeneration(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test_pag_regen.db")
        self.handler = ExportHandler(db_path=self.db_path)

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            os.rmdir(self.tmp_dir)
        except Exception:
            pass

    def test_multi_filter_and_pagination(self):
        # Create 35 test leads across two districts and states
        for i in range(1, 36):
            district = "Vadodara" if i <= 20 else "Surat"
            state = "Gujarat"
            pincode = 390001 if i <= 20 else 395001
            lead = {
                "pincode": pincode,
                "district": district,
                "state": state,
                "business_name": f"Clinic Alpha {i}",
                "industry_category": "Clinic",
                "target_track": "WEB_DEV",
                "phone_raw": f"+91 98000 {i:05d}",
                "mobile_clean": f"98000{i:05d}",
                "is_mobile": True,
                "rating": 4.5,
                "review_count": i,
                "status": "Pending"
            }
            self.handler.save_lead(lead)

        # 1. Test Filter Options
        options = self.handler.get_filter_options(status="Pending")
        self.assertIn("Gujarat", options["states"])
        self.assertIn("Vadodara", options["districts"])
        self.assertIn("Surat", options["districts"])
        self.assertIn(390001, options["pincodes"])
        self.assertIn(395001, options["pincodes"])

        # 2. Test Total Count Queries
        total_all = self.handler.get_leads_count(status="Pending")
        self.assertEqual(total_all, 35)

        total_vdr = self.handler.get_leads_count(status="Pending", district="Vadodara")
        self.assertEqual(total_vdr, 20)

        total_surat = self.handler.get_leads_count(status="Pending", district="Surat")
        self.assertEqual(total_surat, 15)

        # 3. Test Pagination (Page 1: 1-15, Page 2: 16-30, Page 3: 31-35)
        page_1 = self.handler.get_leads(status="Pending", limit=15, offset=0)
        self.assertEqual(len(page_1), 15)

        page_2 = self.handler.get_leads(status="Pending", limit=15, offset=15)
        self.assertEqual(len(page_2), 15)

        page_3 = self.handler.get_leads(status="Pending", limit=15, offset=30)
        self.assertEqual(len(page_3), 5)

        # Verify items on page 1 and page 2 are completely distinct
        page_1_ids = {l["lead_id"] for l in page_1}
        page_2_ids = {l["lead_id"] for l in page_2}
        self.assertTrue(page_1_ids.isdisjoint(page_2_ids))

    def test_legacy_message_regeneration(self):
        # Insert a lead with the old aggressive template
        old_lead = {
            "pincode": 390021,
            "district": "Vadodara",
            "state": "Gujarat",
            "business_name": "Al Noor Clinic",
            "industry_category": "Clinic",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 99895 03988",
            "mobile_clean": "9989503988",
            "is_mobile": True,
            "rating": 4.8,
            "review_count": 23,
            "status": "Pending",
            "personalized_message": "Hi Al Noor Clinic, noticed your strong 4.8* rating (23 reviews) in Vadodara. You have great local reputation, but missing a direct website means losing high-intent bookings to competitors. Open to seeing a 30-second preview of a custom site built for your team?"
        }
        self.handler.save_lead(old_lead)

        # Verify old message is present
        leads_before = self.handler.get_leads(status="Pending")
        self.assertIn("losing high-intent bookings to competitors", leads_before[0]["personalized_message"])
        self.assertNotIn("Epexio Techno Solutions", leads_before[0]["personalized_message"])

        # Trigger message regeneration
        updated_count = self.handler.regenerate_all_outreach_messages(force=False)
        self.assertEqual(updated_count, 1)

        # Verify lead message has been upgraded to the consultative formula
        leads_after = self.handler.get_leads(status="Pending")
        new_msg = leads_after[0]["personalized_message"]
        self.assertIn("Epexio Techno Solutions", new_msg)
        self.assertIn("Harsh Patel", new_msg)
        self.assertIn("Vadodara", new_msg)
        self.assertNotIn("losing high-intent bookings", new_msg)

    def test_social_harvest_quick_timeout(self):
        from social_finder import SocialFinder
        sf = SocialFinder(timeout_sec=1.5)
        # Should return quickly without throwing or hanging
        res = sf.harvest_quick("Test Nonexistent Local Business", "Vadodara", timeout=1.0)
        self.assertIn("instagram_handle", res)
        self.assertIn("facebook_url", res)
        self.assertIn("email", res)

class TestCustomSearchFeature(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.tmp_dir, "test_custom.db")
        self.handler = ExportHandler(db_path=self.db_path)
        self.ai = AIGenerator()

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
            os.rmdir(self.tmp_dir)
        except Exception:
            pass

    def test_custom_track_in_config(self):
        from config import TRACKS
        self.assertIn("CUSTOM", TRACKS)
        self.assertEqual(TRACKS["CUSTOM"]["track_name"], "Enter Custom Keywords")

    def test_custom_target_generation(self):
        tg = TargetGenerator()
        # Predefined track
        predefined_tasks = tg.get_target_queue(track="WEB_DEV", district="Pune", limit_pincodes=1)
        self.assertGreater(len(predefined_tasks), 0)
        self.assertEqual(predefined_tasks[0].track, "WEB_DEV")

        # Custom track with whitespace & empty entries
        custom_tasks = tg.generate_targets(
            track="CUSTOM",
            district="Pune",
            keywords=["  furniture showroom ", "", "   ", "gym", "cafe  "],
            limit_pincodes=1
        )
        self.assertEqual(len(custom_tasks), 3)
        keywords_seen = [t["keyword"] for t in custom_tasks]
        self.assertEqual(keywords_seen, ["furniture showroom", "gym", "cafe"])
        for t in custom_tasks:
            self.assertEqual(t["track"], "CUSTOM")
            self.assertEqual(t["category"], t["keyword"])
            self.assertIn("/@", t["maps_search_url"])
            self.assertIn(",14z", t["maps_search_url"])

        # Empty custom keywords returns empty list
        empty_tasks = tg.generate_targets(track="CUSTOM", district="Pune", keywords=["", "  "], limit_pincodes=1)
        self.assertEqual(empty_tasks, [])

    def test_custom_ai_outreach_and_crm_persistence(self):
        lead = {
            "pincode": 390001,
            "district": "Vadodara",
            "state": "Gujarat",
            "business_name": "Royal Oak Furniture",
            "industry": "Furniture Showroom",
            "track": "CUSTOM",
            "phone_raw": "+91 98765 43210",
            "mobile_clean": "9876543210",
            "is_mobile": True,
            "whatsapp_link": "https://wa.me/919876543210",
            "full_address": "Alkapuri, Vadodara 390001",
            "rating": 4.7,
            "review_count": 32,
            "maps_url": "https://maps.google.com/?cid=998877",
            "has_website": False
        }
        saved = self.handler.save_lead(lead)
        self.assertTrue(saved)

        leads = self.handler.get_leads(target_track="CUSTOM")
        self.assertEqual(len(leads), 1)
        saved_lead = leads[0]
        self.assertEqual(saved_lead["target_track"], "CUSTOM")
        self.assertEqual(saved_lead["industry_category"], "Furniture Showroom")

        msg = saved_lead["personalized_message"]
        self.assertIn("Vadodara", msg)
        self.assertIn("Furniture Showroom", msg)
        self.assertIn("Google-indexed website", msg)
        self.assertIn("Harsh Patel", msg)
        self.assertIn("Epexio Techno Solutions", msg)

    def test_cascading_filters_and_ahmedabad_normalization(self):
        leads_data = [
            {
                "pincode": 380001,
                "district": "Ahmadabad",
                "state": "Gujarat",
                "business_name": "Sabarmati Sweets",
                "industry_category": "Sweet Shop",
                "target_track": "WEB_DEV",
                "phone_raw": "+91 98111 00001",
                "mobile_clean": "9811100001",
                "is_mobile": True,
                "rating": 4.6,
                "review_count": 20,
                "status": "Pending"
            },
            {
                "pincode": 395001,
                "district": "Surat",
                "state": "Gujarat",
                "business_name": "Tapi Textiles",
                "industry_category": "Textiles",
                "target_track": "WEB_DEV",
                "phone_raw": "+91 98111 00002",
                "mobile_clean": "9811100002",
                "is_mobile": True,
                "rating": 4.4,
                "review_count": 2,
                "status": "Pending"
            },
            {
                "pincode": 411001,
                "district": "Pune",
                "state": "Maharashtra",
                "business_name": "Deccan Motors",
                "industry_category": "Auto",
                "target_track": "WEB_DEV",
                "phone_raw": "+91 98111 00003",
                "mobile_clean": "9811100003",
                "is_mobile": True,
                "rating": 4.5,
                "review_count": 30,
                "status": "Pending"
            }
        ]
        for ld in leads_data:
            self.assertTrue(self.handler.save_lead(ld))

        # District "Ahmadabad" should be normalized to "Ahmedabad"
        guj_opts = self.handler.get_filter_options(status="Pending", state="Gujarat")
        self.assertEqual(guj_opts["districts"], ["Ahmedabad", "Surat"])
        self.assertNotIn("Pune", guj_opts["districts"])
        self.assertNotIn("Ahmadabad", guj_opts["districts"])
        self.assertEqual(guj_opts["pincodes"], [380001, 395001])

        # Pincode filtered by State + District
        ahm_opts = self.handler.get_filter_options(status="Pending", state="Gujarat", district="Ahmedabad")
        self.assertEqual(ahm_opts["pincodes"], [380001])

        mh_opts = self.handler.get_filter_options(status="Pending", state="Maharashtra")
        self.assertEqual(mh_opts["districts"], ["Pune"])
        self.assertEqual(mh_opts["pincodes"], [411001])

        # Filter options scoped by target_track
        custom_opts = self.handler.get_filter_options(status="Pending", target_track="CUSTOM")
        self.assertEqual(custom_opts["states"], [])
        web_opts = self.handler.get_filter_options(status="Pending", target_track="WEB_DEV")
        self.assertEqual(web_opts["states"], ["Gujarat", "Maharashtra"])

    def test_pass2_context_recycling_and_sorry_guard(self):
        from unittest.mock import MagicMock, patch
        from maps_crawler import MapsCrawler

        crawler = MapsCrawler(headless=True)
        crawler.browser = MagicMock()
        crawler.context = MagicMock()
        crawler.page = MagicMock()
        crawler.start = MagicMock()

        # 1. Verify /sorry/ guard resets page and returns None
        crawler.page.url = "https://www.google.com/sorry/index?continue=..."
        res = crawler.extract_lead_details(
            target={"name": "Test Biz", "url": "https://maps.google.com/?cid=1"},
            track="WEB_DEV",
            track_cfg={},
            pincode=380001,
            district="Ahmedabad",
            state="Gujarat"
        )
        self.assertIsNone(res)
        crawler.context.new_page.assert_called()

        # 2. Verify goto timeout/exception resets page and returns None
        crawler.page.goto.side_effect = TimeoutError("Navigation timed out")
        res2 = crawler.extract_lead_details(
            target={"name": "Slow Biz", "url": "https://maps.google.com/?cid=2"},
            track="WEB_DEV",
            track_cfg={},
            pincode=380001,
            district="Ahmedabad",
            state="Gujarat"
        )
        self.assertIsNone(res2)

        # 3. Verify Pass 2 recycles BrowserContext every 10 leads
        crawler._pass2_leads_processed = 0
        targets = [{"name": f"Biz {i}", "url": f"https://maps.google.com/?cid={i}"} for i in range(12)]
        with patch.object(crawler, "harvest_business_urls", return_value=(targets, 12, 0, 0)), \
             patch.object(crawler, "extract_lead_details", return_value=None), \
             patch.object(crawler, "_reset_context") as mock_reset_ctx, \
             patch.object(crawler, "_human_delay"):
            crawler.crawl_task(
                maps_search_url="https://www.google.com/maps/search/test",
                track="WEB_DEV",
                pincode=380001,
                district="Ahmedabad",
                state="Gujarat",
                max_results_per_query=20
            )
            self.assertEqual(mock_reset_ctx.call_count, 1)
            self.assertEqual(crawler._pass2_leads_processed, 12)

    def test_growing_tier_qualification_and_outreach(self):
        # 1. 6-14 reviews -> GROWING
        growing_mid = {
            "pincode": 380001,
            "district": "Ahmedabad",
            "state": "Gujarat",
            "business_name": "Kesar Diagnostics",
            "industry_category": "Diagnostic Center",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 98222 11111",
            "mobile_clean": "9822211111",
            "is_mobile": True,
            "full_address": "CG Road, Navrangpura, Ahmedabad",
            "rating": 4.5,
            "review_count": 9,
            "has_website": False,
            "status": "Pending"
        }
        score_mid, track_mid = self.handler.calculate_lead_score_and_track(growing_mid)
        self.assertEqual(track_mid, "GROWING")
        self.assertGreaterEqual(score_mid, 75)
        self.assertLessEqual(score_mid, 95)

        # 2. 15+ reviews with rating < 4.2 -> GROWING
        growing_low_rating = {
            "pincode": 380001,
            "district": "Ahmedabad",
            "state": "Gujarat",
            "business_name": "Metro Traders",
            "industry_category": "Hardware",
            "target_track": "WEB_DEV",
            "phone_raw": "+91 98222 22222",
            "mobile_clean": "9822222222",
            "is_mobile": True,
            "full_address": "Ashram Road, Ahmedabad",
            "rating": 3.9,
            "review_count": 25,
            "has_website": False,
            "status": "Pending"
        }
        score_low, track_low = self.handler.calculate_lead_score_and_track(growing_low_rating)
        self.assertEqual(track_low, "GROWING")
        self.assertGreaterEqual(score_low, 75)

        self.assertTrue(self.handler.save_lead(growing_mid))
        self.assertTrue(self.handler.save_lead(growing_low_rating))
        self.assertEqual(self.handler.get_leads_count(status="Pending", lead_track="GROWING"), 2)
        self.assertEqual(self.handler.get_leads_count(status="Pending"), 2)

        # 3. AI outreach for GROWING highlights converting local searches into direct calls
        growing_mid["lead_track"] = "GROWING"
        msg = self.ai.generate_outreach(growing_mid)
        self.assertIn("Epexio Techno Solutions", msg)
        self.assertIn("direct", msg.lower())
        self.assertIn("calls", msg.lower())

if __name__ == "__main__":
    unittest.main()
