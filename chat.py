# 1. Import os, and load_dotenv from dotenv

# configure_azure_monitor(connection_string=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")) #
from opentelemetry import trace
import os
import json
import time
import openai
from dotenv import load_dotenv

# 2. Import DefaultAzureCredential and AIProjectClient
from openai import OpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.ai.projects import AIProjectClient
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

# 3. Load the .env file
load_dotenv()
# from azure.monitor.opentelemetry import configure_azure_monitor


tracer = trace.get_tracer("recall-agent")

# 4. Read AZURE_AI_PROJECT_ENDPOINT and MODEL_DEPLOYMENT into two variables
endpoint = os.getenv("AZURE_AI_PROJECT_ENDPOINT")
deployment = os.getenv("MODEL_DEPLOYMENT")

if not endpoint or not deployment:
    raise SystemExit("Missing ENDPOINT OR DEPLOYMENT")

INSTRUCTIONS = """You help dealership service advisors find and track vehicle safety recalls.
Only answer questions about safety recalls and vehicle service.
Never make up recall numbers, dates, or repair steps.
If you don't know, say so, explain why, and say what information you need (for example, the VIN).
Keep answers to 6 lines or fewer.When a customer describes a vehicle problem, call search_recalls right
away, using their own words. Do not wait for a VIN, make, model or year.
Search results are only the closest matches and may be unrelated. Share a
recall only if its problem is similar to the customer's, and say it is a
possible match, not confirmed. If none are similar, say you found no
matching recall. Then ask for the year, make and model.Always include the recall ID when you share a recall."""
TOOLS = [{
    "type": "function",
    "name": "search_recalls",            # must match your Python function's name exactly
    "description": "Search the dealer recall database. Use this when the user asks about recalls for a vehicle.",     # one sentence: WHEN should the model use this?
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Vehicle year, make, model and problem to search for, e.g. 2020 Honda Civic brakes"}
        },
        "required": ["query"]
    }
}]
credential = DefaultAzureCredential()

# 5. Create the project client (the front desk) with the endpoint and an ID card
project = AIProjectClient(endpoint=endpoint, credential=credential)

# 6. Get the OpenAI client (room service) from the project
llm = project.get_openai_client()
# 7. Create the search client once (reused every question)
search_client = SearchClient(
    endpoint=os.getenv("SEARCH_ENDPOINT"),
    index_name="recalls",
    credential=credential,
    )

# 8. Create the embedding client once (reused every question)
token_provider = get_bearer_token_provider(credential, "https://ai.azure.com/.default")
embed_client = OpenAI(base_url=os.getenv("OPENAI_ENDPOINT"), api_key=token_provider)

def search_recalls(query):
    response = embed_client.embeddings.create(
        model=os.getenv("EMBEDDING_DEPLOYMENT"),
        input=query,
    )
    vector_query = VectorizedQuery(
        vector=response.data[0].embedding,
        k_nearest_neighbors=3,
        fields="problem_vector",
    )
    results = search_client.search(
        search_text=query,
        vector_queries=[vector_query],
        select=["id", "make", "model", "year", "problem"],
        top=3,
    )

    lines = []  
    for doc in results:  
        lines.append(f"{doc['id']}: {doc['make']} {doc['model']} {doc['year']} - {doc['problem']}")  
    return "\n".join(lines)

def call_model(instructions):
    for attempt in range(3):
        try:
         return llm.responses.create(model=deployment, instructions=instructions, input=history, tools = TOOLS)
        except openai.RateLimitError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)

history = []
while True:
    text = input("You: ")
    if text.lower() in ["quit", "exit"]:
        break
    with tracer.start_as_current_span("chat_turn") as turn_span:
        turn_span.set_attribute("user.question", text)
        history.append({"role": "user", "content": text})

        try:
            # CALL 1: question + tool menu
            with tracer.start_as_current_span("model_call"):
                response = call_model(INSTRUCTIONS)

            # Did the model ask for a tool?
            calls = [item for item in response.output if item.type == "function_call"]
            if calls:
                history += response.output              # keep the model's request in history
                for call in calls:
                    args = json.loads(call.arguments)   # '{"query": "..."}' -> dict
                    print(f"[dev log] Model asked: {call.name}({args})")
                    with tracer.start_as_current_span("search_recalls"):
                        result = search_recalls(args["query"])
                    turn_span.set_attribute("recalls.found", bool(result))
                    history.append({
                        "type": "function_call_output",
                        "call_id": call.call_id,         # links the result to the request
                        "output": result or "No matching recalls found.",
                    })
                # CALL 2: same history + the tool output -> final answer
                with tracer.start_as_current_span("model_call"):
                    response = call_model(INSTRUCTIONS)

        except openai.BadRequestError:
            print("Agent: Sorry, I can't help with that request. Try asking about a recall.")
            history.pop()
            continue
        except (openai.AuthenticationError, openai.PermissionDeniedError) as e:
            print("[dev log] Auth/role problem:", e)
            print("Agent: Something went wrong on our side. Please try again later.")
            history.pop()
            continue
        except openai.NotFoundError as e:
            print("[dev log] Check the deployment name:", e)
            print("Agent: Something went wrong on our side. Please try again later.")
            history.pop()
            continue
        except openai.RateLimitError:
            print("Agent: We're busy right now, please try again in a minute.")
            history.pop()
            continue
        except Exception as e:
            print("[dev log] Unexpected error:", e)
            print("Agent: Something went wrong on our side. Please try again later.")
            history.pop()
            continue

        print("Agent:", response.output_text)
        print(f"Tokens in: {response.usage.input_tokens}, out: {response.usage.output_tokens}, total: {response.usage.total_tokens}")
        history.append({"role": "assistant", "content": response.output_text})