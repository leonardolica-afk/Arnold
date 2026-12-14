## Arnold Development Guidelines

### Core Principles
- Preserve the existing dark UI, Model Library, API chat, and B1–B2.
- Implement only the current requested step. No unrelated refactoring.
- Inspect existing code before editing; reuse working components.
- A reported passing suite does not replace end-to-end verification.
- Never remove, skip, or weaken a failing test to claim success.
- No global upgrades, OmniRoute/OpenCode changes, or unrelated upgrades.
- Keep credentials out of source, logs, and ordinary settings.
- Automated tests use fixtures; real weights/inference require explicit user-triggered operation.

### Step Completion Checklist
Each step must end with:
1. Changed files listed
2. Actual tests run (not just assertions)
3. Remaining manual checks identified
4. Status checkpoint updated in docs/STATUS.md
5. Then stop - wait for next instruction

### Task Status Labels
- **completed**: Fully working, verified end-to-end
- **acceptance pending**: Code implemented but requires manual user verification
- **blocked**: Waiting on external dependency or decision

### Testing Rules
- Always run the full test suite before marking complete
- If tests pass but UI behavior is wrong, investigate and fix
- Never assume test coverage == functional verification
