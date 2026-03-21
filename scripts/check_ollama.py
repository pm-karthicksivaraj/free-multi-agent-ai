# check_ollama.py - Check Ollama status and models
#!/usr/bin/env python3
"""
check_ollama.py - Check Ollama status and models

Run this to verify Ollama is working correctly.
"""

import subprocess
import sys


def run_cmd(cmd):
    """Run a shell command and return output."""
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
        return result.stdout.strip(), result.returncode
    except subprocess.TimeoutExpired:
        return "Timeout", 1
    except Exception as e:
        return str(e), 1


def check_ollama():
    """Check if Ollama is running and list models."""
    print("=" * 60)
    print("OLLAMA STATUS CHECK")
    print("=" * 60)
    
    # Check if ollama command exists
    print("\n1. Checking if Ollama is installed...")
    output, code = run_cmd("which ollama")
    if code == 0:
        print(f"   ✅ Ollama found at: {output}")
    else:
        print("   ❌ Ollama not found in PATH")
        print("   Install with: brew install ollama")
        return False
    
    # Check if Ollama service is running
    print("\n2. Checking if Ollama service is running...")
    output, code = run_cmd("pgrep -f ollama")
    if code == 0 and output:
        print(f"   ✅ Ollama process running (PID: {output.split()[0]})")
    else:
        print("   ⚠️  Ollama service not detected")
        print("   Start with: brew services start ollama")
        print("   Or run: ollama serve")
    
    # List installed models
    print("\n3. Checking installed models...")
    output, code = run_cmd("ollama list")
    if code == 0:
        print("   Installed models:")
        if output:
            for line in output.split('\n'):
                print(f"   - {line}")
        else:
            print("   No models installed")
    else:
        print(f"   ❌ Failed to list models: {output}")
    
    # Check API endpoint
    print("\n4. Checking Ollama API endpoint...")
    output, code = run_cmd("curl -s http://localhost:11434/api/tags")
    if code == 0 and output:
        print("   ✅ Ollama API responding at http://localhost:11434")
    else:
        print("   ❌ Ollama API not responding")
        print("   Make sure Ollama is running: ollama serve")
    
    # Recommended models
    print("\n" + "=" * 60)
    print("RECOMMENDED MODELS FOR THIS PROJECT")
    print("=" * 60)
    print("""
Run these commands to install the required models:

  # Primary coding model (recommended)
  ollama pull qwen2.5-coder:7b

  # Alternative models
  ollama pull llama3:latest
  ollama pull mistral:7b

After installing, verify with:
  ollama list
""")
    
    return True


if __name__ == "__main__":
    check_ollama()