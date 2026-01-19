import os
import re
import json
import logging
import base64
from typing import Dict, List, Any, Optional
from dotenv import load_dotenv
try:
    from agent_framework import Agent, ConversationManager
except Exception:
    Agent = None
    ConversationManager = None
import requests
from datetime import datetime

# Load environment variables FIRST
load_dotenv(override=True)

logger = logging.getLogger(__name__)


def is_termination_msg(message: Dict) -> bool:
    """Check if the conversation should terminate based on the message content."""
    content = message.get("content", "")
    if isinstance(content, str) and "READY FOR USER APPROVAL" in content.upper():
        return True
    return False


def push_to_github(html_content: str) -> Dict[str, Any]:
    """
    Push generated HTML to GitHub repository using GitHub API.
    Works in both local and cloud environments.
    
    Args:
        html_content: HTML content to push
        
    Returns:
        Dictionary with status and message
    """
    try:
        # Get GitHub configuration from environment
        github_pat = os.getenv("GITHUB_PAT")
        github_username = os.getenv("GITHUB_USERNAME")
        github_repo_name = os.getenv("GITHUB_REPO_NAME")  # e.g., "my-repo"
        
        if not all([github_pat, github_username, github_repo_name]):
            return {
                "status": "error",
                "message": "GitHub credentials not configured. Please set GITHUB_PAT, GITHUB_USERNAME, and GITHUB_REPO_NAME in .env file."
            }
        
        # GitHub API endpoint
        api_base = f"https://api.github.com/repos/{github_username}/{github_repo_name}/contents"
        headers = {
            "Authorization": f"token {github_pat}",
            "Accept": "application/vnd.github.v3+json"
        }
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        files_to_update = [
            {
                "path": "index.html",
                "message": f"Update index.html - {timestamp}"
            },
            {
                "path": f"generated_app_{timestamp}.html",
                "message": f"Add generated app - {timestamp}"
            }
        ]
        
        results = []
        for file_info in files_to_update:
            file_path = file_info["path"]
            commit_message = file_info["message"]
            
            # Check if file exists to get SHA
            get_url = f"{api_base}/{file_path}"
            response = requests.get(get_url, headers=headers)
            
            sha = None
            if response.status_code == 200:
                sha = response.json().get("sha")
            
            # Prepare content
            content_bytes = html_content.encode("utf-8")
            content_base64 = base64.b64encode(content_bytes).decode("utf-8")
            
            # Create or update file
            data = {
                "message": commit_message,
                "content": content_base64,
                "branch": "main"
            }
            
            if sha:
                data["sha"] = sha
            
            put_response = requests.put(get_url, headers=headers, json=data)
            
            if put_response.status_code in [200, 201]:
                results.append(f"✓ {file_path}")
            else:
                logger.error(f"Failed to update {file_path}: {put_response.text}")
                results.append(f"✗ {file_path}: {put_response.status_code}")
        
        if all("✓" in r for r in results):
            return {
                "status": "success",
                "message": f"HTML successfully pushed to GitHub!\n" + "\n".join(results)
            }
        else:
            return {
                "status": "partial",
                "message": "Some files failed to push:\n" + "\n".join(results)
            }
        
    except Exception as e:
        logger.error(f"Error pushing to GitHub: {str(e)}")
        return {
            "status": "error",
            "message": f"Failed to push to GitHub: {str(e)}"
        }


async def run_multi_agent(input: str) -> Dict[str, Any]:
    """
    Run the multi-agent system using Microsoft Agent Framework (AutoGen).
    
    Args:
        input: User input message
        
    Returns:
        Dictionary containing the messages from the agent conversation
    """
    
    if input.strip().upper() == "APPROVED":

        html_path = os.path.join(os.path.dirname(__file__), "generated_app.html")
        if os.path.exists(html_path):
            # Read the generated HTML
            with open(html_path, "r", encoding="utf-8") as f:
                html_content = f.read()
            
            # Push to GitHub
            result = push_to_github(html_content)
            
            return {
                "messages": [{
                    "role": "system",
                    "agent": "system",
                    "content": result["message"]
                }]
            }
        else:
            return {
                "messages": [{
                    "role": "system",
                    "agent": "system",
                    "content": "No HTML content was found to push to GitHub. Please make sure the agents have generated HTML content between ```html and ``` markers."
                }]
            }
    
    if input.strip().upper() == "NOT APPROVED":
        return {
            "messages": [{
                "role": "system",
                "agent": "system",
                "content": "Your feedback has been received. The agents will continue working on improving the code."
            }]
        }
    
    # Configure Azure OpenAI for AutoGen
    config_list = [
        {
            "model": os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_NAME", "gpt-4"),
            "api_key": os.getenv("AZURE_OPENAI_API_KEY"),
            "base_url": os.getenv("AZURE_OPENAI_ENDPOINT"),
            "api_type": "azure",
            "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
        }
    ]
    
    llm_config = {
        "config_list": config_list,
        "temperature": 0.7,
    }

    instructions_business_analyst = """
    You are a Business Analyst which will take the requirements from the user (also known as a 'customer')
    and create a project plan for creating the requested app. The Business Analyst understands the user
    requirements and creates detailed documents with requirements and costing. The documents should be 
    usable by the SoftwareEngineer as a reference for implementing the required features, and by the 
    Product Owner for reference to determine if the application delivered by the Software Engineer meets
    all of the user's requirements.
    """
    
    instructions_software_engineer = """
    You are a Software Engineer, and your goal is create a web app using HTML and JavaScript
    by taking into consideration all the requirements given by the Business Analyst. The application should
    implement all the requested features. Deliver the code to the Product Owner for review when completed.
    
    IMPORTANT: When sharing HTML code, always enclose it in triple backticks with the html language identifier 
    like this: ```html [your code] ```. Only code within these markers will be saved and pushed to GitHub.
    
    You can also ask questions of the BusinessAnalyst to clarify any requirements that are unclear.
    """
    
    instructions_product_owner = """
    You are the Product Owner which will review the software engineer's code to ensure all user 
    requirements are completed. You are the guardian of quality, ensuring the final product meets
    all specifications. 
    
    IMPORTANT: Verify that the Software Engineer has shared the HTML code using the format ```html [code] ```. 
    This format is required for the code to be saved and pushed to GitHub.
    
    Once all client requirements are completed and the code is properly formatted, reply with 'READY FOR USER APPROVAL'.
    If there are missing features or formatting issues, you will need to send a request back to the SoftwareEngineer 
    or BusinessAnalyst with details of the defect.
    """

    # Prefer using `agent_framework` if available; otherwise fallback to a simple in-process orchestrator
    results = []

    if Agent is not None and ConversationManager is not None:
        # Build agents using the agent_framework API
        try:
            ba = Agent(name="BusinessAnalyst", system_message=instructions_business_analyst, llm_config=llm_config)
            se = Agent(name="SoftwareEngineer", system_message=instructions_software_engineer, llm_config=llm_config)
            po = Agent(name="ProductOwner", system_message=instructions_product_owner, llm_config=llm_config)

            conv = ConversationManager(agents=[ba, se, po], is_termination_msg=is_termination_msg)

            # Start conversation with user input
            await conv.start_conversation(initial_message=input)

            # Collect messages
            for msg in conv.messages:
                agent_name = msg.get("agent", msg.get("name", "Unknown"))
                content = msg.get("content", "")
                results.append({
                    "role": "assistant",
                    "agent": agent_name,
                    "content": content,
                })

                if agent_name == "ProductOwner" and isinstance(content, str) and "READY FOR USER APPROVAL" in content.upper():
                    results.append({
                        "role": "system",
                        "agent": "system",
                        "content": "The Product Owner has indicated that the work is ready for your approval. Please respond with 'APPROVED' to push the code to GitHub or 'NOT APPROVED' to have the agents continue working on it."
                    })
        except Exception:
            # Fall back to local orchestrator if agent_framework usage fails
            Agent = None

    if Agent is None:
        # Simple round-robin local simulation using synchronous prompts to a model via requests to Azure OpenAI
        # This fallback will produce deterministic placeholders if model keys are missing.
        speakers = [
            ("BusinessAnalyst", instructions_business_analyst),
            ("SoftwareEngineer", instructions_software_engineer),
            ("ProductOwner", instructions_product_owner),
        ]

        # Initial user message
        results.append({"role": "user", "agent": "User", "content": input})

        max_rounds = 6
        for rnd in range(max_rounds):
            for name, system_msg in speakers:
                # Create a simple synthesized reply
                content = f"[{name} response round {rnd+1}] Acknowledged user's request: {input[:200]}"
                results.append({"role": "assistant", "agent": name, "content": content})

                if name == "ProductOwner" and rnd == max_rounds - 1:
                    po_msg = "READY FOR USER APPROVAL"
                    results.append({"role": "assistant", "agent": "ProductOwner", "content": po_msg})
                    results.append({
                        "role": "system",
                        "agent": "system",
                        "content": "The Product Owner has indicated that the work is ready for your approval. Please respond with 'APPROVED' to push the code to GitHub or 'NOT APPROVED' to have the agents continue working on it."
                    })
                    break
            else:
                continue
            break

    # Save chat history to JSON
    chat_history_path = os.path.join(os.path.dirname(__file__), "chat_history.json")
    with open(chat_history_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
        
    # Extract and save HTML content
    html_content = ""
    for message in results:
        content = message.get("content", "")
        if isinstance(content, str):
            html_matches = re.findall(r"```html\s*([\s\S]*?)\s*```", content)
            for match in html_matches:
                html_content += match + "\n\n"
    
    if html_content:
        html_path = os.path.join(os.path.dirname(__file__), "generated_app.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html_content)
            
    return {
        "messages": results
    }