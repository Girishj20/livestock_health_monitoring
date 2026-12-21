"""
Database extensions and ORM initialization for Livestock Health Monitoring System.
Uses pure SQLAlchemy 2.0 with thread-local scoped sessions.
"""
from sqlalchemy import create_engine, event
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import scoped_session, sessionmaker, DeclarativeBase


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy database models."""
    pass


# Global thread-safe scoped session
db_session = scoped_session(sessionmaker(autocommit=False, autoflush=False))
_engine = None


def init_db(app):
    """Initialize database engine, bind session, and configure app teardown."""
    global _engine
    db_uri = app.config.get('SQLALCHEMY_DATABASE_URI')
    is_vercel = bool(app.config.get('IS_VERCEL'))

    engine_kwargs = {"echo": False, "future": True}
    if db_uri.startswith('sqlite:'):
        engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}
    else:
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_recycle"] = 300
        if is_vercel:
            # Avoid exhausting serverless Postgres connections across lambda containers
            engine_kwargs["poolclass"] = NullPool

    _engine = create_engine(db_uri, **engine_kwargs)

    if db_uri.startswith('sqlite:') and ':memory:' not in db_uri:
        @event.listens_for(_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            finally:
                cursor.close()

    db_session.configure(bind=_engine)

    # Attach engine to Base metadata
    Base.metadata.bind = _engine

    # Automatically release session at end of request (rollback on error)
    @app.teardown_appcontext
    def shutdown_session(exception=None):
        if exception is not None:
            db_session.rollback()
        db_session.remove()

    return _engine


def get_engine():
    """Retrieve active SQLAlchemy engine."""
    return _engine


def create_all_tables():
    """Create all registered database tables."""
    if _engine is not None:
        Base.metadata.create_all(bind=_engine)
