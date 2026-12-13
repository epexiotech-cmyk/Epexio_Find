"""
Module 3: Phone Sanitizer & WhatsApp Engine
Cleans raw phone numbers into standard Indian format, detects mobile vs landline,
and generates direct WhatsApp click-to-chat links.
"""
import re
from typing import Dict, Any, Optional

def sanitize_phone(raw_phone: Optional[str]) -> Dict[str, Any]:
    """
    Sanitizes raw phone strings into structured phone details.
    
    Returns:
        dict: {
            "phone_raw": str,
            "mobile_clean": str (10 digits starting with 6-9, or empty),
            "is_mobile": bool,
            "whatsapp_link": str (https://wa.me/91XXXXXXXXXX or empty),
            "formatted_e164": str (+91XXXXXXXXXX or formatted landline)
        }
    """
    result = {
        "phone_raw": (raw_phone or "").strip(),
        "mobile_clean": "",
        "is_mobile": False,
        "whatsapp_link": "",
        "formatted_e164": ""
    }
    
    if not raw_phone:
        return result
    
    # Strip invisible/special non-breaking spaces and unicode noise
    text = re.sub(r'[\u200b-\u200f\u202a-\u202e\xa0]', ' ', str(raw_phone))
    # Extract only digits and leading plus
    digits = re.sub(r'\D', '', text)
    
    if not digits:
        return result
        
    # Check if number starts with India country code 91
    if digits.startswith("91") and len(digits) == 12:
        candidate = digits[2:]
    elif digits.startswith("0") and len(digits) == 11:
        candidate = digits[1:]
    elif len(digits) == 10:
        candidate = digits
    elif len(digits) > 10:
        # Might contain multiple numbers or extra prefix; search for 10-digit mobile pattern starting with 6-9
        mobile_match = re.search(r'(?:(?:\+91|91|0)?\s*)?([6-9]\d{9})', text.replace("-", "").replace(" ", ""))
        if mobile_match:
            candidate = mobile_match.group(1)
        else:
            candidate = digits[-10:]
    else:
        candidate = digits

    # Indian Mobile Validation: Exactly 10 digits starting with 6, 7, 8, or 9
    if len(candidate) == 10 and candidate[0] in {'6', '7', '8', '9'}:
        result["mobile_clean"] = candidate
        result["is_mobile"] = True
        result["whatsapp_link"] = f"https://wa.me/91{candidate}"
        result["formatted_e164"] = f"+91{candidate}"
    else:
        # Landline / STD or non-standard format
        result["is_mobile"] = False
        result["mobile_clean"] = ""
        result["whatsapp_link"] = ""
        if len(digits) >= 8:
            result["formatted_e164"] = f"+91{digits}" if not digits.startswith("91") else f"+{digits}"
        else:
            result["formatted_e164"] = digits

    return result

if __name__ == "__main__":
    # Self-test cases
    test_cases = [
        "+91 98765 43210",
        "09876543210",
        "9876543210",
        "022-28475612",
        "+91 22 2847 5612",
        "Call: +91 70214 98321 / 022 254123",
        "None",
        "",
        "919876543210"
    ]
    for tc in test_cases:
        res = sanitize_phone(tc)
        print(f"Input: {tc!r:35} -> Mobile: {res['mobile_clean']:10} | Mobile?: {str(res['is_mobile']):5} | WA: {res['whatsapp_link']}")
