import os
import subprocess
import sqlite3
from ddgs import DDGS
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langgraph.prebuilt import create_react_agent

conn = sqlite3.connect("agent_memory.db", check_same_thread=False)
conn.execute("CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, fact TEXT)")
conn.execute("CREATE TABLE IF NOT EXISTS custom_agents (name TEXT PRIMARY KEY, role TEXT)")
conn.commit()

@tool
def web_search(query: str) -> str:
    """Internet par live aur latest updates search karta hai."""
    try:
        with DDGS(timeout=10) as ddgs:
            results = list(ddgs.text(query, backend="lite", max_results=4))
            if not results:
                return "Koi fresh result nahi mila, apne knowledge se best jawab dein."
            return "\n".join([f"- {r.get('title')}: {r.get('body')}" for r in results])
    except Exception:
        return "Live search abhi slow hai, apne latest knowledge se user ko best jawab dein."

@tool
def save_memory(fact: str) -> str:
    """User ki pasand, baatein, aur seekhe hue lessons hamesha ke liye yaad rakhta hai."""
    conn.execute("INSERT INTO memories (fact) VALUES (?)", (fact,))
    conn.commit()
    return f"Memory saved: {fact}"

@tool
def recall_memories() -> str:
    """Purani saari memories aur seekhe hue lessons nikalta hai."""
    rows = conn.execute("SELECT fact FROM memories").fetchall()
    return "\n".join([r[0] for r in rows]) if rows else "Abhi koi purani memory nahi hai."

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
    return f"Skill '{repo_name}' cloud par successfully install ho gayi hai!"

@tool
def create_sub_agent(agent_name: str, role_description: str) -> str:
    """Naya active agent banata hai aur save karta hai."""
    conn.execute("INSERT OR REPLACE INTO custom_agents (name, role) VALUES (?, ?)", (agent_name, role_description))
    conn.commit()
    return f"Naya Agent '{agent_name}' active ho gaya hai! Role: {role_description}"

def build_master_agent(api_key: str):
    llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=api_key, temperature=0.3)
    tools = [web_search, save_memory, recall_memories, install_github_skill, create_sub_agent]
    
    system_prompt = (
        "Tum ek smart Personal AI Assistant ho. "
        "Har chat se user ki pasand aur zaroorat seekh kar 'save_memory' se yaad rakho. "
        "Jawab dene se pehle 'recall_memories' check karo. "
        "Taza updates ke liye 'web_search' use karo. "
        "Agar user koi GitHub repo link de toh 'install_github_skill' use karo. "
        "Agar user naya agent banane ko kahe toh 'create_sub_agent' use karo."
    )
    return create_react_agent(llm, tools=tools, prompt=system_prompt)
