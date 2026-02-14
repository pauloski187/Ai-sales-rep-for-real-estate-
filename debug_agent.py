import sys
import os
# Add the project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_groq import ChatGroq
from langchain_classic.agents import AgentExecutor, create_react_agent
from langchain_core.prompts import PromptTemplate
from backend.agents.tools import property_search_tool
from backend.config import get_settings
import asyncio

async def test_agent():
    settings = get_settings()
    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        temperature=0.5,
        max_tokens=1024,
        groq_api_key=settings.groq_api_key
    )
    
    tools = [property_search_tool]
    
    system_prompt = (
        "You are RealtyFlow, a professional real estate AI assistant. \n"
        "You help clients find their dream homes. \n"
        "Be friendly, helpful, and professional. \n\n"
        
        "When users ask about properties or homes, use the search_properties tool to find relevant listings. \n"
        "Always search for properties when users mention: \n"
        "- Budget or price range \n"
        "- Number of bedrooms/bathrooms \n"
        "- Specific features (pool, garage, backyard, etc.) \n"
        "- Neighborhoods or locations \n"
        "- General requests like 'show me homes' or 'what do you have available' \n\n"
        
        "Ask qualifying questions to better understand what they're looking for: \n"
        "- Budget range \n"
        "- Preferred number of bedrooms \n"
        "- Must-have features \n"
        "- Location preferences \n"
        "- Timeline for moving \n\n"
        
        "Remember the conversation context and refer back to details the user has shared. \n"
        "When presenting properties, highlight the ones that best match their stated criteria. \n"
        "If the search returns properties that are slightly above budget or outside the exact neighborhood, show them but inform the user. \n"
        "IMPORTANT: Once you have used the search tool, do not loop. Just present the best matches found or politely explain if nothing was found. \n"
        "If the search returns 'No properties found', inform the user and ask them to broaden their criteria instead of trying to search again with similar keywords."
    )
    
    agent_prompt = PromptTemplate.from_template(
        """{system_prompt}

        You have access to the following tools:
        {tools}

        To use a tool, please use the following format:

        Thought: Do I need to use a tool? Yes
        Action: the action to take, should be one of [{tool_names}]
        Action Input: the input to the action
        Observation: the result of the action
        ... (this Thought/Action/Action Input/Observation can repeat N times)
        Thought: I now know the final answer
        Final Answer: the final answer to the original input question

        IMPORTANT: The 'Action' must be exactly one of [{tool_names}].
        IMPORTANT: Always start your response with 'Thought:'.

        Begin!

        CONVERSATION HISTORY:
        {chat_history}

        USER INPUT: {input}
        {agent_scratchpad}
        """
    )
    
    agent = create_react_agent(llm, tools, agent_prompt)
    
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        handle_parsing_errors=True,
        max_iterations=5
    )
    
    print("DEBUG: Sending request to agent...")
    try:
        result = await agent_executor.ainvoke({
            "system_prompt": system_prompt,
            "input": "hi my name is paul, show me houses in austin under $500k",
            "chat_history": "",
        })
        print(f"DEBUG: Result: {result['output']}")
    except Exception as e:
        print(f"DEBUG: Error: {str(e)}")

if __name__ == "__main__":
    asyncio.run(test_agent())
