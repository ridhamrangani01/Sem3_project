"""
Symptom -> department helper (simple keyword chatbot, not a medical diagnosis).
"""

from medical.validators import clean_search_text

EMERGENCY_WORDS = {
    "chest pain", "cannot breathe", "can't breathe", "breathless", "unconscious",
    "fainted", "heavy bleeding", "stroke", "seizure", "fits", "suicide", "poison",
    "severe burn", "accident", "heart attack",
}

DEPARTMENT_KEYWORDS = {
    "Cardiology": {"heart", "chest", "palpitation", "bp", "blood pressure", "hypertension",
                   "cholesterol", "heartbeat"},
    "Orthopedics": {"bone", "joint", "knee", "back pain", "fracture", "shoulder", "spine",
                    "neck pain", "sprain", "arthritis", "hip"},
    "ENT": {"ear", "nose", "throat", "sinus", "hearing", "tonsil", "voice", "snoring",
            "nosebleed", "earache"},
    "Dermatology": {"skin", "rash", "itching", "acne", "pimple", "hair fall", "eczema",
                    "allergy", "fungal", "dandruff"},
    "Pediatrics": {"child", "baby", "infant", "kid", "vaccination", "newborn"},
    "Neurology": {"headache", "migraine", "dizziness", "numbness", "memory", "tremor",
                  "paralysis", "nerve"},
    "General Medicine": {"fever", "cold", "cough", "weakness", "tired", "body pain",
                         "vomiting", "diarrhea", "infection", "sugar", "diabetes",
                         "stomach", "acidity", "flu"},
    "Gynecology": {"pregnancy", "period", "menstrual", "pregnant", "pcos", "pcod"},
    "Ophthalmology": {"eye", "vision", "blurred", "red eye", "spectacles", "cataract"},
    "Dentistry": {"tooth", "teeth", "gum", "cavity", "dental", "toothache"},
}


def suggest(text, available_departments=None):
    """Returns (reply text, best department or None, is_emergency)."""
    clean = " " + clean_search_text(text) + " "
    if len(clean.strip()) < 3:
        return "Please describe your symptoms, e.g. 'fever and cough for 3 days'.", None, False
    raw = (text or "").lower()
    if any(word in raw for word in EMERGENCY_WORDS):
        return ("⚠️ This may be an EMERGENCY. Please go to the Emergency ward now or call "
                "108 (ambulance). Do not wait for an appointment."), None, True

    scores = {}
    for dept, words in DEPARTMENT_KEYWORDS.items():
        hits = [w for w in words if f" {w} " in clean or f" {w}s " in clean]
        if hits:
            scores[dept] = (len(hits), hits)
    if not scores:
        return ("I could not match your symptoms. Please book with **General Medicine** "
                "and the doctor will guide you."), "General Medicine", False

    ranked = sorted(scores.items(), key=lambda kv: kv[1][0], reverse=True)
    best, (_, hits) = ranked[0]
    available = {d.lower(): d for d in (available_departments or [])}
    note = ""
    if available and best.lower() not in available:
        note = (f" (We don't have a {best} department right now, so please start with "
                "General Medicine.)")
    others = ", ".join(d for d, _ in ranked[1:3])
    reply = (f"Based on **{', '.join(hits)}**, the best department is **{best}**.{note}"
             + (f" You could also consider: {others}." if others else "")
             + "\n\n_This is only a guide, not a diagnosis._")
    return reply, best, False
