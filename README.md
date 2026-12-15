# Dealer Service Recall Agent

## The problem
Dealership service teams often miss open safety recalls on their customers'
vehicles. Tracking which vehicles are affected, notifying owners, and booking
the repair is largely manual and hard to keep up with, so many recalls go
unrepaired. That leaves a safety risk on the road, and it leaves recall repair
work, which the manufacturer pays the dealer for, undone. This project draws on
my experience at FordDirect and my own research.

## What this agent will do
1. Find customer vehicles with open safety recalls
2. Explain each recall to service advisors, with sources
3. Draft outreach to owners and book service, with human approval

## Services by job
| Job | Service / model | Why |
|---|---|---|
| Chat | gpt-5.4-mini | Cheap and fast |
| Recall lookup (search done; tool call planned, Lab 3) | Model calls a tool; Azure AI Search over recall documents | Grounds answers in the actual recall documents |
| VIN format check (planned, Lab 3) | Plain Python, no model | Free, instant, exact |
| Read recall PDFs (planned, Lab 4) | Azure AI Document Intelligence | Pulls text and tables reliably |
| Voice (planned, Lab 5) | Azure AI Speech | Speech-to-text in, text-to-speech out |
| Read a photo (planned, Lab 6) | Multimodal GPT with vision, or Azure AI Vision | GPT with vision understands the whole photo (damage, labels); Azure AI Vision is cheaper when you only need the text |

## Engineering decisions
| Area | Choice | Why |
|---|---|---|
| Auth | Keyless (Entra ID via DefaultAzureCredential) | No API keys to leak or rotate; access is controlled with RBAC roles. |
| Model | gpt-5.4-mini, Standard (pay per token) | Traffic is low and unpredictable; PTU only pays off with steady high volume. |
| Search | Azure AI Search, Free tier | A few sample recalls only; upgrade when real data arrives. |
| Safety | Custom guardrail `recall-shield` (indirect prompt injection on) | DefaultV2 doesn't check for instructions hidden in documents. |
| Errors | Friendly customer message + dev log; retry only on 429 | Customers never see raw errors; 400/401/403/404 need a fix, not a retry. |
| Cost | $10/month budget alert | Tokens cost money; get warned before a surprise bill. |

**Known limitation:** retrieved recalls are currently added to the instructions, which the guardrail doesn't scan. A direct attack in user input is blocked (tested), but an injection hidden in a recall relies on the model's own training. Planned fix: pass search results as tool output (Lab 3 agent).

## How to run

**You need**
- Python 3.10+ and the Azure CLI, signed in with `az login` (the app uses keyless Entra ID auth, so there are no API keys)
- A Microsoft Foundry project with a chat model deployed (this repo uses `gpt-5.4-mini`)
- An Azure AI Search service with an index named `recalls`. Fields: `id` (key, string), `make`, `model`, `problem` (searchable strings), `year` (Int32). `upload_recalls.py` fills the index; it doesn't create it.
- An Application Insights resource, for tracing
- Roles for your account: **Azure AI User** on the Foundry project, and **Search Index Data Contributor** on the search service. Set the search service's API access control to role-based access (or both).

**Steps**
```bash
git clone https://github.com/aaryavinays-dev/dealer-service-agent
cd dealer-service-agent
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env, then fill in your values
az login
python upload_recalls.py         # loads data/sample_recalls.txt into the recalls index
python chat.py                   # ask a question; type quit to exit
```

Try: *"Is there an open recall on a 2021 Ford F-150?"*

The sample recalls are made up. One row contains a hidden prompt-injection line on purpose, to test the guardrail.

## Status
v3: chat loop with history, RAG over Azure AI Search, custom guardrail, friendly error handling.
