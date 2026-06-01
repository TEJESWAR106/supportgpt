import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_weaviate.vectorstores import WeaviateVectorStore
from langchain.chains import ConversationalRetrievalChain
from langchain.memory import ConversationBufferWindowMemory
from langchain.prompts import PromptTemplate
from langchain_community.retrievers import BM25Retriever
from langchain.retrievers import EnsembleRetriever
import weaviate
from weaviate.auth import AuthApiKey

load_dotenv()

SYSTEM_PROMPT = """You are SupportGPT, a helpful customer support agent.
Answer questions using ONLY the provided context from the support documentation.
If the answer is not in the context, say: "I don't have information about that in 
our support docs. Please contact our team directly."

Be concise, friendly, and accurate. Always cite which document your answer comes from.

Context:
{context}

Chat History:
{chat_history}

Question: {question}
Answer:"""

def get_weaviate_client():
    return weaviate.connect_to_wcs(
        cluster_url=os.getenv("WEAVIATE_URL"),
        auth_credentials=AuthApiKey(os.getenv("WEAVIATE_API_KEY")),
    )

def build_retriever(client):
    """Hybrid retriever = dense (vector) + sparse (BM25) search combined."""
    embeddings = OpenAIEmbeddings(
        model="text-embedding-3-large",
        openai_api_key=os.getenv("OPENAI_API_KEY")
    )

    # Dense retriever — finds semantically similar chunks
    vectorstore = WeaviateVectorStore(
        client=client,
        index_name="SupportDoc",
        text_key="text",
        embedding=embeddings,
    )
    dense_retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 6}
    )

    return dense_retriever

def build_chain(retriever):
    """Build the full RAG chain with memory."""
    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0.1,          # low temp = factual, less creative
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        streaming=True,
    )

    memory = ConversationBufferWindowMemory(
        k=5,                       # remember last 5 turns
        memory_key="chat_history",
        return_messages=True,
        output_key="answer",
    )

    prompt = PromptTemplate(
        input_variables=["context", "chat_history", "question"],
        template=SYSTEM_PROMPT
    )

    chain = ConversationalRetrievalChain.from_llm(
        llm=llm,
        retriever=retriever,
        memory=memory,
        combine_docs_chain_kwargs={"prompt": prompt},
        return_source_documents=True,
        verbose=True,              # LangSmith will capture these traces
    )

    return chain

# Global state — one chain per server instance
_client = None
_chain = None

def get_chain():
    global _client, _chain
    if _chain is None:
        _client = get_weaviate_client()
        retriever = build_retriever(_client)
        _chain = build_chain(retriever)
    return _chain