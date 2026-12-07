import os
import uuid
import gradio as gr
from agent_engine import build_master_agent, sb

api_key = os.environ.get("GEMINI_API_KEY", "")
agent_instance = build_master_agent(api_key) if api_key else None
pending_command = ""

def extract_text(content):
    if isinstance(content, list):
        return " ".join(item.get("text", "") for item in content if isinstance(item, dict))
    return str(content)

def get_chat_list():
    if not sb:
        return []
    try:
        res = sb.table("chats").select("id, title").order("updated_at", desc=True).limit(20).execute()
        return [(r["title"], r["id"]) for r in res.data]
    except Exception:
        return []

def save_chat_db(chat_id, history):
    if not sb or not history:
        return
    try:
        first_msg = extract_text(history[0]["content"])[:35] or "New Chat"
        sb.table("chats").upsert({"id": chat_id, "title": first_msg, "messages": history}).execute()
    except Exception:
        pass

def load_chat(selected_id):
    if not sb or not selected_id:
        return str(uuid.uuid4()), []
    try:
        res = sb.table("chats").select("messages").eq("id", selected_id).execute()
        if res.data:
            return selected_id, res.data[0]["messages"]
    except Exception:
        pass
    return str(uuid.uuid4()), []

def new_chat():
    return str(uuid.uuid4()), [], gr.update(choices=get_chat_list(), value=None)

def stream_reply(history, chat_id):
    global pending_command
    if not history:
        yield history, gr.update(visible=False), gr.update()
        return

    user_msg = extract_text(history[-1]["content"])
    if agent_instance is None:
        history.append({"role": "assistant", "content": "Render ke Environment mein `GEMINI_API_KEY` set nahi hai."})
        yield history, gr.update(visible=False), gr.update()
        return

    if any(word in user_msg.lower() for word in ["install", "delete", "send", "deploy"]):
        pending_command = user_msg
        history.append({"role": "assistant", "content": f"**Approval Zaroori Hai:** Kya aap is action ko approve karte hain?\n\n`{user_msg}`"})
        save_chat_db(chat_id, history)
        yield history, gr.update(visible=True), gr.update(choices=get_chat_list())
        return

    history.append({"role": "assistant", "content": "..."})
    yield history, gr.update(visible=False), gr.update()

    full_text = ""
    try:
        for chunk, _ in agent_instance.stream({"messages": [("user", user_msg)]}, stream_mode="messages"):
            if hasattr(chunk, "content") and chunk.content and not getattr(chunk, "tool_calls", None):
                if isinstance(chunk.content, str):
                    full_text += chunk.content
                    history[-1]["content"] = full_text
                    yield history, gr.update(visible=False), gr.update()
        if not full_text:
            res = agent_instance.invoke({"messages": [("user", user_msg)]})
            history[-1]["content"] = res["messages"][-1].content
    except Exception as e:
        history[-1]["content"] = f"**Error:** {str(e)}"

    save_chat_db(chat_id, history)
    yield history, gr.update(visible=False), gr.update(choices=get_chat_list())

def approve_action(history, chat_id):
    global pending_command
    if not pending_command or agent_instance is None:
        return history, gr.update(visible=False)
    try:
        res = agent_instance.invoke({"messages": [("user", pending_command)]})
        reply = res["messages"][-1].content
    except Exception as e:
        reply = f"**Error:** {str(e)}"
    history.append({"role": "user", "content": f"Approved: {pending_command}"})
    history.append({"role": "assistant", "content": reply})
    save_chat_db(chat_id, history)
    pending_command = ""
    return history, gr.update(visible=False)

def reject_action(history, chat_id):
    global pending_command
    history.append({"role": "user", "content": f"Rejected: {pending_command}"})
    history.append({"role": "assistant", "content": "Action cancel kar diya gaya hai."})
    save_chat_db(chat_id, history)
    pending_command = ""
    return history, gr.update(visible=False)

custom_css = """
.gradio-container { max-width: 100% !important; padding: 0 8px !important; }
footer { display: none !important; }
"""

with gr.Blocks(title="Personal AI", css=custom_css) as demo:
    current_chat_id = gr.State(lambda: str(uuid.uuid4()))

    with gr.Sidebar(open=False):
        gr.Markdown("### Personal AI")
        new_btn = gr.Button("+ New Chat", variant="primary")
        chat_history_list = gr.Radio(label="Saved Chats", choices=get_chat_list(), interactive=True)

    chatbot = gr.Chatbot(height="78vh", show_label=False)
    with gr.Row(visible=False) as approval_row:
        app_btn = gr.Button("Approve Karein", variant="primary")
        rej_btn = gr.Button("Cancel Karein", variant="stop")

    msg = gr.Textbox(placeholder="Message likhein...", show_label=False, container=False)

    def user_submit(user_msg, history):
        if not user_msg.strip():
            return "", history
        if history is None:
            history = []
        history.append({"role": "user", "content": user_msg})
        return "", history

    msg.submit(user_submit, [msg, chatbot], [msg, chatbot]).then(
        stream_reply, [chatbot, current_chat_id], [chatbot, approval_row, chat_history_list]
    )
    new_btn.click(new_chat, outputs=[current_chat_id, chatbot, chat_history_list])
    chat_history_list.change(load_chat, inputs=chat_history_list, outputs=[current_chat_id, chatbot])
    app_btn.click(approve_action, [chatbot, current_chat_id], [chatbot, approval_row])
    rej_btn.click(reject_action, [chatbot, current_chat_id], [chatbot, approval_row])

demo.launch(server_name="0.0.0.0", server_port=7860)
