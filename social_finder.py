"""
Module 4: OSINT Social & Deep Email Harvester (social_finder.py)
Performs targeted secondary OSINT search for verified business leads
to harvest public Instagram handles, Facebook pages, and validated email addresses.
Includes deep multi-pass email harvesting and strict false-positive filtering.
"""
import re
import urllib.parse
from typing import Dict, Any, Optional, List
import requests
import random
from config import USER_AGENTS

# False positive domains, prefixes and faux-asset exclusions
EXCLUDED_EMAIL_DOMAINS = {
    "sentry.io", "wix.com", "wixpress.com", "example.com", "googleapis.com",
    "google.com", "duckduckgo.com", "bing.com", "github.com", "cloudflare.com",
    "gravatar.com", "schema.org", "wordpress.org", "wordpress.com", "facebook.com",
    "instagram.com", "twitter.com", "linkedin.com", "mysite.com", "domain.com",
    "yourdomain.com", "email.com", "bootstrap.com", "fontawesome.com", "jsdelivr.net"
}

EXCLUDED_EMAIL_PREFIXES = {
    "support@google.com", "info@example.com", "admin@example.com", "contact@example.com",
    "noreply", "no-reply", "mailer-daemon", "donotreply", "privacy@", "abuse@",
    "security@", "postmaster@", "hostmaster@", "webmaster@"
}

EXCLUDED_ASSET_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".bmp", ".ico",
    ".css", ".js", ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".pdf"
)

EMAIL_REGEX = re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+')

class SocialFinder:
    def __init__(self, timeout_sec: float = 2.5):
        self.timeout = timeout_sec
        self.session = requests.Session()

    def _get_headers(self) -> Dict[str, str]:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
            "DNT": "1"
        }

    def harvest_quick(self, business_name: str, district: str, timeout: float = 1.5) -> Dict[str, str]:
        """
        Fast, non-blocking single-pass lookup for live crawler loop.
        Guaranteed to return in <= timeout seconds to prevent crawler thread stalling.
        """
        result = {"instagram_handle": "", "facebook_url": "", "email": ""}
        if not business_name:
            return result

        clean_name = re.sub(r'[^\w\s]', ' ', business_name).strip()
        query = f'"{clean_name}" "{district}" contact email'
        url = f"https://lite.duckduckgo.com/lite/?q={urllib.parse.quote(query)}"

        try:
            resp = self.session.get(url, headers=self._get_headers(), timeout=timeout)
            if resp.status_code == 200 and resp.text:
                # 1. Instagram
                im = re.findall(r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9._]{2,30})/?', resp.text)
                for h in im:
                    if h.lower() not in {"p", "reels", "explore", "stories", "accounts", "direct", "tv"}:
                        result["instagram_handle"] = f"https://www.instagram.com/{h}"
                        break
                # 2. Facebook
                fm = re.findall(r'https?://(?:www\.)?facebook\.com/([a-zA-Z0-9.\-_]{3,50})/?', resp.text)
                for fb in fm:
                    if fb.lower() not in {"sharer", "share", "login", "pages", "groups", "watch", "events"}:
                        result["facebook_url"] = f"https://www.facebook.com/{fb}"
                        break
                # 3. Email
                emails = EMAIL_REGEX.findall(resp.text)
                for em in emails:
                    if self.is_valid_business_email(em):
                        result["email"] = em
                        break
        except Exception:
            pass

        return result

    @staticmethod
    def is_valid_business_email(email: str) -> bool:
        """Validates email format and rejects false positives from libraries, CDNs, and assets."""
        if not email or "@" not in email:
            return False
        email_clean = email.lower().strip()

        # Reject if matches asset extension pattern (e.g. logo.png@2x, icon.svg@domain)
        if any(email_clean.endswith(ext) for ext in EXCLUDED_ASSET_EXTENSIONS):
            return False

        parts = email_clean.split("@")
        if len(parts) != 2:
            return False
        user_part, domain_part = parts[0], parts[1]

        # Domain checks
        if domain_part in EXCLUDED_EMAIL_DOMAINS or any(domain_part.endswith("." + d) for d in EXCLUDED_EMAIL_DOMAINS):
            return False

        # Specific prefix checks
        if any(email_clean.startswith(prefix) for prefix in EXCLUDED_EMAIL_PREFIXES):
            return False

        # TLD check
        tld = domain_part.split(".")[-1]
        if len(tld) < 2 or len(tld) > 12:
            return False

        return True

    def harvest_deep_email(self, business_name: str, district: str) -> str:
        """
        Executes targeted Google/DuckDuckGo email search for businesses without websites.
        Query pattern: "{business_name}" "{district}" ("@gmail.com" OR "@yahoo.com" OR "@outlook.com" OR "contact" OR "email")
        """
        if not business_name:
            return ""

        clean_name = re.sub(r'[^\w\s]', ' ', business_name).strip()
        queries = [
            f'"{clean_name}" "{district}" ("@gmail.com" OR "@yahoo.com" OR "@outlook.com" OR "contact" OR "email")',
            f'"{clean_name}" "{district}" email'
        ]

        for query in queries:
            search_urls = [
                f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}",
                f"https://lite.duckduckgo.com/lite/?q={urllib.parse.quote(query)}"
            ]

            for url in search_urls:
                try:
                    resp = self.session.get(url, headers=self._get_headers(), timeout=self.timeout)
                    if resp.status_code == 200 and resp.text:
                        emails = EMAIL_REGEX.findall(resp.text)
                        valid_emails = [e for e in emails if self.is_valid_business_email(e)]
                        if valid_emails:
                            return valid_emails[0]
                except Exception:
                    continue

        return ""

    def harvest(self, business_name: str, district: str) -> Dict[str, str]:
        """
        Executes a targeted search query and extracts Instagram, Facebook, and Email.
        If initial search does not yield an email, runs targeted deep email harvest.
        Returns:
            dict: {"instagram_handle": str, "facebook_url": str, "email": str}
        """
        result = {
            "instagram_handle": "",
            "facebook_url": "",
            "email": ""
        }

        if not business_name:
            return result

        clean_name = re.sub(r'[^\w\s]', ' ', business_name).strip()
        query = f'"{clean_name}" "{district}" instagram facebook email'
        
        search_urls = [
            f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}",
            f"https://lite.duckduckgo.com/lite/?q={urllib.parse.quote(query)}"
        ]

        text_content = ""
        for url in search_urls:
            try:
                resp = self.session.get(url, headers=self._get_headers(), timeout=self.timeout)
                if resp.status_code == 200 and resp.text:
                    text_content = resp.text
                    break
            except Exception:
                continue

        if text_content:
            # 1. Extract Instagram handle / profile link
            insta_matches = re.findall(
                r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9._]{2,30})/?',
                text_content
            )
            for handle in insta_matches:
                if handle.lower() not in {"p", "reels", "explore", "stories", "accounts", "direct", "tv"}:
                    result["instagram_handle"] = f"https://www.instagram.com/{handle}"
                    break

            # 2. Extract Facebook page URL
            fb_matches = re.findall(
                r'https?://(?:www\.)?facebook\.com/([a-zA-Z0-9.\-_]{3,50})/?',
                text_content
            )
            for fb in fb_matches:
                if fb.lower() not in {"sharer", "share", "login", "pages", "groups", "watch", "events"}:
                    result["facebook_url"] = f"https://www.facebook.com/{fb}"
                    break

            # 3. Extract Email address
            emails = EMAIL_REGEX.findall(text_content)
            for email in emails:
                if self.is_valid_business_email(email):
                    result["email"] = email
                    break

        # If no email discovered in general search, run targeted deep email harvester
        if not result["email"]:
            result["email"] = self.harvest_deep_email(business_name, district)

        return result

# Expose module-level helper
is_valid_business_email = SocialFinder.is_valid_business_email

if __name__ == "__main__":
    finder = SocialFinder()
    test_lead = finder.harvest("Apollo Clinic", "Pune")
    print(f"Apollo Clinic Pune OSINT Result: {test_lead}")
