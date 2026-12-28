"""Only these literal, non-treatment instructions can become follow-up candidates."""
import re

FOLLOW_UP = {
    "review_labs": (
        "Review the recorded laboratory results with the treating clinician.",
        "راجع نتائج المختبر المسجلة مع الطبيب المعالج.",
        r"review (?:the )?(?:recorded )?(?:laboratory|lab) results with (?:the treating clinician|your doctor|your clinician)|"
        r"راجع نتائج (?:المختبر|التحاليل)(?: المسجلة)? مع الطبيب المعالج"),
    "visit": (
        "Follow up with your clinician.",
        "تابع مع الطبيب المعالج.",
        r"follow up with (?:your clinician|your doctor|the treating clinician)|تابع مع الطبيب المعالج"),
}


def instruction(text):
    clean = text.strip().rstrip(".。")
    return next((key for key,(_,_,pattern) in FOLLOW_UP.items() if re.fullmatch(pattern,clean,re.I)),None)
