import os
import chainlit as cl
from agent_engine import build_master_agent

@cl.on_chat_start
async def start():
    settings = await cl.ChatSettings(
        [
            cl.input_widget.TextInput(
                id="API_KEY",
                label="Apni Free Gemini API Key Daalein",
                initial=os.environ.get("GEMINI_API_KEY", ""),
            )
        ]
    ).send()

    api_key = settings.get("API_KEY") or os.environ.get("GEMINI_API_KEY")
    if api_key:
        cl.user_session.set("agent", build_master_agent(api_key))
        await cl.Message(content="**Personal AI Assistant Ready!** Main search, memory, GitHub skills, aur naye agents banane ke liye taiyar hoon.").send()
    else:
        await cl.Message(content="Chat box ke paas **Settings (Gear) icon** par tap karein aur apni **Gemini API Key** paste karein.").send()

@cl.on_settings_update
async def setup_agent(settings):
    api_key = settings.get("API_KEY")
    if api_key:
        cl.user_session.set("agent", build_master_agent(api_key))
        await cl.Message(content="API Key save ho gayi! Ab aap mujhse baat kar sakte hain.").send()

@cl.on_message
async def main(message: cl.Message):
    agent = cl.user_session.get("agent")
    if not agent:
        await cl.Message(content="Pehle Settings icon par click karke apni Gemini API key daalein.").send()
        return

    if any(word in message.content.lower() for word in ["install", "delete", "send", "deploy"]):
        res = await cl.AskActionMessage(
            content=f"Kya aap is action ko approve karte hain: **{message.content}**?",
            actions=[
                cl.Action(name="approve", payload={"value": "yes"}, label="Approve Karein"),
                cl.Action(name="reject", payload={"value": "no"}, label="Cancel Karein"),
            ],
        ).send()
        if not res or res.get("payload", {}).get("value") != "yes":
            await cl.Message(content="Action cancel kar diya gaya hai.").send()
            return

    response = await agent.ainvoke({"messages": [("user", message.content)]})
    final_reply = response["messages"][-1].content
    await cl.Message(content=final_reply).send()
