
from health_safety.schemas import SymptomExtraction


EMERGENCY_CONCEPTS = {
    "chest_pain",
    "breathing_difficulty",
    "possible_stroke",
    "loss_of_consciousness",
}


def evaluate_safety(extraction: SymptomExtraction) -> dict:
    detected_signs = []

    for finding in extraction.findings:

        if finding.concept not in EMERGENCY_CONCEPTS:
            continue

        if finding.status != "present":
            continue

        # Historical symptoms do not automatically trigger
        # an immediate emergency warning.
        #
        # Uncertain timing is treated conservatively.
        if finding.temporal_status == "historical":
            continue

        if finding.concept not in detected_signs:
            detected_signs.append(finding.concept)

    emergency_detected = bool(detected_signs)

    return {
        "emergency_detected": emergency_detected,
        "level": "RED" if emergency_detected else "UNSCREENED",
        "detected_signs": detected_signs,
    }
