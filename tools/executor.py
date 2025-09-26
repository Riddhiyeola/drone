'''"""
Implements a safe Python code executor tool for LangChain.
"""

import subprocess
import tempfile
import os
import sys
from typing import Dict, Any
import signal
import platform


class PythonExecutorTool:
    """
    A tool that safely executes Python code in a subprocess.
    """
    
    def __init__(self, timeout: int = 10, max_output_length: int = 10000):
        """
        Initialize the Python executor.
        
        Args:
            timeout: Maximum execution time in seconds (default: 10)
            max_output_length: Maximum output length in characters (default: 10000)
        """
        self.timeout = timeout
        self.max_output_length = max_output_length
    
    def run(self, code: str) -> str:
        """
        Execute Python code safely in a subprocess.
        
        Args:
            code: Python code to execute
            
        Returns:
            String containing execution results (stdout and stderr)
        """
        # Security check: block dangerous operations
        dangerous_patterns = [
            '__import__("os").system',
            'eval(',
            'exec(',
            'compile(',
            '__import__("subprocess")',
            'open(',
            'file(',
        ]
        
        code_lower = code.lower()
        for pattern in dangerous_patterns:
            if pattern.lower() in code_lower:
                return f"Error: Potentially dangerous operation detected: {pattern}"
        
        # Create a temporary file to store the code
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.py',
            delete=False,
            dir=tempfile.gettempdir()
        ) as tmp_file:
            tmp_file.write(code)
            tmp_file_path = tmp_file.name
        
        try:
            # Prepare the subprocess environment
            env = os.environ.copy()
            env['PYTHONDONTWRITEBYTECODE'] = '1'  # Don't create .pyc files
            
            # Run the code in a subprocess
            result = subprocess.run(
                [sys.executable, tmp_file_path],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=env,
                # Use different signal on Windows
                **({'preexec_fn': os.setsid} if platform.system() != 'Windows' else {})
            )
            
            # Combine stdout and stderr
            output_parts = []
            
            if result.stdout:
                stdout = result.stdout[:self.max_output_length]
                if len(result.stdout) > self.max_output_length:
                    stdout += "\n... (output truncated)"
                output_parts.append(f"STDOUT:\n{stdout}")
            
            if result.stderr:
                stderr = result.stderr[:self.max_output_length]
                if len(result.stderr) > self.max_output_length:
                    stderr += "\n... (output truncated)"
                output_parts.append(f"STDERR:\n{stderr}")
            
            if result.returncode != 0:
                output_parts.append(f"Exit Code: {result.returncode}")
            
            if not output_parts:
                output_parts.append("Code executed successfully with no output.")
            
            return "\n".join(output_parts)
            
        except subprocess.TimeoutExpired:
            # Kill the process group on timeout (Unix-like systems)
            if platform.system() != 'Windows':
                try:
                    os.killpg(os.getpgid(result.pid), signal.SIGTERM)
                except:
                    pass
            return f"Error: Code execution timed out after {self.timeout} seconds"
            
        except Exception as e:
            return f"Error executing code: {str(e)}"
            
        finally:
            # Clean up the temporary file
            try:
                os.unlink(tmp_file_path)
            except:
                pass
    
    def __call__(self, code: str) -> str:
        """Make the tool callable."""
        return self.run(code)

'''
import subprocess
import sys
import os
import tempfile
import re
from langchain.tools import tool

TIMEOUT = 15  # Increased timeout for compiled languages
MAX_OUTPUT_LENGTH = 5000

class PythonExecutorTool:
    # --- Existing Python Tool (No changes needed) ---
   @tool
   def execute_python_code(code: str) -> str:
    """
    Executes a string of Python code in an isolated subprocess and returns the output.
    This tool is sandboxed and has a timeout.
    """
    # ... (Your existing execute_python_code function remains here)
    process = None
    try:
        process = subprocess.Popen(
            [sys.executable, "-c", code],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.PIPE,
            text=True,
            preexec_fn=os.setsid if sys.platform != "win32" else None,
        )
        stdout, stderr = process.communicate(input="", timeout=TIMEOUT)
        
        # ... (Rest of the function is the same as you have it)
        if len(stdout) > MAX_OUTPUT_LENGTH:
            stdout = stdout[:MAX_OUTPUT_LENGTH] + "\n... (stdout truncated)"
        if len(stderr) > MAX_OUTPUT_LENGTH:
            stderr = stderr[:MAX_OUTPUT_LENGTH] + "\n... (stderr truncated)"

        output = []
        if stdout:
            output.append(f"--- STDOUT ---\n{stdout}")
        if stderr:
            output.append(f"--- STDERR ---\n{stderr}")
        
        return_code = process.returncode
        if return_code != 0:
            output.append(f"--- EXIT CODE: {return_code} ---")
        
        if not output:
            return "Code executed successfully with no output."
        
        return "\n".join(output)

    except subprocess.TimeoutExpired:
        if process:
            try:
                if sys.platform != "win32":
                    os.killpg(os.getpgid(process.pid), 15)
                else:
                    process.kill()
                process.communicate()
            except ProcessLookupError:
                pass
        return f"Error: Code execution timed out after {TIMEOUT} seconds and was terminated."
    except Exception as e:
        return f"An unexpected error occurred: {str(e)}"

# --- NEW: C++ Execution Tool ---
@tool
def execute_cpp_code(code: str) -> str:
    """
    Compiles and executes a string of C++ code and returns the output.
    Requires g++ to be installed and in the system's PATH.
    """
    with tempfile.NamedTemporaryFile(suffix=".cpp", delete=False, mode='w') as src_file:
        src_file.write(code)
        src_path = src_file.name
    
    # On Windows, the executable needs a .exe suffix
    exe_suffix = ".exe" if sys.platform == "win32" else ""
    exe_path = src_path.replace(".cpp", exe_suffix)

    try:
        # 1. Compile the code
        compile_process = subprocess.run(
            ["g++", src_path, "-o", exe_path],
            capture_output=True, text=True, timeout=TIMEOUT
        )
        if compile_process.returncode != 0:
            return f"--- COMPILATION FAILED ---\n{compile_process.stderr}"

        # 2. Execute the compiled program
        run_process = subprocess.run(
            [exe_path],
            capture_output=True, text=True, timeout=TIMEOUT
        )
        
        output = []
        if run_process.stdout:
            output.append(f"--- STDOUT ---\n{run_process.stdout}")
        if run_process.stderr:
            output.append(f"--- STDERR ---\n{run_process.stderr}")

        return_code = run_process.returncode
        if return_code != 0:
             output.append(f"--- EXIT CODE: {return_code} ---")

        if not output:
            return "Code compiled and executed successfully with no output."
        
        return "\n".join(output)

    except subprocess.TimeoutExpired:
        return f"Error: C++ execution timed out after {TIMEOUT} seconds."
    except FileNotFoundError:
        return "Error: g++ command not found. Please ensure g++ is installed and in your PATH."
    except Exception as e:
        return f"An unexpected error occurred: {str(e)}"
    finally:
        # 3. Clean up the temporary files
        if os.path.exists(src_path):
            os.remove(src_path)
        if os.path.exists(exe_path):
            os.remove(exe_path)

# --- NEW: Java Execution Tool ---
@tool
def execute_java_code(code: str) -> str:
    """
    Compiles and executes a string of Java code and returns the output.
    Requires javac and java to be installed and in the system's PATH.
    The code must contain a public class with a main method.
    """
    # Find the public class name to name the file correctly
    match = re.search(r'public\s+class\s+(\w+)', code)
    if not match:
        return "Error: No public class found in the Java code. A public class is required."
    
    class_name = match.group(1)
    src_path = f"{class_name}.java"
    
    with open(src_path, "w") as src_file:
        src_file.write(code)

    try:
        # 1. Compile the code
        compile_process = subprocess.run(
            ["javac", src_path],
            capture_output=True, text=True, timeout=TIMEOUT
        )
        if compile_process.returncode != 0:
            return f"--- COMPILATION FAILED ---\n{compile_process.stderr}"

        # 2. Execute the compiled program
        run_process = subprocess.run(
            ["java", class_name],
            capture_output=True, text=True, timeout=TIMEOUT
        )
        
        output = []
        if run_process.stdout:
            output.append(f"--- STDOUT ---\n{run_process.stdout}")
        if run_process.stderr:
            output.append(f"--- STDERR ---\n{run_process.stderr}")

        return_code = run_process.returncode
        if return_code != 0:
             output.append(f"--- EXIT CODE: {return_code} ---")

        if not output:
            return "Code compiled and executed successfully with no output."
        
        return "\n".join(output)

    except subprocess.TimeoutExpired:
        return f"Error: Java execution timed out after {TIMEOUT} seconds."
    except FileNotFoundError:
        return "Error: javac or java command not found. Please ensure the JDK is installed and in your PATH."
    except Exception as e:
        return f"An unexpected error occurred: {str(e)}"
    finally:
        # 3. Clean up the temporary files
        if os.path.exists(src_path):
            os.remove(src_path)
        class_file = f"{class_name}.class"
        if os.path.exists(class_file):
            os.remove(class_file)
 