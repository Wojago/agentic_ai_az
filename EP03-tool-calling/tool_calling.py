"""
tool_calling.py — EP03: Tool Calling with Custom Functions
Series: Agentic AI on Azure

.env file:
  FOUNDRY_PROJECT_ENDPOINT=https://<account>.services.ai.azure.com/api/projects/<project>
  FOUNDRY_MODEL_NAME=gpt-4.1
"""

import os
import json
from dotenv import load_dotenv
load_dotenv()

from azure.identity import AzureCliCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition, FunctionTool

# ══════════════════════════════════════════════════════════════════════════════
# TOOL FUNCTIONS — plain Python. Always try/except and return a JSON string.
# ══════════════════════════════════════════════════════════════════════════════
def get_weather(location: str, unit: str = "celsius") -> str:
    """Returns current weather conditions for a location.""" 
    try:
        data = {
            "London":   {"c": 14, "cond": "Overcast"},
            "Tokyo":    {"c": 27, "cond": "Sunny"},
            "New York": {"c": 21, "cond": "Partly cloudy"},
        }
        d = data.get(location.strip().title(), {"c": 20, "cond": "Clear"}) 
        temp = d["c"] if unit == "celsius" else round(d["c"] * 9 / 5 + 32) 
        sym = "°C" if unit == "celsius" else "°F"
        return json.dumps({ 
            "status": "success", "location": location,
            "temperature": f"{temp}{sym}", "condition": d["cond"],
        })

    except Exception as exc: 
        return json.dumps({
            "status": "error", "error": str(exc),
            "suggestion": "Try a city like London, Tokyo, or New York.",
        })


def get_stock_price(ticker: str) -> str: 
    """Returns the current stock price for a ticker symbol.""" 
    try:
               # Simulated outage — shows graceful error handling
        raise ConnectionError("Stock price service temporarily unavailable.") 
    except Exception as exc:
        return json.dumps({
            "status": "error", "ticker": ticker, "error": str(exc),
            "suggestion": "The service is down. Try again in a few minutes.",
        })

# ══════════════════════════════════════════════════════════════════════════════
# TOOL SCHEMAS — the model reads these to decide which tool to call.
# ══════════════════════════════════════════════════════════════════════════════
weather_tool = FunctionTool(
    name="get_weather",
    description="Get current weather for a location. Use when asked about weather, temperature, or conditions.", 
    parameters={ 
        "type": "object", 
        "properties": {
            "location": {"type": "string", "description": "City name"}, 
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"], "description": "Temperature unit"},
        },
        "required": ["location"],
    },
)

stock_tool = FunctionTool(
    name="get_stock_price",
    description="Get the current stock price for a ticker symbol like MSFT or AAPL.",
    parameters={
        "type": "object",
        "properties": {
            "ticker": {"type": "string", "description": "Stock ticker symbol"},
        },
        "required": ["ticker"],
    },
)

# ══════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR — ask the agent, run any tool it calls, return the final answer.
# ══════════════════════════════════════════════════════════════════════════════

def ask(openai_client, agent, conversation_id, user_message):
    agent_ref = {"type": "agent_reference", "name": agent.name, "version": agent.version}
    # 1. Ask. The agent is asked for its response to the user's message.
    response = openai_client.responses.create(
        conversation=conversation_id,
        extra_body={"agent_reference": agent_ref},
        input=user_message,
    )

    # 2. Find any function calls in the response.
    calls = [item for item in response.output if item.type == "function_call"] 
    if not calls:
           return response.output_text 
   
       # 3. Run each requested tool
    tool_outputs = []
    for call in calls: 
           # Parse the JSON arguments for the tool call.
           args = json.loads(call.arguments) 
           print(f" -> calling {call.name}({args})")
   
           if call.name == "get_weather":
               result = get_weather(**args) 
           elif call.name == "get_stock_price": 
               result = get_stock_price(**args)
           else:
               result = json.dumps({"error": f"Unknown tool: {call.name}"})
           tool_outputs.append({
               "type": "function_call_output",
               "call_id": call.call_id,
               "output": result,
           })
   
       # 4. Send the results back — the agent writes its final answer.
    final = openai_client.responses.create(
           conversation=conversation_id,
           extra_body={"agent_reference": agent_ref},
           input=tool_outputs,
       )
    return final.output_text 
# ══════════════════════════════════════════════════════════════════════════════
# DEMOS
# ══════════════════════════════════════════════════════════════════════════════


def main():
    print("EP03 — Tool Calling with Custom Functions\n")

    project = AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        credential=AzureCliCredential(),
    )

    openai_client = project.get_openai_client()
    agent = project.agents.create_version(
        agent_name="tool-calling-demo",
        definition=PromptAgentDefinition(
            model=os.environ["FOUNDRY_MODEL_NAME"],
            instructions=(
                "You are a helpful assistant with weather and stock tools. "
                "Use get_weather for weather and get_stock_price for stocks. "
                "If a tool returns an error, explain it and pass on the suggestion."
            ),
            tools=[weather_tool, stock_tool],
        ),
    )
    print(f"Agent: {agent.name} v{agent.version}\n")


    # DEMO 1 — a working tool call
    print("=" * 55)
    print("DEMO 1 — get_weather")
    print("=" * 55)
    conv1 = openai_client.conversations.create()
    print("Agent:", ask(openai_client, agent, conv1.id, 
                        "What's the weather in London and Tokyo? Compare them."), "\n")

    # DEMO 2 — error handling (tool returns a structured error)
    print("=" * 55)
    print("DEMO 2 — graceful error handling")
    print("=" * 55) 
    conv2 = openai_client.conversations.create() 
    print("Agent:", ask(openai_client, agent, conv2.id,
                        "What's the price of Microsoft stock (MSFT)?"), "\n") 
if __name__ == "__main__":
    main()


