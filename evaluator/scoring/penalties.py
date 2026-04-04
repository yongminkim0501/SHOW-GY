from .util import safe_get

from typing import Dict, List, Any 

def apply_penalties(ref: Dict[str, Any], inp: Dict[str, Any], config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    penalty_rules에 정의된 규칙을 적용하여 감점 리스트 생성
    """
    rules = config.get("penalty_rules", {})
    penalties = []

    # TONE MISMATCH
    r = rules.get("P_TONE_MISMATCH")
    if r:
        ref_tone = safe_get(ref, "tone.dominant_style", None)
        inp_tone = safe_get(inp, "tone.dominant_style", None)

        if ref_tone and inp_tone and ref_tone != inp_tone:
            penalties.append({
                "rule": "P_TONE_MISMATCH",
                "points": r.get("points", 0),
                "severity": "major",
                "reason": f"문체 불일치 (기준: {ref_tone}, 입력: {inp_tone})",
                })
    
    # MIXED DATE FORMATS
    r = rules.get("P_DATE_FORMAT_MIXED")
    if r:
        ref_dates = safe_get(ref, "format.date_formats", [])
        inp_dates = safe_get(inp, "format.date_formats", [])

        if len(inp_dates) >= 2 and len(ref_dates) <= 1:
            penalties.append({
                "rule": "P_DATE_FORMAT_MIXED",
                "points": r.get("points", 0),
                "severity": "minor",
                "reason": f"날짜 포맷 혼용 (기준: {ref_dates}, 입력: {inp_dates})",
            })

    return penalties