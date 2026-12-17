# 1. Import os, and load_dotenv from dotenv

# configure_azure_monitor(connection_string=os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")) #
from opentelemetry import trace
import os
import time
import openai
from dotenv import load_dotenv

# 2. Import DefaultAzureCredential and AIProjectClient
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.search.documents import SearchClient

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
Keep answers to 6 lines or fewer."""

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

def search_recalls(query):
    results = search_client.search(search_text=query, top=3)

    lines = []  
    for doc in results:  
        lines.append(f"{doc['id']}: {doc['make']} {doc['model']} {doc['year']} - {doc['problem']}")  
    return "\n".join(lines)

def call_model(instructions):
    for attempt in range(3):
        try:
         return llm.responses.create(model=deployment, instructions=instructions, input=history)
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
        history.append({"role": "user", "content": text})       # user dict
        with tracer.start_as_current_span("search_recalls"):
            context = search_recalls(text)    # what did the user just type?
        turn_span.set_attribute("recalls.found", bool(context))
        turn_instructions = INSTRUCTIONS + "\n\nRecalls found:\n" + context
        
        try:
            with tracer.start_as_current_span("model_call"):
             response = call_model(turn_instructions)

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
            history.pop()        # undo the user message
            continue             # back to "You:"
        print(response.output_text)
        print(f"Tokens in: {response.usage.input_tokens}, out: {response.usage.output_tokens}, total: {response.usage.total_tokens}")                 # the bot's answer
        history.append({"role":"assistant", "content": response.output_text})          # assistant dict