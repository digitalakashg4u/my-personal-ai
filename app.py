import os
import gradio as gr
from agent_engine import build_master_agent

api_key = os.environ.get("GEMINI_API_KEY", "")
agent_instance = build_master_agent(api_key) if api_key else None
pending_command = ""

def chat_fn(message):
    global pending_command
    if agent_instance is None:
        return "Render ke Environment mein `GEMINI_API_KEY` set nahi hai.", gr.update(visible=False)
    
    if any(word in message.lower() for word in ["install", "delete", "send", "deploy"]):
        pending_command = message
        return f"**Approval Zaroori Hai:** Kya aap is action ko approve karte hain?\n\n`{message}`", gr.update(visible=True)
    
    res = agent_instance.invoke({"messages": [("user", message)]})
    return res["messages"][-1].content, gr.update(visible=False)

def approve_action(history):
    global pending_command
    if not pending_command or agent_instance is None:
        return history, gr.update(visible=False)
    res = agent_instance.invoke({"messages": [("user", pending_command)]})
    history.append({"role": "user", "content": f"Approved: {pending_command}"})
    history.append({"role": "assistant", "content": res["messages"][-1].content})
    pending_command = ""
    return history, gr.update(visible=False)

def reject_action(history):
    global pending_command
    history.append({"role": "user", "content": f"Rejected: {pending_command}"})
    history.append({"role": "assistant", "content": "Action cancel kar diya gaya hai."})
    pending_command = ""
    return history, gr.update(visible=False)

with gr.Blocks(title="Personal AI Assistant") as demo:
    gr.Markdown("## Personal AI Assistant")
    chatbot = gr.Chatbot(height=480)
    with gr.Row(visible=False) as approval_row:
        app_btn = gr.Button("Approve Karein", variant="primary")
        rej_btn = gr.Button("Cancel Karein", variant="stop")

    msg = gr.Textbox(placeholder="Apna command likhein, naya agent banayein, ya GitHub link paste karein...", show_label=False)
    
    def user_submit(user_msg, history):
        if history is None:
            history = []
        history.append({"role": "user", "content": user_msg})
        return "", history

    def bot_reply(history):
        user_msg = history[-1]["content"]
        reply, row_vis = chat_fn(user_msg)
        history.append({"role": "assistant", "content": reply})
        return history, row_vis

    msg.submit(user_submit, [msg, chatbot], [msg, chatbot]).then(bot_reply, chatbot, [chatbot, approval_row])
    app_btn.click(approve_action, chatbot, [chatbot, approval_row])
    rej_btn.click(reject_action, chatbot, [chatbot, approval_row])

demo.launch(server_name="0.0.0.0", server_port=7860)
