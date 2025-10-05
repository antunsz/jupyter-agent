"""
Local Jupyter kernel execution module to replace E2B sandbox functionality.
This module provides a local Python execution environment that mimics the E2B execution interface.
"""

import sys
import io
import traceback
import subprocess
import tempfile
import os
import json
import base64
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field

import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt


@dataclass
class ExecutionLogs:
    """Logs from code execution"""
    stdout: List[str] = field(default_factory=list)
    stderr: List[str] = field(default_factory=list)


@dataclass
class ExecutionError:
    """Error from code execution"""
    name: str
    value: str
    traceback: str


@dataclass
class ExecutionResult:
    """Result from code execution"""
    text: Optional[str] = None
    png: Optional[str] = None
    html: Optional[str] = None
    svg: Optional[str] = None
    jpeg: Optional[str] = None
    pdf: Optional[str] = None
    latex: Optional[str] = None
    json: Optional[str] = None
    javascript: Optional[str] = None
    markdown: Optional[str] = None
    is_main_result: bool = False


@dataclass
class Execution:
    """Execution result container"""
    execution_count: int
    logs: ExecutionLogs
    results: List[ExecutionResult]
    error: Optional[ExecutionError] = None


class LocalJupyterKernel:
    """Local Jupyter kernel that executes Python code in the current environment"""
    
    def __init__(self):
        self.execution_count = 0
        self.namespace = {}
        self._initialize_namespace()

    def _initialize_namespace(self):
        """Initialize the execution namespace with common imports"""
        init_code = """
import sys
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
import json
import requests
import datetime
from typing import *

# Configure matplotlib for better display
plt.style.use('default')
plt.rcParams['figure.figsize'] = (10, 6)
plt.rcParams['figure.dpi'] = 100
"""
        try:
            exec(init_code, self.namespace)
        except ImportError:
            # If some packages are not available, continue with basic imports
            basic_code = """
import sys
import os
import json
from pathlib import Path
import datetime
from typing import *
"""
            exec(basic_code, self.namespace)
    
    def set_working_directory(self, working_dir: str):
        """Set the working directory for code execution"""
        try:
            # Change the actual process working directory
            os.chdir(working_dir)
            # Also update it in the namespace for consistency
            if 'os' in self.namespace:
                # Re-import os in the namespace to reflect the new cwd
                exec("import os", self.namespace)
            print(f"[DEBUG] Kernel working directory set to: {working_dir}")
        except Exception as e:
            print(f"[DEBUG] Failed to set working directory: {e}")
    
    def execute_code(self, code: str) -> Execution:
        """Execute Python code and return execution results"""
        import threading
        import time
        
        print(f"[DEBUG] Starting execution of code: {code[:100]}...")
        self.execution_count += 1
        
        # Capture stdout and stderr
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        
        logs = ExecutionLogs(stdout=[], stderr=[])
        error = None
        results = []
        
        # Thread-safe execution with timeout
        execution_result = {'completed': False, 'error': None}
        
        def execute_with_timeout():
            try:
                # Redirect output
                sys.stdout = stdout_capture
                sys.stderr = stderr_capture
                
                # Clear any existing matplotlib figures to prevent stale captures
                plt.close('all')
                
                # Try to evaluate as expression first (to capture return value)
                result_value = None
                try:
                    # Try compiling as eval (single expression)
                    compiled_code = compile(code, '<string>', 'eval')
                    result_value = eval(compiled_code, self.namespace)
                    # Store in _ for compatibility
                    self.namespace['_'] = result_value
                except SyntaxError:
                    # If that fails, try to execute and capture last expression
                    # Split into lines and check if last line is an expression
                    lines = code.strip().split('\n')
                    if lines:
                        # Try to evaluate the last line separately
                        last_line = lines[-1].strip()
                        other_lines = '\n'.join(lines[:-1]) if len(lines) > 1 else ''
                        
                        # Execute all lines except the last
                        if other_lines:
                            compiled_code = compile(other_lines, '<string>', 'exec')
                            exec(compiled_code, self.namespace)
                        
                        # Try to evaluate the last line
                        if last_line:
                            try:
                                compiled_last = compile(last_line, '<string>', 'eval')
                                result_value = eval(compiled_last, self.namespace)
                                self.namespace['_'] = result_value
                            except SyntaxError:
                                # Last line is a statement, not an expression
                                compiled_last = compile(last_line, '<string>', 'exec')
                                exec(compiled_last, self.namespace)
                
                # If we got a result value, convert it to string representation
                # Skip None values as they're not useful output
                if result_value is not None:
                    # Check for HTML representation first (DataFrames, etc.)
                    if hasattr(result_value, '_repr_html_'):
                        try:
                            html_repr = result_value._repr_html_()
                            result_str = str(result_value) if not hasattr(result_value, 'to_string') else result_value.to_string()
                            results.append(ExecutionResult(
                                html=html_repr,
                                text=result_str,
                                is_main_result=True
                            ))
                        except Exception:
                            # Fallback to text representation
                            result_str = repr(result_value)
                            results.append(ExecutionResult(
                                text=result_str,
                                is_main_result=True
                            ))
                    else:
                        # Regular text output
                        result_str = repr(result_value)
                        # For pandas objects without HTML repr
                        if hasattr(result_value, 'to_string'):
                            result_str = result_value.to_string()
                        
                        results.append(ExecutionResult(
                            text=result_str,
                            is_main_result=True
                        ))
                
                # Check for matplotlib figures
                if plt.get_fignums():
                    for fig_num in plt.get_fignums():
                        fig = plt.figure(fig_num)

                        # Skip completely empty figures to avoid blank PNG outputs
                        axes = fig.axes
                        has_content = False
                        for ax in axes:
                            if ax.has_data() or ax.images or ax.collections or ax.patches or ax.artists or ax.texts:
                                has_content = True
                                break

                        if not has_content:
                            plt.close(fig)
                            continue

                        buf = io.BytesIO()
                        fig.savefig(buf, format='png', bbox_inches='tight', dpi=150)
                        buf.seek(0)
                        img_data = base64.b64encode(buf.getvalue()).decode()
                        results.append(ExecutionResult(
                            png=img_data,
                            is_main_result=len(results) == 0  # Only main if no other results
                        ))
                        plt.close(fig)
                
                execution_result['completed'] = True
                        
            except Exception as e:
                execution_result['error'] = ExecutionError(
                    name=type(e).__name__,
                    value=str(e),
                    traceback=traceback.format_exc()
                )
                execution_result['completed'] = True
            finally:
                # Restore stdout and stderr
                sys.stdout = old_stdout
                sys.stderr = old_stderr
        
        # Execute in a separate thread with timeout
        execution_thread = threading.Thread(target=execute_with_timeout)
        execution_thread.daemon = True
        execution_thread.start()
        execution_thread.join(timeout=30)  # 30 second timeout
        
        if execution_thread.is_alive():
            # Execution timed out
            error = ExecutionError(
                name="TimeoutError",
                value="Code execution timed out after 30 seconds",
                traceback="TimeoutError: Code execution exceeded 30 second limit"
            )
        else:
            # Execution completed
            error = execution_result.get('error')
        
        # Get captured output
        stdout_content = stdout_capture.getvalue()
        stderr_content = stderr_capture.getvalue()
        
        if stdout_content:
            logs.stdout = stdout_content.strip().split('\n')
        if stderr_content:
            logs.stderr = stderr_content.strip().split('\n')
                
        print(f"[DEBUG] Execution completed, returning result")
        return Execution(
            execution_count=self.execution_count,
            logs=logs,
            results=results,
            error=error
        )
    
    def get_info(self) -> Dict[str, Any]:
        """Get kernel information"""
        return {
            "kernel_id": "local-python",
            "status": "running",
            "execution_count": self.execution_count,
            "python_version": sys.version,
            "working_directory": os.getcwd()
        }


class Files:
    """File handling class for LocalSandbox"""
    
    def __init__(self, working_dir: str = "./tmp"):
        # Resolve to absolute tmp from env if provided
        default_tmp = os.path.abspath(working_dir)
        self.working_dir = default_tmp
        try:
            os.makedirs(self.working_dir, exist_ok=True)
        except PermissionError:
            # Fallback to /tmp if volume is not writable
            self.working_dir = os.path.abspath('/tmp/jupyter-agent')
            os.makedirs(self.working_dir, exist_ok=True)
    
    def write(self, filename: str, content) -> str:
        """Write content to a file"""
        filepath = os.path.join(self.working_dir, filename)
        # Ensure parent dir exists
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        # Handle different content types
        if hasattr(content, 'read'):  # File-like object
            with open(filepath, 'wb') as f:
                f.write(content.read())
        elif isinstance(content, bytes):
            with open(filepath, 'wb') as f:
                f.write(content)
        elif isinstance(content, str):
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
        else:
            # Try to convert to string
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(str(content))
        
        return filepath
    
    def read(self, filename: str) -> bytes:
        """Read content from a file"""
        filepath = os.path.join(self.working_dir, filename)
        with open(filepath, 'rb') as f:
            return f.read()
    
    def list(self) -> List[str]:
        """List all files in the working directory"""
        return [f for f in os.listdir(self.working_dir) if os.path.isfile(os.path.join(self.working_dir, f))]
    
    def exists(self, filename: str) -> bool:
        """Check if a file exists"""
        filepath = os.path.join(self.working_dir, filename)
        return os.path.exists(filepath)
    
    def delete(self, filename: str) -> bool:
        """Delete a file"""
        filepath = os.path.join(self.working_dir, filename)
        try:
            os.remove(filepath)
            return True
        except FileNotFoundError:
            return False


class LocalSandbox:
    """Local sandbox that mimics the E2B Sandbox interface"""
    
    def __init__(self, working_dir: str = "./tmp"):
        self.kernel = LocalJupyterKernel()
        # Use provided working_dir already resolved by caller
        self.files = Files(working_dir)
        self._is_running = True
    
    def execute_code(self, code: str) -> Execution:
        """Execute code in the local kernel"""
        if not self._is_running:
            raise RuntimeError("Sandbox is not running")
        return self.kernel.execute_code(code)
    
    def get_info(self) -> Dict[str, Any]:
        """Get sandbox information"""
        kernel_info = self.kernel.get_info()
        return {
            "sandbox_id": "local-sandbox",
            "status": "running" if self._is_running else "stopped",
            "kernel": kernel_info
        }
    
    def close(self):
        """Close the sandbox"""
        self._is_running = False
        plt.close('all')  # Clean up any remaining figures
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Global sandbox instance for compatibility
_global_sandbox = None


def get_sandbox() -> LocalSandbox:
    """Get or create a global sandbox instance"""
    global _global_sandbox
    if _global_sandbox is None:
        _global_sandbox = LocalSandbox(os.getenv('TMP_DIR', './tmp'))
    return _global_sandbox


def create_sandbox(working_dir: str = "./tmp") -> LocalSandbox:
    """Create a new sandbox instance"""
    return LocalSandbox(os.getenv('TMP_DIR', working_dir))


# For testing
if __name__ == "__main__":
    # Test the local execution
    sandbox = create_sandbox()
    
    # Test basic execution
    result = sandbox.execute_code("print('Hello, World!')")
    print("Stdout:", result.logs.stdout)
    print("Error:", result.error)
    
    # Test matplotlib
    plot_code = """
import matplotlib.pyplot as plt
import numpy as np

x = np.linspace(0, 2*np.pi, 100)
y = np.sin(x)

plt.figure(figsize=(8, 6))
plt.plot(x, y)
plt.title('Sine Wave')
plt.xlabel('x')
plt.ylabel('sin(x)')
plt.grid(True)
plt.show()
"""
    
    result = sandbox.execute_code(plot_code)
    print("Plot results:", len(result.results))
    if result.results:
        print("Has PNG:", bool(result.results[0].png))
    
    sandbox.close()