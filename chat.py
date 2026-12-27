import asyncio
import json
import os
import sys
from typing import Any

import ollama
from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

load_dotenv()

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:1.7b")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")

SYSTEM_PROMPT = """
You are a private ERP sales data analyst.
Use the available MCP tools to answer questions about the loaded CSV.
Never invent figures. If a required field is unavailable, say so.
Only use approved dimensions and metrics returned by get_data_dictionary.
Do not ask for or attempt to retrieve raw rows, personal data, credentials,
or unrestricted file/database access. Explain filters and calculations.
The MCP server returns aggregated data and may suppress small groups.
If groups are suppressed, disclose that in your answer.
Keep answers concise and show units where known.
"""

def tool_result_to_text(result: Any) -> str:
    parts = []
    for item in getattr(result, "content", []) or []:
        if getattr(item, "text", None):
            parts.append(item.text)
    if getattr(result, "isError", False):
        return "MCP tool error: " + "\n".join(parts)
    return "\n".join(parts) if parts else json.dumps(
        getattr(result, "structuredContent", None) or {},
        ensure_ascii=False,
        default=str
    )

async def main():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["csv_mcp_server.py"],
        env=os.environ.copy()
    )

    client = ollama.AsyncClient(host=OLLAMA_HOST)

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            mcp_tools = await session.list_tools()

            # Convert MCP tool schemas into Ollama function tools.
            ollama_tools = []
            for tool in mcp_tools.tools:
                ollama_tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description or "",
                        "parameters": tool.inputSchema
                    }
                })

            print(f"Private ERP assistant ready | model={MODEL}")
            print("Type 'exit' to quit.\n")

            while True:
                question = input("You: ").strip()
                if question.lower() in {"exit", "quit"}:
                    break
                if not question:
                    continue

                messages = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question}
                ]

                # Bound the number of tool round-trips per question.
                for _ in range(4):
                    response = await client.chat(
                        model=MODEL,
                        messages=messages,
                        tools=ollama_tools,
                        stream=False
                    )
                    assistant_message = response.message
                    messages.append(assistant_message)

                    calls = assistant_message.tool_calls or []
                    if not calls:
                        print("\nAssistant:", assistant_message.content, "\n")
                        break

                    for call in calls:
                        name = call.function.name
                        arguments = call.function.arguments or {}

                        # Only tools actually advertised by the MCP server can run.
                        allowed_names = {t.name for t in mcp_tools.tools}
                        if name not in allowed_names:
                            tool_text = "Rejected: tool is not exposed by the MCP server."
                        else:
                            try:
                                result = await session.call_tool(name, arguments)
                                tool_text = tool_result_to_text(result)
                            except Exception as exc:
                                tool_text = f"Tool execution failed: {type(exc).__name__}"

                        messages.append({
                            "role": "tool",
                            "tool_name": name,
                            "content": tool_text[:12000]
                        })
                else:
                    print("\nAssistant: I reached the tool-call limit. Please narrow the question.\n")

if __name__ == "__main__":
    asyncio.run(main())
