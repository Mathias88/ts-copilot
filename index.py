import os
from dotenv import load_dotenv
from rich import print as dump
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent

load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

model = ChatOpenAI(model="gpt-4o-mini", temperature=0.9, openai_api_key=OPENAI_API_KEY)

agent = create_agent(
    model=model,
    system_prompt="You are a helpful assistant that provides information about the weather.",
)

prompt = "What is the weather like today in New York City?"

dump(agent.invoke({"message": [{"role": "user", "content": prompt}]}))
