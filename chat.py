# 1. Import os, and load_dotenv from dotenv
import os
import openai
from dotenv import load_dotenv

# 2. Import DefaultAzureCredential and AIProjectClient
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.search.documents import SearchClient

# 3. Load the .env file
load_dotenv()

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

# 6. Create the project client (the front desk) with the endpoint and an ID card
project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())

# 7. Get the OpenAI client (room service) from the project
llm = project.get_openai_client()

def search_recalls(query):
    client = SearchClient(
    endpoint=os.getenv("SEARCH_ENDPOINT"),
    index_name="recalls",
    credential=DefaultAzureCredential(),
    )
    results = client.search(search_text=query, top=3)

    lines = []  
    for doc in results:  
        lines.append(f"{doc['id']}: {doc['make']} {doc['model']} {doc['year']} - {doc['problem']}")  
    return "\n".join(lines)



history = []
while True:
    text = input("You: ")
    if text.lower() in ["quit", "exit"]:
        break
    history.append({"role": "user", "content": text})       # user dict
    context = search_recalls(text)    # what did the user just type?
    turn_instructions = INSTRUCTIONS + "\n\nRecalls found:\n" + context
    try:
        response = llm.responses.create(model=deployment, instructions=turn_instructions, input=history)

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