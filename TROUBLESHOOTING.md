# HydroPulse - Troubleshooting Guide

## 🚨 Common Issues & Solutions

### 1. "GROQ_API_KEY not set" Error

**Problem:**
```
ValueError: GROQ_API_KEY environment variable not set
```

**Solution:**
```bash
# Check if .env file exists
ls -la .env

# If not, create it
cp .env.example .env

# Edit .env and add your key
nano .env  # or use your editor

# Should contain:
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxx

# Verify it worked
python -c "from config import Config; print(Config.GROQ_API_KEY[:10])"
# Should print: gsk_xxxxx...
```

**Get API Key:**
1. Visit https://console.groq.com
2. Sign up (free)
3. Create new API key
4. Copy and paste into .env

---

### 2. "ModuleNotFoundError" for groq, langgraph, etc.

**Problem:**
```
ModuleNotFoundError: No module named 'groq'
ModuleNotFoundError: No module named 'langgraph'
```

**Solution:**
```bash
# Verify Python version (need 3.10+)
python --version

# Reinstall dependencies
pip install -r requirements.txt --force-reinstall

# Or individually
pip install groq langgraph langchain pydantic python-dotenv

# Verify installation
python -c "import groq; import langgraph; print('✅ All imports OK')"
```

---

### 3. LLM Timeout / "Connection refused"

**Problem:**
```
Error: Connection timeout
RateLimitError: Rate limit exceeded
```

**Solution:**

**Option A: Check Groq Status**
```bash
# Visit https://status.groq.com for ongoing issues
```

**Option B: Reduce Load**
```python
# In llm_client.py or config, reduce tokens
LLM_MAX_TOKENS = 1000  # Instead of 2000

# Or use smaller model
model = "llama-3.1-8b-instant"  # Faster, smaller
```

**Option C: Retry with Backoff**
```bash
# The client already has retry logic
# Try again in 30-60 seconds
```

---

### 4. JSON Parsing Errors

**Problem:**
```
JSONDecodeError: Expecting value: line 1 column 1 (char 0)
```

**Solution:**

The LLM response wasn't valid JSON.

```bash
# Check:
# 1. Agent system prompts require JSON format
# 2. max_tokens might be too low (truncating response)
# 3. Model might be struggling with format

# Fix:
# In src/agents/auditor.py (or any agent):
# Increase max_tokens
response = self._call_llm(message, use_json=True)

# Or in llm_client.py:
LLM_MAX_TOKENS = 2500  # Increase from 2000
```

**Verify:**
```bash
python -c "
from src.llm_client import GroqLLMClient
client = GroqLLMClient()
resp = client.invoke_json(
    system_prompt='Return JSON: {\"status\": \"ok\"}',
    user_message='Test',
    max_tokens=500
)
print(resp)
"
```

---

### 5. Import Path Issues

**Problem:**
```
ModuleNotFoundError: No module named 'src'
```

**Solution:**

Make sure you're running from the project root:

```bash
# Wrong
cd src
python orchestrator.py  # ❌ FAILS

# Right
cd hydropulse  # Project root
python -m src.orchestrator  # ✅ WORKS

# Or
python main.py  # ✅ WORKS
```

**Verify:**
```bash
# From project root
ls src/
# Should see: __init__.py, agents/, llm_client.py, etc.

pwd  # Should show: /path/to/hydropulse
```

---

### 6. LLM Model Not Available

**Problem:**
```
PermissionError: Model llama-3.1-70b-versatile not available
```

**Solution:**

Option A: Use different model
```python
from src.llm_client import GroqLLMClient

client = GroqLLMClient(model="llama-3.1-8b-instant")
```

Option B: Check API key permissions
```bash
# Verify API key is correct
# Visit https://console.groq.com/keys
# Copy exact key and paste into .env
```

---

### 7. Slow Responses

**Problem:**
```
Script takes > 30 seconds to run
```

**Solution:**

**Fastest Configuration:**
```python
# Use smaller model
model = "llama-3.1-8b-instant"  # ~500ms vs 2-3s

# Reduce tokens
max_tokens = 1000  # vs 2000

# Temperature
temperature = 0.3  # vs 0.7 (deterministic = faster)
```

**Update in config.py:**
```python
LLM_MODEL = "llama-3.1-8b-instant"
LLM_MAX_TOKENS = 1000
LLM_TEMPERATURE = 0.3
```

---

### 8. Demo Scripts Don't Run

**Problem:**
```
python demo.py --mode basic  # Hangs or fails
```

**Solution:**

**Check output directory:**
```bash
# Create output directory
mkdir -p output

# Verify write permissions
touch output/test.txt
rm output/test.txt

# Run demo with verbose output
python -u demo.py --mode basic  # -u = unbuffered
```

**Enable debugging:**
```python
# At top of demo.py
import logging
logging.basicConfig(level=logging.DEBUG)
```

---

### 9. test_setup.py Shows Failures

**Problem:**
```
❌ LLM Client
❌ Agents
```

**Solution:**

Run tests individually to isolate issue:

```bash
# Test 1: Imports
python -c "from src.llm_client import GroqLLMClient; print('✅')"

# Test 2: Configuration
python -c "from config import Config; Config.validate(); print('✅')"

# Test 3: LLM Connection
python -c "
from src.llm_client import GroqLLMClient
client = GroqLLMClient()
resp = client.invoke(
    system_prompt='You are helpful',
    user_message='Say OK',
    max_tokens=50
)
print('✅', resp[:50])
"

# Test 4: Agent creation
python -c "
from src.agents.auditor import AuditorAgent
agent = AuditorAgent()
print('✅ Agent created')
"
```

---

### 10. States/Memory Accumulation

**Problem:**
```
Memory usage grows with each run
Previous results interfere with new runs
```

**Solution:**

**Clear between runs:**
```bash
# Remove output files
rm output/*

# Start fresh Python process
python demo.py  # Each run is isolated

# Check file count
ls -la output/ | wc -l
```

**In code:**
```python
# Each orchestrator.process_project() creates NEW state
# Previous state doesn't interfere
orchestrator = HydroPulseOrchestrator()
state1 = orchestrator.process_project(project1)  # Independent
state2 = orchestrator.process_project(project2)  # Independent
```

---

## 🧪 Validation Checklist

Use this to verify everything works:

```bash
# 1. Environment
echo "GROQ_API_KEY=gsk_..." > .env
cat .env  # Verify key is there

# 2. Python environment
python --version  # Should be 3.10+

# 3. Dependencies
pip list | grep -E "groq|langgraph"

# 4. Run validation
python test_setup.py
# Should show: ✅ All checks passed!

# 5. Run demo
python demo.py --mode basic
# Should show: ✅ Completed

# 6. Check output
ls output/investment_memo_*.md
# Should exist

# 7. View memo
cat output/investment_memo_*.md | head -20
```

---

## 🔍 Debug Commands

### See what agents receive:

```python
from src.agents.auditor import AuditorAgent
import json

auditor = AuditorAgent()
state = {
    "project": {
        "project_id": "TEST-001",
        "project_name": "Test",
        "promoter": "Test Ltd.",
        "country": "XX",
        "estimated_capex_millions": 100,
    }
}

print("INPUT STATE:")
print(json.dumps(state, indent=2))

result_state = auditor.run(state)

print("\nOUTPUT STATE:")
print(json.dumps(result_state, indent=2))
```

### See LLM prompts:

```python
from src.agents.auditor import AuditorAgent

agent = AuditorAgent()
print("System Prompt:")
print(agent.system_prompt())
```

### See raw LLM response:

```python
from src.llm_client import GroqLLMClient

client = GroqLLMClient()
response = client.invoke(
    system_prompt="You are a financial expert",
    user_message="Analyze: ...",
    max_tokens=256,  # Small for testing
)
print("Raw Response:")
print(repr(response))
```

---

## 📊 Performance Diagnosis

### Check each agent's speed:

```bash
python -c "
import time
from src.doed_scraper import scrape_doed_projects
from src.agents.auditor import AuditorAgent

projects = scrape_doed_projects()
state = {'project': projects[0]}

auditor = AuditorAgent()

start = time.time()
result = auditor.run(state)
end = time.time()

print(f'Auditor took: {end-start:.1f}s')
"
```

### Progress monitoring:

```bash
# Add to orchestrator run
python -u main.py 2>&1 | tee run.log

# Watch in real time
tail -f run.log

# See which agent is slow
grep "Auditor\|Skeptic\|GP" run.log
```

---

## 🆘 Still Having Issues?

### Get detailed error info:

```bash
# Run with full stack trace
python -c "
import traceback
try:
    from src.orchestrator import HydroPulseOrchestrator
    orch = HydroPulseOrchestrator()
    orch.process_project()
except Exception as e:
    traceback.print_exc()
"
```

### Check what changed:

```bash
# View recent files
ls -ltr *.py src/*.py src/agents/*.py | tail -10

# Check git status
git status

# See what's different
git diff src/
```

### Get system info:

```bash
# Python info
python -c "import sys; print(sys.version); print(sys.executable)"

# Pip list
pip list > requirements_current.txt
diff requirements.txt requirements_current.txt

# Environment
env | grep -E "GROQ|PYTHON|PATH"
```

---

## 📞 Quick Contact Points

| Issue | Check |
|-------|-------|
| API Key | https://console.groq.com |
| Groq Status | https://status.groq.com |
| Python Docs | https://docs.python.org/3.10 |
| LangGraph Docs | https://python.langchain.com/docs/langgraph |
| Groq API Docs | https://console.groq.com/docs |

---

## 🎯 Preventive Measures

### Before you start:

```bash
# 1. Clean environment
rm -rf .env output __pycache__ src/__pycache__

# 2. Fresh virtualenv (optional but recommended)
rm -rf venv
python -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure API key
cp .env.example .env
# Edit .env

# 5. Validate
python test_setup.py
```

### After each major change:

```bash
# Clear cache
find . -type d -name __pycache__ -exec rm -r {} + 2>/dev/null

# Reinstall deps
pip install -r requirements.txt --force-reinstall

# Validate
python test_setup.py
```

---

## 📈 Performance Optimization

### For production use:

1. **Use smaller model for speed:**
   ```python
   model = "llama-3.1-8b-instant"  # 500ms vs 2-3s
   ```

2. **Reduce token budget:**
   ```python
   max_tokens = 1500  # vs 2000
   ```

3. **Batch projects:**
   ```bash
   python demo.py --mode batch  # Process 2+ projects
   ```

4. **Cache results:**
   ```python
   # Future: Add Redis caching
   ```

---

**Troubleshooting Guide v0.1** | HydroPulse | 2026-04-11
