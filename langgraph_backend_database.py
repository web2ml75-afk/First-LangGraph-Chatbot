from langchain_groq import ChatGroq
from langgraph.graph import StateGraph,START,END
from typing import TypedDict,Annotated
from dotenv import load_dotenv
from langchain_core.messages import BaseMessage,HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3

load_dotenv()
llm = ChatGroq(model="openai/gpt-oss-120b")

from langgraph.graph.message import add_messages
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

def chat_node(state: ChatState):
    messages = state['messages']
    response = llm.invoke(messages)
    return {"messages":[response]}

conn = sqlite3.connect(database='chatbot.db',check_same_thread=False)
checkpointer = SqliteSaver(conn=conn)
conn.execute(
    """
    CREATE TABLE IF NOT EXISTS chat_thread_owners (
        thread_id TEXT PRIMARY KEY,
        email TEXT NOT NULL COLLATE NOCASE
    )
    """
)
# Keep sidebar order tied to conversation activity. Existing databases are
# upgraded in place; rowid remains a tie-breaker for older conversations.
owner_columns = {
    row[1] for row in conn.execute("PRAGMA table_info(chat_thread_owners)").fetchall()
}
if "updated_at" not in owner_columns:
    conn.execute("ALTER TABLE chat_thread_owners ADD COLUMN updated_at TEXT")
    conn.execute(
        "UPDATE chat_thread_owners SET updated_at = CURRENT_TIMESTAMP WHERE updated_at IS NULL"
    )
    conn.commit()
conn.commit()
#define graph
graph = StateGraph(ChatState)

#add node
graph.add_node('chat_node', chat_node)

#add edges
graph.add_edge(START,'chat_node')
graph.add_edge('chat_node', END)

#compile graph
chatbot = graph.compile(checkpointer=checkpointer)

def register_thread_owner(thread_id: str, email: str) -> None:
    """Associate a conversation thread with the email entered by its user."""
    conn.execute(
        "INSERT OR IGNORE INTO chat_thread_owners (thread_id, email, updated_at) VALUES (?, ?, strftime('%Y-%m-%d %H:%M:%f', 'now'))",
        (str(thread_id), email.strip().lower()),
    )
    conn.commit()


def touch_thread(thread_id: str) -> None:
    """Mark a conversation as recently active for sidebar ordering."""
    conn.execute(
        "UPDATE chat_thread_owners SET updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now') WHERE thread_id = ?",
        (str(thread_id),),
    )
    conn.commit()


def retrieve_all_threads(email: str):
    """Return only conversation threads associated with this email."""
    rows = conn.execute(
        "SELECT thread_id FROM chat_thread_owners WHERE email = ? COLLATE NOCASE ORDER BY updated_at DESC, rowid DESC",
        (email.strip(),),
    ).fetchall()
    return [thread_id for (thread_id,) in rows]
