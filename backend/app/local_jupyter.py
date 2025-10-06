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
import shutil
import atexit
import weakref
import ast
from typing import Any, Dict, Optional, List, Set
from dataclasses import dataclass, field

from app.workspace_checkpoint import load_ws, save_ws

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


_sandbox_registry = weakref.WeakSet()
_atexit_registered = False


def _auto_save_all_workspaces() -> None:
    for sandbox in list(_sandbox_registry):
        try:
            sandbox._save_workspace_checkpoint()
        except Exception as exc:  # pragma: no cover - best effort best-effort persistence
            print(f"[DEBUG] Failed to auto-save workspace: {exc}")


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
    
    def execute_code(
        self,
        code: str,
        extra_paths: Optional[List[str]] = None,
        env_overrides: Optional[Dict[str, Optional[str]]] = None,
    ) -> Execution:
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
        original_sys_path = sys.path[:]
        env_previous: Dict[str, Optional[str]] = {}
        
        def execute_with_timeout():
            try:
                # Redirect output
                sys.stdout = stdout_capture
                sys.stderr = stderr_capture
                # Update sys.path for virtual environment packages
                if extra_paths:
                    for path in reversed(extra_paths):
                        if path and path not in sys.path:
                            sys.path.insert(0, path)
                # Override environment variables if provided
                if env_overrides:
                    for key, value in env_overrides.items():
                        env_previous[key] = os.environ.get(key)
                        if value is None:
                            os.environ.pop(key, None)
                        else:
                            os.environ[key] = value
                
                # Clear any existing matplotlib figures to prevent stale captures
                plt.close('all')
                
                # Try to evaluate as expression first (to capture return value)
                result_value = None
                try:
                    compiled_code = compile(code, '<string>', 'eval')
                    result_value = eval(compiled_code, self.namespace)
                    self.namespace['_'] = result_value
                except SyntaxError:
                    try:
                        module_ast = ast.parse(code, mode='exec')
                    except SyntaxError:
                        # Re-raise to outer handler
                        raise

                    body = list(module_ast.body)
                    last_expr = None
                    if body and isinstance(body[-1], ast.Expr):
                        last_expr = body[-1]
                        exec_body = body[:-1]
                    else:
                        exec_body = body

                    if exec_body:
                        module_exec = ast.Module(body=exec_body, type_ignores=getattr(module_ast, 'type_ignores', []))
                        compiled_exec = compile(module_exec, '<string>', 'exec')
                        exec(compiled_exec, self.namespace)

                    if last_expr is not None:
                        compiled_last = compile(ast.Expression(body=last_expr.value), '<string>', 'eval')
                        result_value = eval(compiled_last, self.namespace)
                        self.namespace['_'] = result_value
                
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
                # Restore environment overrides
                if env_overrides:
                    for key, previous in env_previous.items():
                        if previous is None:
                            os.environ.pop(key, None)
                        else:
                            os.environ[key] = previous
                # Restore original sys.path
                sys.path[:] = original_sys_path
        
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

    def clear(self) -> None:
        """Remove all files within the working directory."""
        if os.path.isdir(self.working_dir):
            for entry in os.listdir(self.working_dir):
                path = os.path.join(self.working_dir, entry)
                try:
                    if os.path.isdir(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
                except FileNotFoundError:
                    continue
    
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
        self.files = Files(working_dir)
        self.working_dir = self.files.working_dir
        self.kernel = LocalJupyterKernel()
        self._is_running = True
        self.venv_path = os.path.join(self.working_dir, ".venv")
        self.python_executable: Optional[str] = None
        self._site_packages: List[str] = []
        self._env_overrides: Dict[str, Optional[str]] = {}
        self._installed_packages: Set[str] = set()
        self._workspace_checkpoint_path = os.path.join(self.working_dir, "workspace.pkl")

        _sandbox_registry.add(self)
        global _atexit_registered
        if not _atexit_registered:
            atexit.register(_auto_save_all_workspaces)
            _atexit_registered = True

        self._ensure_virtual_env()
        self._load_workspace_checkpoint()

    def execute_code(self, code: str) -> Execution:
        """Execute code in the local kernel"""
        if not self._is_running:
            raise RuntimeError("Sandbox is not running")
        execution = self.kernel.execute_code(
            code,
            extra_paths=self._site_packages,
            env_overrides=self._env_overrides or None,
        )
        if execution.error and execution.error.name in {"ModuleNotFoundError", "ImportError"}:
            missing_pkg = self._extract_missing_module(execution.error.value or execution.error.traceback)
            if missing_pkg and self.install_packages([missing_pkg]):
                execution = self.kernel.execute_code(
                    code,
                    extra_paths=self._site_packages,
                    env_overrides=self._env_overrides or None,
                )
        self._save_workspace_checkpoint()
        return execution

    def get_info(self) -> Dict[str, Any]:
        """Get sandbox information"""
        kernel_info = self.kernel.get_info()
        return {
            "sandbox_id": "local-sandbox",
            "status": "running" if self._is_running else "stopped",
            "kernel": kernel_info,
        }
    
    def close(self):
        """Close the sandbox"""
        self._save_workspace_checkpoint()
        self._is_running = False
        plt.close('all')  # Clean up any remaining figures

    def reset(self) -> None:
        """Reset the sandbox kernel and clear files."""
        self.close()
        shutil.rmtree(self.working_dir, ignore_errors=True)
        os.makedirs(self.working_dir, exist_ok=True)
        self.files = Files(self.working_dir)
        self.working_dir = self.files.working_dir
        self.kernel = LocalJupyterKernel()
        self._site_packages = []
        self._env_overrides = {}
        self._installed_packages.clear()
        self.venv_path = os.path.join(self.working_dir, ".venv")
        self._workspace_checkpoint_path = os.path.join(self.working_dir, "workspace.pkl")
        self._ensure_virtual_env()
        self._load_workspace_checkpoint()
        self._is_running = True

    def install_packages(self, packages: List[str]) -> bool:
        if not packages:
            return True
        if not self.python_executable:
            return False
        to_install = []
        for pkg in packages:
            normalized = pkg.strip()
            if normalized and normalized not in self._installed_packages:
                to_install.append(normalized)
        if not to_install:
            return True
        command = [
            "uv",
            "pip",
            "install",
            "--python",
            self.python_executable,
            *to_install,
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )
        except FileNotFoundError:
            print("[DEBUG] uv command not found; cannot install packages automatically")
            return False
        if result.returncode != 0:
            print(
                "[DEBUG] uv pip install failed (status %s): %s",
                result.returncode,
                result.stderr,
            )
            return False
        self._installed_packages.update(to_install)
        self._refresh_site_packages()
        return True

    # Internal helpers -------------------------------------------------

    def load_workspace(self) -> None:
        """Public helper to reload a saved workspace into the kernel namespace."""
        self._load_workspace_checkpoint()

    def save_workspace(self) -> None:
        """Public helper to persist the current namespace state."""
        self._save_workspace_checkpoint()

    def _ensure_virtual_env(self) -> None:
        os.makedirs(self.working_dir, exist_ok=True)
        if not os.path.exists(self._venv_python_path()):
            try:
                subprocess.run(
                    ["uv", "venv", self.venv_path],
                    capture_output=True,
                    text=True,
                    check=True,
                )
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(
                    f"Failed to create virtual environment with uv: {exc.stderr}"
                )
            except FileNotFoundError as exc:
                raise RuntimeError(
                    "uv executable not found; please install uv to enable sandbox isolation"
                ) from exc
        self.python_executable = self._venv_python_path()
        self._refresh_site_packages()
        self._env_overrides = self._build_env_overrides()

    def _refresh_site_packages(self) -> None:
        site_path = self._get_site_packages_path()
        if site_path:
            self._site_packages = [site_path]
        else:
            self._site_packages = []

    def _build_env_overrides(self) -> Dict[str, Optional[str]]:
        python_dir = os.path.dirname(self._venv_python_path())
        current_path = os.environ.get("PATH", "")
        new_path = python_dir + (os.pathsep + current_path if current_path else "")
        return {
            "VIRTUAL_ENV": self.venv_path,
            "PATH": new_path,
        }

    def _get_site_packages_path(self) -> Optional[str]:
        if not self.python_executable:
            return None
        try:
            result = subprocess.run(
                [
                    self.python_executable,
                    "-c",
                    "import sysconfig; print(sysconfig.get_paths()['purelib'])",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
        except subprocess.CalledProcessError as exc:
            print(f"[DEBUG] Failed to locate site-packages: {exc.stderr}")
            return None
        path = result.stdout.strip()
        return path or None

    def _venv_python_path(self) -> str:
        if os.name == "nt":
            return os.path.join(self.venv_path, "Scripts", "python.exe")
        return os.path.join(self.venv_path, "bin", "python")

    def _load_workspace_checkpoint(self) -> None:
        if not os.path.exists(self._workspace_checkpoint_path):
            return
        try:
            load_ws(self._workspace_checkpoint_path, ns=self.kernel.namespace)
            print(f"[DEBUG] Workspace restored from {self._workspace_checkpoint_path}")
        except Exception as exc:  # pragma: no cover - best effort
            print(f"[DEBUG] Failed to load workspace checkpoint: {exc}")

    def _save_workspace_checkpoint(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._workspace_checkpoint_path), exist_ok=True)
            save_ws(self._workspace_checkpoint_path, ns=self.kernel.namespace)
        except Exception as exc:  # pragma: no cover - best effort
            print(f"[DEBUG] Failed to save workspace checkpoint: {exc}")

    @staticmethod
    def _extract_missing_module(message: str) -> Optional[str]:
        if not message:
            return None
        # ModuleNotFoundError: No module named 'seaborn'
        if "No module named" in message:
            parts = message.split("No module named", 1)[1].strip()
            if parts.startswith("'") or parts.startswith('"'):
                quote = parts[0]
                end = parts.find(quote, 1)
                if end != -1:
                    return parts[1:end]
            return parts.split()[0]
        return None
    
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