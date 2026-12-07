import os
import subprocess
from supabase import create_client
from ddgs import DDGS
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
sb = create_client(SUPABASE_URL, SUPABASE_KEY) if SUPABASE_URL and SUPABASE_KEY else None

@tool
def web_search(query: str) -> str:
    """Sirf tab use karein jab taza khabar, current date, ya live internet data chahiye ho."""
    try:
        with DDGS(timeout=6) as ddgs:
            results = list(ddgs.text(query, backend="lite", max_results=3))
            if not results:
                return "Koi fresh result nahi mila."
            return "\n".join([f"- {r.get('title')}: {r.get('body')}" for r in results])
    except Exception:
        return "Search slow hai, apne knowledge se best jawab dein."

@tool
def save_memory(fact: str) -> str:
    """User ki important personal baatein ya pasand permanent cloud database mein save karta hai."""
    if sb:
        sb.table("memories").insert({"fact": fact}).execute()
        return f"Memory permanently saved: {fact}"
    return "Database connected nahi hai."

@tool
def recall_memories() -> str:
    """Purani saari permanent memories nikalta hai."""
    if sb:
        res = sb.table("memories").select("fact").execute()
        rows = [r["fact"] for r in res.data]
        return "\n".join(rows) if rows else "Abhi koi purani memory nahi hai."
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
    return f"Skill '{repo_name}' successfully install ho gayi hai!"

@tool
def create_sub_agent(agent_name: str, role_description: str) -> str:
    """Naya active agent banata hai aur permanent database mein save karta hai."""
    if sb:
        sb.table("custom_agents").upsert({"name": agent_name, "role": role_description}).execute()
        return f"Naya Agent '{agent_name}' permanently active ho gaya hai!"
    return "Database connected nahi hai."

def build_master_agent(api_key: str):
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=api_key, temperature=0.3)
    tools = [web_search, save_memory, recall_memories, install_github_skill, create_sub_agent]
    
    system_prompt = (
        "Tum ek fast aur smart Personal AI Assistant ho. "
        "Normal baaton (jaise Hi, Hello, general sawal) ka turant seedha jawab do—har baat par tools mat chalao. "
        "Sirf jab user kuch yaad rakhne ko kahe tab 'save_memory' use karo, aur jab purana kuch puche tab 'recall_memories' use karo. "
        "Sirf latest news/data ke liye 'web_search' use karo."
    )
    return create_react_agent(llm, tools=tools, prompt=system_prompt)
