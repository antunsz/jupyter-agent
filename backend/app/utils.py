import os
# import nbformat
# from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell
# from nbconvert import HTMLExporter
# from huggingface_hub import InferenceClient
from app.local_jupyter import create_sandbox
# from transformers import AutoTokenizer
# from traitlets.config import Config
from app.jupyter_handler import JupyterNotebook
import json
# import re
from typing import List, Dict, Any

# Configure LiteLLM before import to prevent startup validation
os.environ["LITELLM_LOG"] = "ERROR"
os.environ["LITELLM_DROP_PARAMS"] = "true"

import litellm


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_and_execute_jupyter_code_cell",
            "description": "A Python code execution environment that runs code in a Jupyter notebook interface. This is stateful - variables and imports persist between executions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "The Python code to execute."
                    }
                },
                "required": ["code"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "final_answer",
            "description": "Provide the final answer to the user's question after completing all necessary analysis and computation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "answer": {
                        "type": "string",
                        "description": "The complete final answer to the user's question"
                    },
                },
                "required": ["answer"]
            }
        }
    }
]

TOOLS = TOOLS[:1]

MAX_TURNS = 40


def execute_code(sbx, code):
    execution = sbx.execute_code(code)
    output = ""
    if len(execution.logs.stdout) > 0:
        output += "\n".join(execution.logs.stdout)
    if len(execution.logs.stderr) > 0:
        output += "\n".join(execution.logs.stderr)
    if execution.error is not None:
        output += execution.error.traceback
    return output, execution


def parse_exec_result_llm(execution, max_code_output=1000):
    output = []

    def truncate_if_needed(text):
        if len(text) > max_code_output:
            return (text[:max_code_output] + f"\n[Output is truncated as it is more than {max_code_output} characters]")
        return text

    if execution.results:
        # Handle different types of results (text, images, etc.)
        text_results = []
        for result in execution.results:
            if hasattr(result, 'text') and result.text:
                text_results.append(result.text)
            elif hasattr(result, 'png') and result.png:
                text_results.append("[Image generated - PNG format]")
            elif hasattr(result, 'html') and result.html:
                text_results.append(f"[HTML output: {result.html[:100]}...]")
        
        if text_results:
            output.append(truncate_if_needed("\n".join(text_results)))
    
    if execution.logs.stdout:
        output.append(truncate_if_needed("\n".join(execution.logs.stdout)))
    if execution.logs.stderr:
        output.append(truncate_if_needed("\n".join(execution.logs.stderr)))
    if execution.error is not None:
        output.append(truncate_if_needed(execution.error.traceback))
    return "\n".join(output)

def clean_messages_for_api(messages):
    """
    Create a clean copy of messages without raw_execution fields for API calls.
    This prevents 413 errors caused by large execution data.
    """
    cleaned_messages = []
    for message in messages:
        cleaned_message = message.copy()
        if "raw_execution" in cleaned_message:
            cleaned_message.pop("raw_execution")
        cleaned_messages.append(cleaned_message)
    return cleaned_messages


def run_interactive_notebook(litellm_config, messages, sbx, max_new_tokens=512):
    print("[DEBUG] Starting run_interactive_notebook")
    notebook = JupyterNotebook(messages)
    sbx_info = sbx.get_info()
    # Local sandbox doesn't have started_at/end_at, so we skip the countdown
    # notebook.add_sandbox_countdown(sbx_info.started_at, sbx_info.end_at)
    yield notebook.render(mode="generating"), notebook.data, messages
    
    max_code_output = 1000
    turns = 0
    done = False

    while not done and (turns <= MAX_TURNS):
        turns += 1
        print(f"[DEBUG] Starting turn {turns}")
        try:
            print("[DEBUG] Making LiteLLM API call")
            # Use LiteLLM for inference
            response = litellm.completion(
                messages=clean_messages_for_api(messages),
                model=litellm_config["model"],
                api_key=litellm_config.get("api_key"),
                base_url=litellm_config.get("base_url"),
                tools=TOOLS,
                tool_choice="auto",
            )
            print("[DEBUG] LiteLLM API call completed")
        except Exception as e:
            print(f"[DEBUG] LiteLLM API call failed: {str(e)}")
            # Handle inference client errors
            notebook.add_error(f"Inference failed: {str(e)}")
            return notebook.render(), notebook.data, messages

        # Get the response content and tool calls
        message = response.choices[0].message
        full_response = message.content or ""
        
        # Safely get tool_calls - handle both dict and object responses
        if hasattr(message, 'tool_calls'):
            tool_calls = message.tool_calls or []
        elif isinstance(message, dict) and 'tool_calls' in message:
            tool_calls = message['tool_calls'] or []
        else:
            tool_calls = []
        
        print(f"[DEBUG] Got {len(tool_calls)} tool calls")

        # Add markdown cell for assistant's thinking
        notebook.add_markdown(full_response, "assistant")

        # Handle tool calls
        for tool_call in tool_calls:
            print(f"[DEBUG] Processing tool call: {tool_call.function.name}")
            messages.append(
                {
                    "role": "assistant",
                    "content": full_response,
                    "tool_calls": [
                        {
                            "id": tool_call.id,
                            "type": "function",
                            "function": {
                                "name": tool_call.function.name,
                                "arguments": tool_call.function.arguments,
                            },
                        }
                    ],
                }
            )

            if tool_call.function.name == "add_and_execute_jupyter_code_cell":
                tool_args = json.loads(tool_call.function.arguments)
                print(f"[DEBUG] Executing code: {tool_args['code'][:100]}...")
            
                notebook.add_code(tool_args["code"])
                yield notebook.render(mode="executing"), notebook.data, messages

                try:
                    print("[DEBUG] Calling sandbox.execute_code")
                    # Fixed method name - was sbx.run_code, now sbx.execute_code
                    execution = sbx.execute_code(tool_args["code"])
                    print("[DEBUG] Sandbox execution completed")
                    notebook.append_execution(execution)
                    
                except Exception as e:
                    print(f"[DEBUG] Sandbox execution failed: {str(e)}")
                    # Handle sandbox timeout/execution errors
                    notebook.add_error(f"Code execution failed: {str(e)}")
                    return notebook.render(), notebook.data, messages

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": parse_exec_result_llm(execution, max_code_output=max_code_output),
                        "raw_execution": notebook.parse_exec_result_nb(execution)
                    }
                )
                print("[DEBUG] Tool call processing completed")

        if not tool_calls:
            print("[DEBUG] No tool calls, finishing")
            if len(full_response.strip())==0:
                notebook.add_error(f"No tool call and empty assistant response:\n{response.model_dump_json(indent=2)}")
            messages.append({"role": "assistant", "content": full_response})
            done = True
            
        if done:
            print("[DEBUG] Done, yielding final result")
            yield notebook.render(mode="done"), notebook.data, messages
        else:
            print("[DEBUG] Continuing to next turn")
            yield notebook.render(mode="generating"), notebook.data, messages