import os
from dotenv import load_dotenv
from openai import OpenAI
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from azure.search.documents import SearchClient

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

docs = []
with open("data/sample_recalls.txt") as f:
    for line in f:
        if line.startswith("#") or not line.strip():
            continue                         # skip the header and empty lines
        make, model, year, recall_id, problem = [p.strip() for p in line.split("|")]   
        response = embed_client.embeddings.create(
            model=os.getenv("EMBEDDING_DEPLOYMENT"),
            input=problem,
        )
        docs.append({"id": recall_id, "make": make, "model": model,
                     "year": int(year), "problem": problem,
                     "problem_vector": response.data[0].embedding})                       
        
result = client.upload_documents(documents=docs)        
print(f"Uploaded {len(docs)} recalls")