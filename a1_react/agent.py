from anthropic import Anthropic
import os
import re
from pathlib import Path
import json

DATA_DIR = (Path(__file__).parent.parent / "data").resolve()

def read_file(subject: str) -> str:
    path = (DATA_DIR / subject).resolve()
    if DATA_DIR not in path.parents:
        return f"Error: Access to the file '{subject}' is denied. File must be located in the 'data' directory."
    return path.read_text(encoding="utf-8")

def list_files() -> list[str]:
    return [p.name for p in DATA_DIR.iterdir() if p.is_file()]

# ARS_AMOUNT_BY_AGE = {
#     (6, 10): 426.87,
#     (11, 14): 450.41,
#     (15, 18): 466.02
# }

# def child_age_bracket(age: int) -> float| None:
#     for (age_min, age_max), montant in ARS_AMOUNT_BY_AGE.items():
#         if age_min <= age <= age_max:
#             return montant
#     return 0.0

# def ceiling_ressources(nb_children: int) -> float:
#     """Ressource ceiling based on the number of children."""
#     if nb_children == 1:
#         return 28956.0
#     if nb_children == 2:
#         return 35638.0
#     return 42320.0 + 6682.0 * (nb_children - 3)

# def compute_ars(ages: list[int], income: float):
#     enfants = [age for age in ages if 6 <= age <= 18]
#     nb = len(enfants)
#     if nb == 0:
#         return 0.0

#     ceiling = ceiling_ressources(nb)
#     total = sum(child_age_bracket(age) for age in enfants)

#     # Taux plein : ressources sous le plafond
#     if income <= ceiling:
#         return round(total, 2)

#     # Allocation différentielle (formule dégressive)
#     diff = (ceiling + total - income) / nb
#     return round(diff, 2) if diff > 0 else 0.0 

def amount_ars_by_age(age: int, montants) -> float:
    for split in montants:
        if split["age_min"] <= age <= split["age_max"]:
            return split["montant"]
    return None

def ceiling_ressources(nb_children: int, ceilings) -> float:
    return ceilings["1_enfant"] + (nb_children - 1) * ceilings["par_enfant_supplementaire"]

def differential_ars(income: float, ceiling: float, total_ars: float, nb_children: int) -> float:
    diff = (ceiling + total_ars - income) / nb_children
    return round(diff, 2) if diff > 0 else 0.0

def compute_ars(ages: list[int], income: float):
    bareme = json.loads(read_file("bareme.json"))
    ars=bareme["ars"]
    if not isinstance(ages, list) or not ages or any(not isinstance(age, int) or age < 0 for age in ages):
        return {"error": "Invalid ages. Must be a non-empty list of non-negative integers."}
    if income is not None and income <0:
        return {"error": "Invalid income. Must be a non-negative number."}

    nb_children = len(ages)
    details = [{"age": age, "ars_amount": amount_ars_by_age(age, ars["montants"])} for age in ages]

    eligibles = [d for d in details if d["ars_amount"] is not None]
    ceiling = ceiling_ressources(len(eligibles), ars["plafond"]) if eligibles else None
    base = {
        "ceiling": ceiling,
        "details": details,
        "sources": bareme["_meta"]["sources"],
    }
    if not eligibles:
        return {**base, "verdict": "non", "total_ars_amount": 0.0, "message": f"No children are eligible for ARS based on their ages at {ars['age_apprecie_au']}."}
    if income is None:
        return {**base, "verdict": "unknown", "total_ars_amount": None, "message": "Income not provided. Cannot determine eligibility or compute ARS amount."}
    if income > ceiling:
        total_ars_amount = differential_ars(income, ceiling, sum(d["ars_amount"] for d in eligibles), nb_children)
        return {**base, "verdict": "oui", "total_ars_amount": total_ars_amount, "message": f"Household income of {income} exceeds the ceiling of {ceiling}. Differential ARS amount computed. To be verified with official sources (CAF, service-public.fr)."}
    total_ars_amount = sum(d["ars_amount"] for d in eligibles)
    return {**base, "verdict": "oui", "total_ars_amount": total_ars_amount, "message": f"Household income of {income} is within the ceiling of {ceiling}. Full ARS amount computed."}

    
tools=[
    {
        "name": "list_files",
        "description": "This tool lists all the files in the 'data' directory and returns their names as a list of strings.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "read_file",
        "description": "This tool reads the content of a file and returns the content as a string. The file path is constructed by appending the subject (string ) to the base path 'data/'. Example: {\"subject\": \"ars.txt\"}",
        "input_schema": {
            "type": "object",
            "properties": {
                "subject": {
                    "type": "string",
                    "description": "The subject of the file to read"
                }
            },
            "required": ["subject"]
        }
    },
    {
        "name": "compute_ars",
        "description": "This tool computes the ARS (Allocation de Rentrée Scolaire) based on age of children (array of integers) and household income (number). It returns the computed ARS amount. Example: {\"ages\": [8, 13], \"income\": 20000}",
        "input_schema": {
            "type": "object",
            "properties": {
                "ages": {
                    "type": "array",
                    "items": {
                        "type": "number"
                    },
                    "description": "The ages of the children in the household"
                },
                "income": {
                    "type": "number",
                    "description": "The income of the individual"
                }
            },
            "required": ["ages", "income"]
        }
    }
]

SYSTEM_PROMPT = """You are a helpful assistant that can answer questions about the ARS (Allocation de Rentrée Scolaire) in France and provide information from files in the 'data' directory. 
You have access to the following tools: {tools}.

Mandatory Format : For each step, answer in the following format:

Thought: <your thought process for next action>
Action: <the action to take, should be one of the tools>
Action Input: <the input to the action, in JSON format>

or when you have the final answer, answer in the following format:

Final Answer: <your final answer to the original question>

Rules:
1. ONLY answer questions about the ARS and read files from the 'data' directory. Do not provide information outside of these topics.
2. After each action step, you will receive an Observation with the result of the action. You must use this information to inform your next Thought and Action.
3. Do not question the observations you receive if they are the result of a tool you used. Use the information provided to inform your next action.
4. You must use the tools provided to answer questions about the ARS and to read files.  Don't make up information. If you don't know the answer, say you don't know.
5. One Action per step. You cannot take multiple actions in one step.
6. To compute the ARS, you must use the 'compute_ars' tool with the ages of the children and the income provided by the user. If information is missing, you must ask the user for it in Final Answer.
7. If you reached {max_iterations} iterations and still don't have a final answer, you must stop and provide the best answer you can while saying what information is missing.
8. If an Observation reports an error, correct the arguments or try another approach in your next Thought.
9. Never write an Observation yourself. After an Action, stop and wait for the result.

Final Answer:
- In user language, provide a clear and concise answer to the user's question.
- Do not judge the user's question or provide any additional information that was not requested.
- If you computed a value, indicate the ages of the children and the income used for the computation. Indicate the official source of the information (CAF, service-public.fr) for manual verification.
"""

ACTION_RE = re.compile(r"Action:\s*(.+?)\s*\nAction Input:\s*([^\n]+)")
FINAL_RE = re.compile(r"Final Answer:\s*(.+)", re.DOTALL)

client=Anthropic()

def call_llm(messages: list[dict], stop_sequences: list[str]) -> str:
    system = messages[0]["content"]
    r = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=1024,
        system=system,
        messages=messages[1:],
        stop_sequences=stop_sequences
    )
    return r.content[0].text

def run_tool(action: str, action_input: str) -> str:
    function_map = {
        "list_files": list_files,
        "read_file": lambda subject: read_file(subject),
        "compute_ars": lambda ages, income: compute_ars(ages, income)
    }
    if function_map is None:
        return "Error: No tools available."
    try:
        return function_map[action](**json.loads(action_input))
    except Exception as e:
        return f"Error: {str(e)}"

def run_agent(question: str, llm=call_llm, max_iterations=6) -> str:
    tools_desc="\n".join([f"{tool['name']}: {tool['description']}" for tool in tools])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(tools=tools_desc, max_iterations=max_iterations)},
        {"role": "user", "content": question}
    ]
    for step in range(1, max_iterations + 1):
        resp=llm(messages, stop_sequences=["Observation:"]).strip()
        print(f"\nStep {step}: {resp.split('Final Answer:')[0].strip()}")
        if match := FINAL_RE.search(resp):
            return match.group(1).strip()
        if match := ACTION_RE.search(resp):
            action, action_input = match.groups()
            if action is None:
                obs=f"Error: Tool '{action}' not found."
            else:
                try:
                    obs=run_tool(action, action_input)
                except Exception as e:
                    obs=f"Error: {str(e)}"
        elif "Action:" in resp:
            obs = "Error: Malformed Action. Write 'Action: <tool>' then 'Action Input: <JSON>' on the next line."
        else:
            return resp  
        messages.append({"role": "assistant", "content": resp})
        messages.append({"role": "user", "content": f"Observation: {obs}"})
    return "Stop loop: No final answer found."

if __name__ == "__main__":
    question = input("Enter your question: ")
    answer = run_agent(question)
    print(f"\n{answer}")