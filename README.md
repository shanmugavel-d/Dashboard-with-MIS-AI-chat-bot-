# Sales Dashboard with Chatbot

A Streamlit app that shows sales performance (MTS) from a CSV file and answers questions about it using a local Ollama model. It is designed to run on your own computer.

## Features

- **Dashboard:** filters (District, ASM, SR, Brand, Product), KPIs, target tracker, performance table, this year vs last year, growth chart, funnel, tree and Excel download
- **Chatbot:** Total MTS grouped by one column, with table, chart and CSV download

## How it works

```
Dashboard: CSV -> dashboard_logic.py -> main.py
Chatbot:   Question -> Ollama -> csv_mcp_server.py -> cleaned CSV -> answer
```

## Files

| File | Purpose |
|---|---|
| `main.py` | Starts the app; Dashboard and Chatbot buttons |
| `dashboard_logic.py` | Data cleaning, calculations and charts |
| `chat_core.py` | Chatbot logic |
| `csv_mcp_server.py` | Gives the chatbot aggregated data only |
| `requirements.txt` | Python packages |
| `.env` | Your settings |
| `dashboard_data.csv` | Cleaned copy, created automatically |

## Requirements

- Windows with Python 3.12
- [Ollama](https://ollama.com) installed and running
- A sales CSV with these columns: `FY`, `Month_1`, `DISTRICT`, `TN_GT ASM`, `SR NAME`, `Brand`, `ProductX`, `Size Bucket`, `Total MTS`

## Setup

```powershell
cd "D:\Dashboard with chat bot"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull qwen3:4b
```

Create a file named `.env`:

```
ERP_CSV_PATH=D:\Dashboard with chat bot\GT test data sales.csv
ERP_MIN_GROUP_ROWS=5
ERP_MAX_GROUPS=100
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:4b
```

## Run

```powershell
.\.venv\Scripts\Activate.ps1
python -m streamlit run main.py --server.address 127.0.0.1
```

Open http://localhost:8501. Press `Ctrl+C` to stop. Restart after updating the CSV.

## Example questions

- Show DISTRICT-wise Total MTS
- Show SR NAME-wise Total MTS for FY 26-27
- Show Brand-wise Total MTS for Month Sep-26

## Data rules

- "This year" is the latest FY with sales; April to March.
- Target is last year's full year plus 10% (`TARGET_GROWTH`).
- Growth within +/-2% is shown as neutral (`NEUTRAL`).
- Rows without `FY` or `Month_1` are left out.
- The chatbot hides groups with fewer than 5 rows.

## Troubleshooting

| Error | Fix |
|---|---|
| `ModuleNotFoundError` | Activate `.venv`, then run `python -m pip install -r requirements.txt` |
| `CSV not found` / `FileNotFoundError` | Check `ERP_CSV_PATH` in `.env` |
| `No sales could be read` | Check the `FY`, `Month_1` and `Total MTS` values |
| `Application Control policy has blocked this file` | Ask your IT team to allow the file |
| Chatbot cannot connect | Start the Ollama app |

## Limitations

- The chatbot groups by one column at a time and does not remember earlier questions.
- AI text can be wrong. Check it against the table.
- Keep the CSV, `dashboard_data.csv` and `.env` private. Do not upload them to public repositories.

## 5. Privacy notes
- MCP uses stdio, so the MCP server is launched as a local child process.
- The MCP server exposes only two tools: a field dictionary and an aggregate summary.
- It does not expose arbitrary Python, SQL, file reads, or raw-row retrieval.
- Small groups are suppressed using a minimum contributing-row threshold.
- This is a baseline, not a formal privacy guarantee. Repeated overlapping queries can still leak information; add user authentication, role-based row filters, query auditing, and stronger disclosure controls before multi-user or production deployment.
- Keep Ollama bound to localhost. Do not expose its API or the MCP server to the internet.
- Do not send raw ERP records to web search or cloud LLM services.
