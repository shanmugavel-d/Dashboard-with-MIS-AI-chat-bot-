import asyncio
import json
import os
import re
import sys
from pathlib import Path

import ollama
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv(override=True)

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
SERVER_FILE = str(Path(__file__).with_name("csv_mcp_server.py"))

PLANNER_PROMPT = """You are a private ERP sales data analyst.
Call summarize_sales once to get the figures for the question.
The only metric is "Total MTS". Add filters only when the user asks."""

ANSWER_PROMPT = """Answer the question in 2 to 4 short sentences using only
the JSON data given. Unit is MTS. Do not calculate new totals or percentages.
Do not invent anything. The first row in data is the highest.
If groups_suppressed is above 0, say some small groups are hidden."""


async def ask(question: str) -> dict:
    client = ollama.AsyncClient(host=OLLAMA_HOST)
    server = StdioServerParameters(
        command=sys.executable, args=[SERVER_FILE], env=os.environ.copy()
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            tools = [
                {"type": "function", "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.inputSchema}}
                for t in listed.tools if t.name == "summarize_sales"
            ]
            messages = [
                {"role": "system", "content": PLANNER_PROMPT},
                {"role": "user", "content": question},
            ]
            payload = None
            last_error = "The model did not request any data."

            for _ in range(3):
                reply = (await client.chat(
                    model=MODEL, messages=messages, tools=tools,
                    options={"temperature": 0},
                )).message
                messages.append(reply)
                if not reply.tool_calls:
                    break

                for call in reply.tool_calls:
                    if call.function.name != "summarize_sales":
                        text = "Rejected: unknown tool."
                    else:
                        result = await session.call_tool(
                            call.function.name, call.function.arguments or {}
                        )
                        text = "\n".join(
                            c.text for c in result.content
                            if getattr(c, "text", None)
                        )
                    try:
                        data = json.loads(text)
                    except json.JSONDecodeError:
                        data = {"error": text}

                    if data.get("status") == "success":
                        payload = data
                        break
                    last_error = data.get("error") or data.get("message") or text
                    messages.append({
                        "role": "tool",
                        "tool_name": call.function.name,
                        "content": text[:4000],
                    })
                if payload:
                    break

    if not payload:
        return {"error": last_error}

    summary = (await client.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": ANSWER_PROMPT},
            {"role": "user", "content":
                f"Question: {question}\nData: {json.dumps(payload)}"},
        ],
        options={"temperature": 0},
    )).message.content
    payload["answer"] = re.sub(
        r"<think>.*?</think>", "", summary or "", flags=re.DOTALL
    ).strip()
    return payload


def run_question(question: str) -> dict:
    # Windows needs the Proactor loop to start the MCP server process.
    factory = asyncio.ProactorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(ask(question))


def show(result: dict, key: str) -> None:
    if "error" in result:
        st.error(f"No data found. {result['error']}")
        return
    group, metric = result["group_by"], result["metric"]
    table = pd.DataFrame(result["data"]).rename(columns={"total": metric})

    st.write(result["answer"])
    filters = ", ".join(f"{k} = {v}" for k, v in result["filters_applied"].items())
    st.caption(f"Filters used: {filters or 'none'}. "
               "The table is calculated from your CSV; check the text against it.")
    st.dataframe(table, hide_index=True, use_container_width=True)
    st.bar_chart(table, x=group, y=metric)
    st.download_button(
        "Download CSV", table.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{group}_total_mts.csv", mime="text/csv", key=key,
    )


st.set_page_config(page_title="Sales assistant", layout="centered")
st.title("Sales assistant")
st.caption(f"Runs on this computer with {MODEL}.")

if "history" not in st.session_state:
    st.session_state.history = []

for i, (question, result) in enumerate(st.session_state.history):
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        show(result, key=f"download_{i}")

question = st.chat_input("Example: Show DISTRICT-wise Total MTS for FY 25-26")
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        with st.spinner("Reading your data..."):
            try:
                result = run_question(question)
            except Exception as exc:
                result = {"error": f"{type(exc).__name__}: {exc}. "
                                   "Check that Ollama is running."}
        show(result, key=f"download_{len(st.session_state.history)}")
    st.session_state.history.append((question, result))