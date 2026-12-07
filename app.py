import os
import uuid
import gradio as gr
from agent_engine import build_master_agent, build_multimodal_message, sb

api_key = os.environ.get("GEMINI_API_KEY", "")
agent_instance = build_master_agent(api_key) if api_key else None
pending_command = ""

def extract_text(content):
    if isinstance(content, list):
        return " ".join(item.get("text", "") for item in content if isinstance(item, dict))
    return str(content)

def build_langchain_messages(history):
    msgs = []
    for m in history:
        role = "user" if m["role"] == "user" else "assistant"
        txt = extract_text(m["content"])
        if txt and txt != "...":
            msgs.append((role, txt))
    return msgs

def get_chat_list():
    if not sb:
        return []
    try:
        res = sb.table("chats").select("id, title").order("updated_at", desc=True).limit(25).execute()
        return [(r["title"], r["id"]) for r in res.data]
    except Exception:
        return []

def save_chat_db(chat_id, history):
    if not sb or not history:
        return
    try:
        first_msg = extract_text(history[0]["content"])[:35] or "Media Chat"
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

def get_agent_dashboard():
    if not sb:
        return "Database connected nahi hai."
    try:
        agents = sb.table("custom_agents").select("*").execute().data
        mems = sb.table("memories").select("*").execute().data
        
        md = "### Active Sub-Agents & Installed GitHub Skills\n"
        if agents:
            for a in agents:
                md += f"- **{a['name']}**: {a['role']}\n"
        else:
            md += "_Abhi koi custom sub-agent ya skill active nahi hai. Chat mein banayein ya neeche se add karein._\n"
            
        md += "\n### Saved Permanent Memories\n"
        if mems:
            for m in mems[-10:]:
                md += f"- {m['fact']}\n"
        else:
            md += "_Abhi koi memory saved nahi hai._\n"
        return md
    except Exception as e:
        return f"Dashboard load error: {str(e)}"

def add_agent_manual(name, role):
    if not name.strip() or not role.strip():
        return get_agent_dashboard(), "", ""
    if sb:
        sb.table("custom_agents").upsert({"name": name.strip(), "role": f"[ACTIVE] {role.strip()}"}).execute()
    return get_agent_dashboard(), "", ""

def user_submit(multimodal_msg, history):
    if history is None:
        history = []
    text = multimodal_msg.get("text", "").strip() if isinstance(multimodal_msg, dict) else str(multimodal_msg).strip()
    files = multimodal_msg.get("files", []) if isinstance(multimodal_msg, dict) else []
    
    if not text and not files:
        return {"text": "", "files": []}, history, []
    
    display_text = text
    if files:
        file_names = ", ".join([os.path.basename(f) for f in files])
        display_text = f"{text}\n📎 *Attached: {file_names}*".strip()
        
    history.append({"role": "user", "content": display_text})
    return {"text": "", "files": []}, history, files

def stream_reply(history, chat_id, uploaded_files):
    global pending_command
    if not history:
        yield history, gr.update(visible=False), gr.update()
        return

    user_msg = extract_text(history[-1]["content"]).split("\n📎")[0].strip()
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

    lc_messages = build_langchain_messages(history[:-1])
    if uploaded_files:
        lc_messages.append(build_multimodal_message(user_msg or "Is file/media ko dhyan se samjho aur detail mein batao.", uploaded_files))
    else:
        lc_messages.append(("user", user_msg))

    history.append({"role": "assistant", "content": "..."})
    yield history, gr.update(visible=False), gr.update()

    full_text = ""
    try:
        for chunk, _ in agent_instance.stream({"messages": lc_messages}, stream_mode="messages"):
            if hasattr(chunk, "content") and chunk.content and not getattr(chunk, "tool_calls", None):
                if isinstance(chunk.content, str):
                    full_text += chunk.content
                    history[-1]["content"] = full_text
                    yield history, gr.update(visible=False), gr.update()
        if not full_text:
            res = agent_instance.invoke({"messages": lc_messages})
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
.gradio-container { max-width: 100% !important; width: 100% !important; padding: 0 !important; margin: 0 !important; }
.contain { max-width: 100% !important; padding: 2px !important; }
footer { display: none !important; }
"""

with gr.Blocks(title="Personal AI OS", css=custom_css) as demo:
    current_chat_id = gr.State(lambda: str(uuid.uuid4()))
    current_files = gr.State([])

    with gr.Sidebar(open=False):
        gr.Markdown("### Personal AI OS")
        new_btn = gr.Button("+ New Chat", variant="primary")
        chat_history_list = gr.Dropdown(label="Saved Chats (Tap to Open)", choices=get_chat_list(), interactive=True)

    with gr.Tabs():
        with gr.Tab("AI Chat"):
            chatbot = gr.Chatbot(height="78vh", show_label=False, container=False)
            with gr.Row(visible=False) as approval_row:
                app_btn = gr.Button("Approve Karein", variant="primary")
                rej_btn = gr.Button("Cancel Karein", variant="stop")

            msg = gr.MultimodalTextbox(
                placeholder="Message likhein ya '+' se Photo, Video, Audio, File upload karein...",
                file_count="multiple",
                show_label=False,
                container=False
            )

        with gr.Tab("My Agent Manager"):
            gr.Markdown("## My Agent Manager & Workflows")
            refresh_btn = gr.Button("Refresh Status", variant="secondary")
            dashboard_md = gr.Markdown(value=get_agent_dashboard)
            gr.Markdown("### Create New Background Sub-Agent")
            with gr.Row():
                ag_name = gr.Textbox(label="Agent Name (e.g. Research Bot)")
                ag_role = gr.Textbox(label="Agent Role & Workflow")
            add_ag_btn = gr.Button("Activate Sub-Agent", variant="primary")

    msg.submit(user_submit, [msg, chatbot], [msg, chatbot, current_files]).then(
        stream_reply, [chatbot, current_chat_id, current_files], [chatbot, approval_row, chat_history_list]
    )
    new_btn.click(new_chat, outputs=[current_chat_id, chatbot, chat_history_list])
    chat_history_list.change(load_chat, inputs=chat_history_list, outputs=[current_chat_id, chatbot])
    app_btn.click(approve_action, [chatbot, current_chat_id], [chatbot, approval_row])
    rej_btn.click(reject_action, [chatbot, current_chat_id], [chatbot, approval_row])
    refresh_btn.click(get_agent_dashboard, outputs=dashboard_md)
    add_ag_btn.click(add_agent_manual, [ag_name, ag_role], [dashboard_md, ag_name, ag_role])

demo.launch(server_name="0.0.0.0", server_port=7860)
