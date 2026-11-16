from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tools import (
    delete_document,
    get_document,
    list_documents,
    search_documents,
    summarize_document,
)
from app.config import settings


def _build_checkpointer() -> PostgresSaver:
    # Conversation state and pending approvals live in Neon, so they survive
    # server restarts and redeploys (SQLite on local disk would not).
    pool = ConnectionPool(
        conninfo=settings.database_url,  # plain postgresql:// URL, not postgresql+psycopg://
        max_size=5,
        kwargs={
            "autocommit": True,       # required by PostgresSaver
            "prepare_threshold": 0,   # safe with Neon's PgBouncer pooler
            "row_factory": dict_row,  # required by PostgresSaver
        },
    )
    saver = PostgresSaver(pool)
    saver.setup()  # creates the checkpoint tables on first run, no-op afterwards
    return saver


def build_agent():
    return create_agent(
        model=ChatGoogleGenerativeAI(model=settings.llm_model),
        tools=[
            list_documents,
            search_documents,
            get_document,
            summarize_document,
            delete_document,
        ],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=_build_checkpointer(),
    )