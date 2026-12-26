"""Common demo database, checkpointer and graph for the two local entry points."""

import os
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from .agent import build_graph
from .azure import infer
from .storage import ROOT, connection, migrate


@contextmanager
def agent_runtime(database_url=None, provider=infer):
    if (
        os.getenv("APP_ENV", "development") != "development"
        or os.getenv("DEMO_MODE", "true") != "true"
        or os.getenv("LLM_PROVIDER", "azure_openai") != "azure_openai"
    ):
        raise RuntimeError("Solo se permite la demo local con Azure OpenAI.")
    url = make_url(database_url or os.getenv("DATABASE_URL", "sqlite:///./data/don_pizza.db"))
    if url.drivername != "sqlite" or not url.database:
        raise RuntimeError("Configura un archivo SQLite.")
    path = (ROOT / Path(url.database)).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url.set(database=str(path)), connect_args={"check_same_thread": False})
    try:
        with connection(engine) as db:
            migrate(db)
        with SqliteSaver.from_conn_string(str(path) + ".threads.db") as saver:
            yield engine, build_graph(engine, saver, provider)
    finally:
        engine.dispose()
