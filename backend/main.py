import os
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import shutil
import tempfile
from rag_pipeline import get_chain
from ingest import ingest

load_dotenv()

app = FastAPI(title="SupportGPT API", version="1.0.0")

# Allow frontend to call this backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],          # tighten this in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    answer: str
    sources: list[str]

@app.get("/health")
def health():
    return {"status": "ok", "service": "SupportGPT"}

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Main chat endpoint — takes a question, returns an answer with sources."""
    try:
        chain = get_chain()

        result = chain.invoke({"question": request.message})

        # Extract source filenames for citation
        sources = []
        if result.get("source_documents"):
            for doc in result["source_documents"]:
                source = doc.metadata.get("source", "Unknown")
                filename = source.split("/")[-1]
                if filename not in sources:
                    sources.append(filename)

        return ChatResponse(
            answer=result["answer"],
            sources=sources[:3]    # show top 3 sources max
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/ingest")
async def ingest_file(file: UploadFile = File(...)):
    """Upload a PDF or text file to add to the knowledge base."""
    allowed_types = ["application/pdf", "text/plain"]
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only PDF and .txt files supported")

    with tempfile.TemporaryDirectory() as tmpdir:
        filepath = os.path.join(tmpdir, file.filename)
        with open(filepath, "wb") as f:
            shutil.copyfileobj(file.file, f)

        ingest(data_dir=tmpdir)

    return {"message": f"✅ {file.filename} ingested successfully"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)