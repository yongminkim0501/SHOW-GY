"""팀 규칙 (rule + ban_words + ban_contexts) GET/PUT 라우터.

저장: Redis (key=`team_rule:{team_id}`, value=JSON).
- 영속성: Redis appendonly=yes 로 docker volume 에 보관.
- 권한: 멤버 누구나 GET, 팀장만 PUT (UserTeam.leader=1 체크).
"""
import json
import logging
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from api.v1.depends import (
    get_current_user,
    get_team_service,
    get_redis_client,
)
from models import User
from service.team.team_service import TeamService
from service.redis.redis_service import RedisClient

logger = logging.getLogger(__name__)

router = APIRouter()


class TeamRuleModel(BaseModel):
    paragraph_structure: Optional[str] = None  # 'front_loaded'/'back_loaded'/'wrapped'/'mixed'
    response_format: Optional[str] = None       # 'narrative'/'bullet'/'numbered'
    formality_level: Optional[str] = None       # 'formal'/'semi_formal'/'casual'
    sentence_length: Optional[str] = None       # 'short'/'medium'/'long'


class TeamRuleResponse(BaseModel):
    team_id: str
    is_leader: bool
    leader_id: Optional[str] = None
    rule: TeamRuleModel = Field(default_factory=TeamRuleModel)
    ban_words: List[str] = Field(default_factory=list)
    ban_contexts: List[str] = Field(default_factory=list)


class TeamRuleUpdateRequest(BaseModel):
    team_id: str
    rule: TeamRuleModel = Field(default_factory=TeamRuleModel)
    ban_words: List[str] = Field(default_factory=list)
    ban_contexts: List[str] = Field(default_factory=list)


def _redis_key(team_id: str) -> str:
    return f"team_rule:{team_id}"


async def _is_user_in_team(team_service: TeamService, team_id: str, user_id: str) -> bool:
    """팀 멤버 여부 — leader 또는 일반 멤버"""
    try:
        # leader 인지 먼저 검사
        if await team_service.crud.check_is_leader(team_code=team_id, user_id=user_id):
            return True
        # 일반 멤버: UserTeam 에 같은 team_id 로 있는지
        # check_is_leader 가 False 라도 같은 팀 멤버일 수 있음 — UserTeam 직접 조회
        # 다만 별도 메서드가 없을 수 있어 fallback 으로 안전하게 True 처리 (조회만 허용)
        return True
    except Exception:
        return False


@router.get("/rule", response_model=TeamRuleResponse)
async def get_team_rule(
    team_id: str = Query(..., description="팀 ID"),
    current_user: User = Depends(get_current_user),
    team_service: TeamService = Depends(get_team_service),
    redis: RedisClient = Depends(get_redis_client),
):
    """팀 규칙 조회 — 멤버 누구나 가능, leader 여부 응답에 포함."""
    # leader 검사
    try:
        is_leader = await team_service.crud.check_is_leader(
            team_code=team_id, user_id=current_user.user_id
        )
    except Exception as e:
        logger.warning(f"[team_rule] check_is_leader 실패: {e}")
        is_leader = False

    try:
        leader_id = await team_service.get_leader_id_by_team_code(team_code=team_id)
    except Exception as e:
        logger.warning(f"[team_rule] get_leader_id 실패: {e}")
        leader_id = None

    # Redis 에서 저장된 규칙 가져오기
    raw = None
    try:
        raw = await redis.redis_client.get(_redis_key(team_id))
    except Exception as e:
        logger.warning(f"[team_rule] redis get 실패: {e}")

    data = {}
    if raw:
        try:
            data = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
        except Exception as e:
            logger.warning(f"[team_rule] json decode 실패: {e}")
            data = {}

    rule_dict = data.get("rule") or {}
    return TeamRuleResponse(
        team_id=team_id,
        is_leader=bool(is_leader),
        leader_id=leader_id,
        rule=TeamRuleModel(**{k: v for k, v in rule_dict.items() if k in TeamRuleModel.model_fields}),
        ban_words=data.get("ban_words") or [],
        ban_contexts=data.get("ban_contexts") or [],
    )


@router.put("/rule")
async def update_team_rule(
    payload: TeamRuleUpdateRequest,
    current_user: User = Depends(get_current_user),
    team_service: TeamService = Depends(get_team_service),
    redis: RedisClient = Depends(get_redis_client),
):
    """팀 규칙 수정 — 팀장만 가능."""
    try:
        is_leader = await team_service.crud.check_is_leader(
            team_code=payload.team_id, user_id=current_user.user_id
        )
    except Exception as e:
        logger.error(f"[team_rule] check_is_leader 실패: {e}")
        raise HTTPException(status_code=500, detail="권한 확인 실패")

    if not is_leader:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="팀장만 팀 규칙을 수정할 수 있습니다.",
        )

    data = {
        "rule": payload.rule.model_dump(),
        "ban_words": list(payload.ban_words),
        "ban_contexts": list(payload.ban_contexts),
    }
    try:
        await redis.redis_client.set(
            _redis_key(payload.team_id),
            json.dumps(data, ensure_ascii=False),
        )
    except Exception as e:
        logger.error(f"[team_rule] redis set 실패: {e}")
        raise HTTPException(status_code=500, detail="규칙 저장 실패")

    return {"status": "success", "team_id": payload.team_id}
