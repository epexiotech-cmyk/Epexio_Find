"""
Module: Local AI Outreach Generator (ai_generator.py)
100% Offline, In-Engine Local LLM with Zero API Cost & Smart Algorithmic Synthesis Fallback.
Adheres strictly to hardware constraints: n_threads=4 and BELOW_NORMAL_PRIORITY_CLASS.
"""
import os
import re
import threading
from typing import Dict, Any, Optional
from config import MODELS_DIR, LLM_THREADS, ENABLE_LOCAL_GGUF, init_directories
from process_guard import set_low_priority

# Default lightweight GGUF model configuration (~395MB)
DEFAULT_REPO_ID = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
DEFAULT_GGUF_FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"

# Consultative Signature Block for Epexio Techno Solutions
OFFICIAL_SIGNATURE = (
    "Warm regards,\n"
    "*Harsh Patel*\n"
    "Epexio Techno Solutions\n"
    "📞 +91 90169 50157 | 🌐 https://www.epexio.in"
)

class AIGenerator:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(AIGenerator, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self, model_filename: str = DEFAULT_GGUF_FILENAME):
        if self._initialized:
            return
        self._initialized = True
        init_directories()
        self.model_filename = model_filename
        self.model_path = os.path.join(MODELS_DIR, model_filename)
        self.llm = None
        self.is_downloading = False
        self.download_error = None
        self._init_model_engine()

    def _init_model_engine(self):
        """Attempts to load llama-cpp-python if enabled and model weights exist."""
        set_low_priority()
        if not ENABLE_LOCAL_GGUF:
            self.llm = None
            return
        if os.path.exists(self.model_path) and os.path.getsize(self.model_path) > 10_000_000:
            try:
                from llama_cpp import Llama
                self.llm = Llama(
                    model_path=self.model_path,
                    n_threads=LLM_THREADS,
                    n_ctx=1024,
                    verbose=False
                )
            except Exception as e:
                self.llm = None

    def trigger_model_download_async(self, repo_id: str = DEFAULT_REPO_ID, filename: str = DEFAULT_GGUF_FILENAME):
        """Downloads GGUF model in a background daemon thread with resume support."""
        if self.is_downloading or (os.path.exists(self.model_path) and os.path.getsize(self.model_path) > 100_000_000):
            return

        def _worker():
            self.is_downloading = True
            self.download_error = None
            try:
                from huggingface_hub import hf_hub_download
                downloaded_file = hf_hub_download(
                    repo_id=repo_id,
                    filename=filename,
                    local_dir=MODELS_DIR,
                    resume_download=True
                )
                self.model_path = downloaded_file
                self._init_model_engine()
            except Exception as e:
                self.download_error = str(e)
            finally:
                self.is_downloading = False

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()

    def _get_learning_examples(self, track: str, industry: str) -> list[Dict[str, Any]]:
        """Retrieves recent user-approved edits to tune generation in-context."""
        try:
            from export_handler import ExportHandler
            from config import DEFAULT_DB_PATH
            handler = ExportHandler(DEFAULT_DB_PATH)
            return handler.get_learning_examples(track=track, industry=industry, limit=2)
        except Exception:
            return []

    def generate_outreach(self, lead: Dict[str, Any]) -> str:
        """
        Generates personalized, consultative soft-introduction outreach representing
        Epexio Techno Solutions (Harsh Patel).
        Uses Local LLM with adaptive in-context learning if available; otherwise uses immediate deterministic synthesis.
        """
        business_name = lead.get("business_name", "your business").strip()
        district = lead.get("district", "your area").strip()
        category = (lead.get("industry_category") or lead.get("category") or lead.get("industry") or "business").strip()
        rating = float(lead.get("rating", 0.0) or 0.0)
        review_count = int(lead.get("review_count", 0) or 0)
        lead_track = lead.get("lead_track", "FRESH")
        target_track = lead.get("target_track") or lead.get("track") or "WEB_DEV"

        # Fetch in-context learning memory examples
        learning_examples = self._get_learning_examples(target_track, category)

        # Try In-Engine LLM if loaded
        if self.llm is not None:
            try:
                llm_output = self._query_llm(
                    business_name, district, category, rating, review_count,
                    lead_track, target_track, learning_examples
                )
                if llm_output and "Epexio Techno Solutions" in llm_output and len(llm_output.split()) >= 30:
                    return llm_output
            except Exception:
                pass

        # Robust, consultative algorithmic synthesis fallback
        return self._algorithmic_synthesis(business_name, district, category, rating, review_count, lead_track, target_track)

    def generate_justdial_response(self, service_focus: str = "Software, Web & Mobile App Development services") -> str:
        """
        Generates a consultative, modern response for actual inbound Justdial inquiries.
        """
        return (
            f"Hello,\n\n"
            f"Greetings from *Epexio Techno Solutions*!\n\n"
            f"Thank you for reaching out via Justdial regarding *{service_focus}*. We would be delighted to understand your vision and deliver a scalable, tailor-made solution.\n\n"
            f"*Why businesses partner with Epexio:*\n"
            f"• *Custom Architecture:* Solutions engineered specifically for your workflow\n"
            f"• *Timely Execution:* Clear project milestones with committed delivery schedules\n"
            f"• *Dedicated Support:* Ongoing technical maintenance and post-launch backing\n"
            f"• *Transparent Pricing:* High-performance tech built to suit MSME budgets\n\n"
            f"Could you please share a convenient time for a brief 5-minute exploratory call? Alternatively, you can reply directly with your core requirements here.\n\n"
            f"{OFFICIAL_SIGNATURE}"
        )

    def _query_llm(
        self,
        name: str,
        district: str,
        category: str,
        rating: float,
        reviews: int,
        track_type: str,
        service: str,
        learning_examples: Optional[list[Dict[str, Any]]] = None
    ) -> Optional[str]:
        clean_name = name.split("-")[0].split("|")[0].strip()
        system_prompt = (
            "You are Harsh Patel, founder of Epexio Techno Solutions in Gujarat, India. "
            "You write consultative, respectful, and warm B2B WhatsApp outreach messages to local business owners. "
            "Never use aggressive or abrasive sales jargon like 'your competitors will beat you' or 'you are losing money'. "
            "Structure:\n"
            "1. Friendly greeting and genuine positive observation about their business.\n"
            "2. Soft introduction of Harsh Patel and Epexio Techno Solutions.\n"
            "3. Polite explanation of how an official digital presence/portal helps their niche.\n"
            "4. Low-friction invitation to view a quick preview or sample concept.\n"
            "5. Official Epexio signature block."
        )

        if learning_examples:
            system_prompt += "\n\nPreferred message styles from operator's previous edits:"
            for idx, ex in enumerate(learning_examples, 1):
                sample_txt = ex.get("user_edited_msg", "").strip()
                if sample_txt:
                    system_prompt += f"\n--- Example {idx} ({ex.get('track')}) ---\n{sample_txt}"

        if service == "ECOMM_APP":
            user_prompt = f"Write to {clean_name} in {district} (industrial/wholesale distributor). Service: custom B2B digital catalog and mobile ordering portal."
        elif service == "DIGITAL_MKTG":
            user_prompt = f"Write to {clean_name} in {district} (retail/lifestyle {category}). Service: social media branding and festival poster retainers."
        elif service == "CUSTOM":
            user_prompt = (
                f"Write to {clean_name} in {district} (a {category}). "
                f"Congratulate them on their presence in {district}, and highlight how an official Google-indexed website "
                f"and digital presence helps a growing {category} capture direct client inquiries over local competitors."
            )
        elif track_type == "AUTHORITY":
            user_prompt = f"Write to {clean_name} in {district} (has {rating}★ across {reviews}+ Google reviews, but no official website). Service: custom business website and official digital portfolio."
        elif track_type == "GROWING":
            user_prompt = f"Write to {clean_name} in {district} (growing {category} with {reviews} reviews, no official website). Highlight how an official website converts local searches into direct calls."
        else:
            user_prompt = f"Write to {clean_name} in {district} (newly opened {category}). Service: fast Google-indexed starter website to build early local credibility."

        prompt = f"<|im_start|>system\n{system_prompt}<|im_end|>\n<|im_start|>user\n{user_prompt}<|im_end|>\n<|im_start|>assistant\n"
        output = self.llm(
            prompt,
            max_tokens=250,
            temperature=0.6,
            stop=["<|im_end|>"]
        )
        text = output["choices"][0]["text"].strip()
        text = re.sub(r'^["\']|["\']$', '', text).strip()
        return text

    def _algorithmic_synthesis(self, name: str, district: str, category: str, rating: float, reviews: int, track_type: str, service: str) -> str:
        """
        Synthesizes human-sounding, consultative, respectful outreach representing Epexio Techno Solutions.
        Uses exact structured formatting with WhatsApp bolding and line breaks.
        """
        clean_name = name.split("-")[0].split("|")[0].strip() or "business"
        cat_label = category if category and category.lower() != "business" else "enterprise"

        # Track 3: B2B & MSME Trade (ECOMM_APP)
        if service == "ECOMM_APP":
            return (
                f"Hello *{clean_name}* team,\n\n"
                f"Greetings from *Epexio Techno Solutions*!\n\n"
                f"Came across *{clean_name}* while reviewing industrial and commercial suppliers around *{district}*.\n\n"
                f"My name is Harsh Patel. At Epexio, we engineer custom B2B software, digital product catalogs, and dedicated mobile/web ordering systems tailored specifically for MSMEs and trading businesses.\n\n"
                f"Most distributors we work with spend hours daily managing dealer inquiries and handwritten order sheets over phone calls. Having your own streamlined digital catalog or mobile ordering portal allows your dealers to view stock and place orders in seconds.\n\n"
                f"Could we connect for a quick 5-minute conversation, or would you like to see a short 2-minute video demo of how our MSME ordering system works?\n\n"
                f"{OFFICIAL_SIGNATURE}"
            )

        # Track 4: Creative & Social Retainers (DIGITAL_MKTG)
        if service == "DIGITAL_MKTG":
            return (
                f"Hello *{clean_name}* team,\n\n"
                f"Greetings from *Epexio Techno Solutions*!\n\n"
                f"Love what you have created at *{clean_name}* in *{district}* — great to see such active customer support!\n\n"
                f"I'm Harsh Patel. At Epexio, we handle end-to-end digital branding, creative social media campaigns, and festival poster retainers for visual retail and lifestyle brands.\n\n"
                f"For an active *{cat_label}*, maintaining a vibrant social presence and festive creative flow helps keep your walk-ins steady and turns online viewers into regular customers.\n\n"
                f"We have put together a sample 3-post creative set designed specifically around your brand. May I share the preview right here on WhatsApp?\n\n"
                f"{OFFICIAL_SIGNATURE}"
            )

        # Track 5: Custom Niche / Keyword Search (CUSTOM)
        if service == "CUSTOM":
            return (
                f"Hello *{clean_name}* team,\n\n"
                f"Greetings from *Epexio Techno Solutions*!\n\n"
                f"Congratulations on your presence in *{district}* with *{clean_name}* — it's great to see your *{cat_label}* serving the local community!\n\n"
                f"My name is Harsh Patel. At Epexio, we partner with local businesses and MSMEs to build high-speed official websites, Google Search visibility, and custom digital tools.\n\n"
                f"For a growing *{cat_label}*, having an official Google-indexed website and strong digital presence builds instant trust and helps you capture direct client inquiries over local competitors.\n\n"
                f"We have put together a quick starter website concept tailored for *{clean_name}*. Would you be open to taking a look whenever convenient?\n\n"
                f"{OFFICIAL_SIGNATURE}"
            )

        # Track 2: Authority Upgrade (15+ Reviews, 4.2★+ Rating)
        if track_type == "AUTHORITY" or (reviews >= 15 and rating >= 4.2):
            rev_label = f"{reviews}+" if reviews >= 15 else str(reviews)
            rating_label = f"{rating:.1f}" if rating > 0 else "4.8"
            return (
                f"Hello *{clean_name}* team,\n\n"
                f"Greetings from *Epexio Techno Solutions*!\n\n"
                f"It was wonderful to see your outstanding *{rating_label}★* reputation across *{rev_label}* client reviews in *{district}*. It clearly reflects the trust you've built locally.\n\n"
                f"My name is Harsh Patel. At Epexio, we develop custom business websites and digital software solutions for established service leaders and healthcare clinics.\n\n"
                f"While your local reputation is exceptional, we noticed you don't currently have an official central website linked to your profile. Many high-intent clients searching online look for an official portal to verify services and get in touch directly.\n\n"
                f"Would you be open to a brief 5-minute call, or may I share a quick sample concept of how an official digital portfolio could look for *{clean_name}*?\n\n"
                f"{OFFICIAL_SIGNATURE}"
            )

        # Track 2B: Growing Business (6-14 Reviews, or 15+ Reviews < 4.2★)
        if track_type == "GROWING":
            return (
                f"Hello *{clean_name}* team,\n\n"
                f"Greetings from *Epexio Techno Solutions*!\n\n"
                f"Great to see *{clean_name}* growing in *{district}* and serving local customers as a *{cat_label}*.\n\n"
                f"My name is Harsh Patel. At Epexio, we help growing local businesses and MSMEs launch fast, Google-indexed official websites that convert local searches into direct phone calls and inquiries.\n\n"
                f"When potential clients search for a *{cat_label}* in *{district}*, having your own official website alongside your Maps profile builds instant trust and routes direct calls straight to your team.\n\n"
                f"We have drafted a clean starter website concept tailored for *{clean_name}*. Would you be open to taking a quick look whenever convenient?\n\n"
                f"{OFFICIAL_SIGNATURE}"
            )

        # Track 1: Fresh Launch (0–5 Reviews / Day-0 Business)
        return (
            f"Hello *{clean_name}* team,\n\n"
            f"Greetings from *Epexio Techno Solutions*!\n\n"
            f"First off, congratulations on establishing *{clean_name}* in *{district}* — wishing your venture great success!\n\n"
            f"My name is Harsh Patel. At Epexio, we partner with emerging businesses, clinics, and MSMEs across Gujarat to set up their initial digital footprint — building high-speed official websites, Google Search visibility, and custom digital tools.\n\n"
            f"For a growing *{cat_label}*, having an official Google-indexed website early builds instant credibility and ensures new local clients can call you directly instead of browsing competitors.\n\n"
            f"We have drafted a quick, clean 1-page starter website preview tailored for *{clean_name}*. Would you be open to taking a look whenever convenient?\n\n"
            f"{OFFICIAL_SIGNATURE}"
        )

if __name__ == "__main__":
    generator = AIGenerator()
    sample_authority = {
        "business_name": "DR N T SHAH Multispeciality Clinic",
        "district": "Pune",
        "industry_category": "Clinic",
        "rating": 4.9,
        "review_count": 1219,
        "lead_track": "AUTHORITY",
        "target_track": "WEB_DEV"
    }
    sample_fresh = {
        "business_name": "Modern Dental Hub",
        "district": "Pune",
        "industry_category": "Dental Clinic",
        "rating": 5.0,
        "review_count": 2,
        "lead_track": "FRESH",
        "target_track": "WEB_DEV"
    }
    print("Authority Pitch:\n", generator.generate_outreach(sample_authority))
    print("\nFresh Launch Pitch:\n", generator.generate_outreach(sample_fresh))
