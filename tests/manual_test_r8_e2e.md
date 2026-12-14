# R8 End-to-End Acceptance Test Procedure

## Test Environment
- **Platform:** Windows
- **Date:** 2026-11-09
- **Model:** TinyLlama/TinyLlama-1.1B-Chat-v0.6
- **File:** ggml-model-q4_0.gguf (607.2 MiB)
- **Revision:** bf9ae1c8bf026667e6f810768de259bb4a7f4777

## Prerequisites
1. Arnold application installed/built
2. Internet connection for initial download
3. llama-server executable available (e.g., from llama.cpp releases)
4. No existing model files for this specific model

## Live Metadata Verification (✅ Completed)
```json
{
  "ok": true,
  "repo_id": "TinyLlama/TinyLlama-1.1B-Chat-v0.6",
  "revision": "bf9ae1c8bf026667e6f810768de259bb4a7f4777",
  "files": [
    {
      "name": "ggml-model-q4_0.gguf",
      "path": "ggml-model-q4_0.gguf",
      "size": 636725760,
      "size_text": "607.2 MiB"
    }
  ]
}
```

---

## Test Steps

### Step 1: Discover and Select a Model
**Action:**
1. Launch Arnold application: `.venv\Scripts\python.exe main.py`
2. Navigate to Models tab
3. In the HuggingFace repo field, enter: `TinyLlama/TinyLlama-1.1B-Chat-v0.6`
4. Click "List Files"

**Expected Result:**
- Files list populates with `ggml-model-q4_0.gguf` (607.2 MiB)
- Repository metadata displayed correctly

**Evidence:** ⬜ Pending manual verification

---

### Step 2: Download Actual Weights
**Action:**
1. In the file list, select `ggml-model-q4_0.gguf`
2. Click "Download" button

**Expected Result:**
- Download progress shown in Jobs section
- Progress bar updates with byte transfer
- State transitions: Starting → Downloading → Complete

**Evidence:** ⬜ Pending manual verification

---

### Step 3: See Valid Completed Entry in Downloaded
**Action:**
1. After download completes, click "Downloaded" tab

**Expected Result:**
- New entry appears with:
  - Model name: TinyLlama-1.1B-Chat-v0.6
  - File path: points to downloaded .gguf file
  - Status: "available" (green indicator)

**Evidence:** ⬜ Pending manual verification

---

### Step 4: Use in Chat and Wait for Readiness
**Action:**
1. In the Downloaded tab, click "Use in Chat" on the model entry
2. If prompted about switching models, confirm "Yes"
3. Wait for runtime to initialize

**Expected Result:**
- Mode switches to "Local"
- Status shows "Ready" after llama-server starts
- Model ID discovered and displayed

**Evidence:** ⬜ Pending manual verification

---

### Step 5: Complete Two Conversation Turns
**Action:**
1. In the chat input, type: "Hello, how are you?"
2. Click "Send" button
3. Wait for response to complete
4. Type a follow-up: "What can you help me with?"
5. Click "Send" button
6. Wait for response

**Expected Result:**
- Both user messages appear in transcript
- Both assistant responses appear in transcript
- History contains 4 messages (2 user + 2 assistant)

**Evidence:** ⬜ Pending manual verification

---

### Step 6: Stream a Response and Stop It
**Action:**
1. Type: "Tell me a long story about a robot"
2. Click "Send" and immediately click "Stop"
3. Observe the partial response

**Expected Result:**
- Partial response appears in transcript
- "Stop" button stops the generation
- History does NOT include the incomplete turn

**Evidence:** ⬜ Pending manual verification

---

### Step 7: Restart Arnold
**Action:**
1. Close Arnold application completely
2. Re-launch Arnold application
3. Navigate to Models tab
4. Click "Downloaded" tab

**Expected Result:**
- Previously downloaded model entry still appears
- File path points to existing downloaded file
- Status shows "available"

**Evidence:** ⬜ Pending manual verification

---

### Step 8: Load Existing File and Chat Without Internet
**Action:**
1. Disconnect from internet (disable Wi-Fi/Ethernet)
2. Click "Use in Chat" on the existing model
3. Wait for runtime to start
4. Send a message: "Hello again"

**Expected Result:**
- Local runtime starts successfully
- Model loads from local cache
- Response generated without internet
- Chat works normally

**Evidence:** ⬜ Pending manual verification

---

### Step 9: Unload and Exit Without Orphan Processes
**Action:**
1. Click appropriate "Unload" or "Stop" button to stop local runtime
2. Close Arnold application
3. Check Task Manager for any orphaned llama-server processes

**Expected Result:**
- No orphan llama-server processes running
- Clean application exit

**Evidence:** ⬜ Pending manual verification

---

## Acceptance Criteria Summary

| Step | Criteria | Status |
|------|----------|--------|
| 1 | Model discovered and listed | ⬜ Pending |
| 2 | Weights downloaded successfully | ⬜ Pending |
| 3 | Valid entry in Downloaded tab | ⬜ Pending |
| 4 | Runtime starts and shows Ready | ⬜ Pending |
| 5 | Two complete conversation turns | ⬜ Pending |
| 6 | Streaming works, Stop works | ⬜ Pending |
| 7 | Restart preserves downloaded model | ⬜ Pending |
| 8 | Offline chat works | ⬜ Pending |
| 9 | Clean exit, no orphan processes | ⬜ Pending |

---

## Instructions for Manual Tester

1. **Launch Command:** `.venv\Scripts\python.exe main.py` from project root
2. **Model Repository:** `TinyLlama/TinyLlama-1.1B-Chat-v0.6`
3. **File to Download:** `ggml-model-q4_0.gguf` (607.2 MiB)
4. **Expected Download Time:** ~5-10 minutes depending on connection

## Critical Notes

- **This test requires actual GUI interaction on a machine with display**
- **A cached file from prior testing does NOT satisfy this gate**
- **Do NOT delete shared HuggingFace cache to force testing**
- **If any step fails, document the error and take screenshot**
- **All 9 steps must pass for R8 acceptance**

---

## Status: ACCEPTANCE PENDING

This test cannot be automated without a display. Manual verification required.