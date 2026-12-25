from sqlalchemy import create_engine
from sqlalchemy.orm import scoped_session, sessionmaker

from app.models.base import Base
from app.runtime import DB_URL


def make_new_db():
    engine = create_engine(url='sqlite://', echo=False, future=True)
    Base.metadata.create_all(engine)
    return scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))

def make_new_file_db():
    engine = create_engine(url=DB_URL, echo=False, future=True)
    Base.metadata.create_all(engine)
    return scoped_session(sessionmaker(autocommit=False, autoflush=False, bind=engine))
