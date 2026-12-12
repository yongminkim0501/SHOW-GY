DEFAULT_CONFIG = {
    # 영역별 가중치 설정
    "weights" : {
        "structure": 0.30,
        "tone": 0.30,
        "lexical": 0.15,
        "format": 0.15,
        "punctuation": 0.10,
    },
    # 거리 기반 점수 계산 파라미터
    # dmax: 최대 거리값
    # eps: 작은 값 무시 임계값
    "distance": {
        "dmax": 1.0,
        "eps" : 1e-6,
    },

    # 특징별 데이터 타입 정의
    # numeric: 수치형
    # categorical: 단일 범주형
    # set: 집합 비교
    # distribution: 분포 비교
    "feature_types" : {
        "structure": {
            "line_count": "numeric",
            "bullet_line_ratio": "numeric",
            "numbered_line_ratio": "numeric",
            "paragraph_count": "numeric",
            "avg_lines_per_paragraph": "numeric",
            "median_lines_per_paragraph": "numeric",
            "max_paragraph_line_count": "numeric",
            "blank_line_ratio": "numeric",
        },

        "tone": {
            "ending_ratios": "distribution",
            "dominant_style": "categorical",
            "politeness": "categorical",
        },

        "punctuation": {
            "punctuation_rate": "numeric",
            "paren_density": "numeric",
        },

        "lexical": {
            "connectives": "set",
            "modality": "categorical",
        },

        "format": {
            "date_formats": "set",
            "list_formats": "set",
            "quote_formats": "set",
        },
    },

    # 패널티 규칙 정의
    # 특정 조건 위반 시 점수에서 감점
    "penalty_rules": {
        "P_TONE_MISMATCH": {
            "points": 10  # 어조가 기준과 크게 다른 경우
        },

        "P_DATE_FORMAT_MIXED": {
            "points": 5  # 날짜 형식이 혼합된 경우
        },
    }
}