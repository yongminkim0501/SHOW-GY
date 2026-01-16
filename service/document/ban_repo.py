from sqlalchemy.orm import Session

class BanRepository:
    def __init__(self, db: Session):
        self.db = db