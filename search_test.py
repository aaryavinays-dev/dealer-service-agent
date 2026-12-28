import os
from dotenv import load_dotenv
from openai import OpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery

load_dotenv()
client = SearchClient(
    endpoint=os.getenv("SEARCH_ENDPOINT"),
    index_name="recalls",
    credential=DefaultAzureCredential(),
)

token_provider = get_bearer_token_provider(
    DefaultAzureCredential(), "https://ai.azure.com/.default"
)
embed_client = OpenAI(base_url=os.getenv("OPENAI_ENDPOINT"), api_key=token_provider)

question = input("Question: ")

print("\n=== KEYWORD SEARCH ===")
results = client.search(search_text=question, top=3, select=["id", "problem"])
for r in results:
    print(f"{r['id']} | {r['problem']} | score={r['@search.score']}")

response = embed_client.embeddings.create(
    model=os.getenv("EMBEDDING_DEPLOYMENT"),
    input=question,
)
vector_query = VectorizedQuery(
    vector=response.data[0].embedding,
    k_nearest_neighbors=3,
    fields="problem_vector",
)

print("\n=== VECTOR SEARCH ===")
results = client.search(search_text=None, vector_queries=[vector_query], select=["id", "problem"])
for r in results:
    print(f"{r['id']} | {r['problem']} | score={r['@search.score']}")
