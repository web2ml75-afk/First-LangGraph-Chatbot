import streamlit as st
from langgraph_backend_database import (
    chatbot,
    register_thread_owner,
    retrieve_all_threads,
    touch_thread,
)
from langchain_core.messages import HumanMessage
import uuid
import re

#******** page Title *******
st.set_page_config(
    page_title="LangGraph Chatbot",
    page_icon="🤖",
    layout="wide"
)
#******************* utility functions ******************
def generate_thread_id():
    thread_id = uuid.uuid4()
    return thread_id

def reset_chat():
    thread_id = str(generate_thread_id())
    st.session_state['thread_id'] = thread_id
    register_thread_owner(thread_id, st.session_state['active_email'])
    add_threads(st.session_state['thread_id'])
    st.session_state['message_history'] = []

def add_threads(thread_id):
    if thread_id not in st.session_state['chat_threads']:
        st.session_state['chat_threads'].append(thread_id)

def load_conversation(thread_id):
    convsersation_state = chatbot.get_state(config={'configurable':{'thread_id':thread_id}})
    return convsersation_state.values.get('messages',[])

def get_thread_title(thread_id):
    messages = load_conversation(thread_id)
    first_question = next(
        (message.content for message in messages if isinstance(message, HumanMessage)),
        None,
    )
    if not first_question:
        return str(thread_id)

    title = " ".join(str(first_question).split())
    return title if len(title) <= 36 else f"{title[:33]}..."

#********************* Sidebar UI *********************************

st.sidebar.title('Langgraph Chatbot')

with st.sidebar.form("email_login_form"):
    email_input = st.text_input("Email address")
    email_submitted = st.form_submit_button("Continue")

if email_submitted:
    normalized_email = email_input.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized_email):
        st.sidebar.error("Enter a valid email address.")
    else:
        st.session_state['active_email'] = normalized_email
        st.session_state['chat_threads'] = retrieve_all_threads(normalized_email)
        st.session_state['thread_id'] = str(generate_thread_id())
        register_thread_owner(st.session_state['thread_id'], normalized_email)
        st.session_state['message_history'] = []

if not st.session_state.get('active_email'):
    st.info("Enter your email address in the sidebar to view your conversations.")
    st.stop()

if "message_history" not in st.session_state:
    st.session_state['message_history'] = []

if "thread_id" not in st.session_state:
    st.session_state['thread_id'] = str(generate_thread_id())
    register_thread_owner(st.session_state['thread_id'], st.session_state['active_email'])

if "chat_threads" not in st.session_state:
    st.session_state['chat_threads'] = retrieve_all_threads(st.session_state['active_email'])

add_threads(st.session_state['thread_id'])

if st.sidebar.button('New Chat'):
    reset_chat()

st.sidebar.header('My Conversation')

for thread_id in st.session_state['chat_threads']:
    if st.sidebar.button(
        get_thread_title(thread_id),
        key=f"conversation_{thread_id}",
    ):
        st.session_state['thread_id'] = thread_id
        messages = load_conversation(thread_id)
        temp_message = []

        for msg in messages:
            if isinstance(msg,HumanMessage):
                role = 'user'
            else:
                role = 'assistant'
            temp_message.append({'role':role,'content':msg.content})
        st.session_state['message_history'] = temp_message            


#***************************** Load MAIN UI ************************
##CONFIG = {'configurable':{'thread_id':st.session_state['thread_id']}}
CONFIG = {
    'configurable':{'thread_id':st.session_state['thread_id']},
    'metadata':{'thread_id':st.session_state['thread_id']},
    'run_name':"chat_run"
} #this block useful for trace on LangSmith each thread-wise

for message in st.session_state['message_history']:
    with st.chat_message(message['role']):
        st.text(message['content'])
user_input = st.chat_input('Type here...')

if user_input:
    st.session_state['message_history'].append({'role':'user','content':user_input})
    with st.chat_message('user'):
        st.text(user_input)

    with st.chat_message('assistant'):
        ai_message = st.write_stream(
            message_chunk.content for message_chunk, metadata in chatbot.stream(
                {'messages': [HumanMessage(content=user_input)]},
                config= CONFIG,
                stream_mode= 'messages'
            )
        )

    st.session_state['message_history'].append({'role': 'assistant', 'content': ai_message})    
    touch_thread(st.session_state['thread_id'])
    # Keep the visible sidebar order in sync immediately after the reply.
    st.session_state['chat_threads'] = retrieve_all_threads(st.session_state['active_email'])
    st.rerun()
