import gradio as gr
from agent_engine import build_master_agent

agent_instance = None
pending_command = ""

def set_api_key(api_key):
    global agent_instance
    if not api_key.strip():
        return "Pehle apni free Gemini API key daalein."
    agent_instance = build_master_agent(api_key.strip())
    return "API Key save ho gayi! Ab neeche chat mein baat karein."

def chat_fn(message, history):
    global pending_command
    if agent_instance is None:
        return "Upar box mein apni free **Gemini API Key** daal kar **Save Key** dabayein.", gr.update(visible=False)
    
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
    history.append((f"Approved: {pending_command}", res["messages"][-1].content))
    pending_command = ""
    return history, gr.update(visible=False)

def reject_action(history):
    global pending_command
    history.append((f"Rejected: {pending_command}", "Action cancel kar diya gaya hai."))
    pending_command = ""
    return history, gr.update(visible=False)

with gr.Blocks(theme=gr.themes.Soft(), title="Personal AI Assistant") as demo:
    gr.Markdown("## Personal AI Assistant (Memory + Live Search + GitHub Skills)")
    with gr.Row():
        api_box = gr.Textbox(label="Free Gemini API Key", type="password", placeholder="AIzaSy...", scale=4)
        save_btn = gr.Button("Save Key", variant="primary", scale=1)
    status_txt = gr.Markdown("")
    save_btn.click(set_api_key, inputs=api_box, outputs=status_txt)

    chatbot = gr.Chatbot(height=420)
    with gr.Row(visible=False) as approval_row:
        app_btn = gr.Button("Approve Karein", variant="primary")
        rej_btn = gr.Button("Cancel Karein", variant="stop")

    msg = gr.Textbox(placeholder="Apna command likhein, naya agent banayein, ya GitHub link paste karein...", show_label=False)
    
    def user_submit(user_msg, history):
        history = history + [(user_msg, None)]
        return "", history

    def bot_reply(history):
        user_msg = history[-1][0]
        reply, row_vis = chat_fn(user_msg, history)
        history[-1][1] = reply
        return history, row_vis

    msg.submit(user_submit, [msg, chatbot], [msg, chatbot]).then(bot_reply, chatbot, [chatbot, approval_row])
    app_btn.click(approve_action, chatbot, [chatbot, approval_row])
    rej_btn.click(reject_action, chatbot, [chatbot, approval_row])

demo.launch(server_name="0.0.0.0", server_port=7860)
