---
name: security-audit
description: Security-test one of the user's own code repos (secrets, vulnerable dependencies, risky code) safely in the VM.
triggers: security test, security audit, cybersecurity, vulnerability, vulnerabilities, pentest, scan my repo, secrets scan
---
Only test code the user owns or has permission to test. Work in the Linux VM so nothing touches their PC.

1. Get the code into the VM: git clone the repo (or copy the folder) to ~/audit/<name>. Don't run its install scripts yet.
2. Secrets: install and run gitleaks (or trufflehog) over the full git history. Leaked keys are the #1 real-world problem.
3. Dependencies: pip-audit for Python (requirements.txt / pyproject), npm audit --omit=dev for Node, cargo audit for Rust.
4. Code: semgrep --config auto, plus bandit -r for Python. Check for: injected shell commands, SQL built from strings, eval/exec on input, path traversal, unsafe deserialization, missing auth checks, CORS *, debug mode on, hardcoded passwords.
5. Web apps: check security headers and run the app locally in the VM if it's simple; never attack anything that isn't the user's own machine.
6. Report: a table of findings by severity (critical/high/medium/low), each with file:line, why it matters, and the exact fix. Put real leaked secrets first and tell them to rotate them. Skip noise and duplicates.
If the repo is big, use agent() for each step to keep context small.
