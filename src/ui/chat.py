import logging
import os
from dotenv import load_dotenv
from typing import List, Dict
from autogen import AssistantAgent, UserProxyAgent
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery
from azure.core.credentials import AzureKeyCredential

# Add Logger
logger = logging.getLogger(__name__)

load_dotenv(override=True)

chat_history: List[Dict] = []


def initialize_azure_search_client():
    """Initialize Azure Cognitive Search client for semantic search."""
    search_endpoint = os.getenv("AZURE_SEARCH_ENDPOINT")
    search_key = os.getenv("AZURE_SEARCH_KEY")
    search_index = os.getenv("AZURE_SEARCH_INDEX", "employee-handbook")
    
    if not search_endpoint or not search_key:
        logger.warning("Azure Search credentials not configured")
        return None
    
    client = SearchClient(
        endpoint=search_endpoint,
        index_name=search_index,
        credential=AzureKeyCredential(search_key)
    )
    return client


def search_knowledge_base(query: str, top_k: int = 5):
    """Search the employee handbook knowledge base."""
    try:
        search_client = initialize_azure_search_client()
        if not search_client:
            return []
        
        results = search_client.search(
            search_text=query,
            top=top_k
        )
        
        documents = []
        for result in results:
            documents.append({
                "title": result.get("title"),
                "content": result.get("content"),
                "score": result.get("@search.score")
            })
        return documents
    except Exception as e:
        logger.error(f"Error searching knowledge base: {e}")
        return []


async def process_message(user_input: str) -> Dict:
    """Process user message with AutoGen agent."""
    
    # Add to chat history
    chat_history.append({"role": "user", "content": user_input})
    
    try:
        # Configure AutoGen agent for chat
        config_list = [
            {
                "model": os.getenv("AZURE_OPENAI_MODEL", "gpt-4"),
                "api_key": os.getenv("AZURE_OPENAI_API_KEY"),
                "base_url": os.getenv("AZURE_OPENAI_ENDPOINT"),
                "api_type": "azure",
                "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
            }
        ]
        
        # Search knowledge base for context
        context_docs = search_knowledge_base(user_input)
        context = "\n".join([f"- {doc['title']}: {doc['content']}" for doc in context_docs])
        
        system_message = f"""You are a helpful HR assistant. Use the following context from the employee handbook to answer questions:

{context}

Be professional and helpful in your responses."""
        
        # Create assistant agent
        assistant = AssistantAgent(
            name="HR_Assistant",
            system_message=system_message,
            llm_config={"config_list": config_list}
        )
        
        # Create user proxy
        user_proxy = UserProxyAgent(
            name="User",
            human_input_mode="NEVER",
        )
        
        # Generate response
        response = await user_proxy.a_initiate_chat(
            recipient=assistant,
            message=user_input,
            max_consecutive_auto_reply=1,
        )
        
        result = {
            "response": response,
            "sources": context_docs
        }
        
        chat_history.append({"role": "assistant", "content": str(response)})
        return result
        
    except Exception as e:
        logger.error(f"Error processing message: {e}")
        error_response = {
            "response": f"Error: {str(e)}",
            "sources": []
        }
        chat_history.append({"role": "assistant", "content": str(error_response)})
        return error_response


def reset_chat_history():
    """Reset the chat history."""
    global chat_history
    chat_history = []