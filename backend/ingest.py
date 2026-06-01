import os
from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader, DirectoryLoader, TextLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_weaviate.vectorstores import WeaviateVectorStore
import weaviate
from weaviate.auth import AuthApiKey

load_dotenv()

def get_weaviate_client():
    return weaviate.connect_to_wcs(
        cluster_url=os.getenv("WEAVIATE_URL"),
        auth_credentials=AuthApiKey(os.getenv("WEAVIATE_API_KEY")),
    )

def load_documents(data_dir: str = "../data/sample_docs"):
    """Load all PDFs and text files from the data directory."""
    documents = []

    # Load PDFs
    pdf_loader = DirectoryLoader(
        data_dir,
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
        silent_errors=True
    )
    documents.extend(pdf_loader.load())

    # Load text files
    txt_loader = DirectoryLoader(
        data_dir,
        glob="**/*.txt",
        loader_cls=TextLoader,
        silent_errors=True
    )
    documents.extend(txt_loader.load())

    print(f"Loaded {len(documents)} document pages")
    return documents

def chunk_documents(documents):
    """Split documents into chunks — this is critical for good retrieval."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=512,        # ~512 tokens per chunk
        chunk_overlap=64,      # overlap prevents cutting context mid-sentence
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    print(f"Created {len(chunks)} chunks")
    return chunks

def ingest(data_dir: str = "../data/sample_docs"):
    """Full ingestion pipeline: load → chunk → embed → store."""
    client = get_weaviate_client()

    try:
        documents = load_documents(data_dir)

        if not documents:
            print("No documents found. Add PDFs or .txt files to data/sample_docs/")
            return

        chunks = chunk_documents(documents)

        embeddings = OpenAIEmbeddings(
            model="text-embedding-3-large",
            openai_api_key=os.getenv("OPENAI_API_KEY")
        )

        print("Embedding and uploading to Weaviate... (this may take a minute)")

        vectorstore = WeaviateVectorStore.from_documents(
            documents=chunks,
            embedding=embeddings,
            client=client,
            index_name="SupportDoc",    # collection name in Weaviate
            text_key="text",
        )

        print("✅ Ingestion complete! Documents are live in Weaviate.")

    finally:
        client.close()

if __name__ == "__main__":
    ingest()