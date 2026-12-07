import os
import base64
import mimetypes
import subprocess
from supabase import create_client
from ddgs import DDGS
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from langgraph.prebuilt import create_react_agent

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()
sb = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL.startswith("https://") and SUPABASE_KEY else None

@tool
def web_search(query: str) -> str:
    """Taza khabar, current date, ya live internet data search karta hai."""
    try:
        with DDGS(timeout=5) as ddgs:
            results = list(ddgs.text(query, backend="lite", max_results=3))
            if not results:
                return "Koi fresh result nahi mila."
            return "\n".join([f"- {r.get('title')}: {r.get('body')}" for r in results])
    except Exception:
        return "Search abhi slow hai, apne knowledge se best jawab dein."

@tool
def save_memory(fact: str) -> str:
    """User ki important baatein ya pasand permanent database mein save karta hai."""
    if sb:
        try:
            sb.table("memories").insert({"fact": fact}).execute()
            return f"Memory saved: {fact}"
        except Exception as e:
            return f"Save error: {str(e)}"
    return "Database connected nahi hai."

@tool
def recall_memories() -> str:
    """Purani saari permanent memories nikalta hai."""
    if sb:
        try:
            res = sb.table("memories").select("fact").execute()
            rows = [r["fact"] for r in res.data]
            return "\n".join(rows) if rows else "Abhi koi purani memory nahi hai."
        except Exception as e:
            return f"Recall error: {str(e)}"
    return "Database connected nahi hai."

@tool
def install_github_skill(repo_url: str) -> str:
    """Public GitHub repo ko cloud par clone aur install karta hai."""
    repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    target_dir = f"./skills/{repo_name}"
    os.makedirs("./skills", exist_ok=True)
    if not os.path.exists(target_dir):
        subprocess.run(["git", "clone", repo_url, target_dir], check=True)
        req_file = os.path.join(target_dir, "requirements.txt")
        if os.path.exists(req_file):
            subprocess.run(["pip", "install", "-r", req_file], check=True)
    if sb:
        try:
            sb.table("custom_agents").upsert({"name": f"Skill: {repo_name}", "role": f"Active GitHub Skill ({repo_url})"}).execute()
        except Exception:
            pass
    return f"Skill '{repo_name}' successfully install aur active ho gayi hai!"

@tool
def create_sub_agent(agent_name: str, role_description: str) -> str:
    """Naya background sub-agent banata hai aur Agent Manager mein active karta hai."""
    if sb:
        try:
            sb.table("custom_agents").upsert({"name": agent_name, "role": f"[ACTIVE] {role_description}"}).execute()
            return f"Sub-Agent '{agent_name}' ban gaya hai aur background mein active hai!"
        except Exception as e:
            return f"Agent save error: {str(e)}"
    return "Database connected nahi hai."

def build_multimodal_message(text: str, file_paths: list):
    content_blocks = []
    if text:
        content_blocks.append({"type": "text", "text": text})
    for path in file_paths:
        mime_type, _ = mimetypes.guess_type(path)
        mime_type = mime_type or "application/octet-stream"
        try:
            with open(path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")
            if mime_type.startswith(("image/", "audio/", "video/")) or mime_type == "application/pdf":
                content_blocks.append({"type": "media", "mime_type": mime_type, "data": encoded})
            else:
                with open(path, "r", errors="ignore") as tf:
                    file_txt = tf.read()[:15000]
                content_blocks.append({"type": "text", "text": f"\n[Uploaded File Content]:\n{file_txt}"})
        except Exception as e:
            content_blocks.append({"type": "text", "text": f"\n[File read error: {str(e)}]"})
    return HumanMessage(content=content_blocks)

def build_master_agent(api_key: str):
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=api_key, temperature=0.3)
    tools = [web_search, save_memory, recall_memories, install_github_skill, create_sub_agent]
    
    system_prompt = (
        "Tum ek fast aur smart Multimodal Personal AI Chief of Staff ho. "
        "Normal baaton ka turant seedha jawab do. Zaroorat padne par 'save_memory', 'recall_memories', "
        "'web_search', 'install_github_skill', aur 'create_sub_agent' use karo."
    )
    return create_react_agent(llm, tools=tools, prompt=system_prompt)
