from fastapi import Depends
from sqlalchemy.orm import Session

from database.local_develop_session import get_db
# from database.mariadb_session import get_db
from service.llm.llm_repository import LLM_repository
from service.llm.llm_service import LLM_service

def get_llm_repo(db: Session = Depends(get_db)) -> LLM_repository:
    return LLM_repository(db = db)

def get_llm_service(repo: LLM_repository = get_llm_repo):
    return LLM_service(repo = repo)

