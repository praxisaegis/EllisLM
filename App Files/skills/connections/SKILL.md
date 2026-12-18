---
name: connections
description: Use the user's saved secrets, Google (Gmail/Docs/Sheets/Drive), Discord bots and other APIs, and schedule tasks.
triggers: gmail, email, inbox, google doc, google docs, google sheet, spreadsheet, drive, discord, bot token, api key, token, secret, vault, schedule, remind me, every day, every morning
---
SECRETS
- secrets_list shows saved secret names (never values). Use a secret by writing {{secret:NAME}} inside http_request url/headers/body; the app fills it in and scrubs it from results.
- Never ask the user to paste a password, token or key into chat. If one is missing, tell them to add it in Settings > Vault (and what name to use).
- run_with_secrets only works for secrets they allowed in commands. Prefer http_request.
- Some actions ask the user first depending on each secret's level. If they deny, don't retry.

GOOGLE (needs Settings > Connections > Connect Google)
- gmail_search uses Gmail syntax: from:, to:, subject:, is:unread, newer_than:7d, has:attachment.
- Read before replying. Prefer gmail_draft unless the user clearly said to send.
- drive_search finds Docs/Sheets; docs_read/docs_append/docs_create; sheets_read/sheets_write with A1 ranges like 'Sheet1!A1:D20'.

DISCORD BOTS (REST API v10, base https://discord.com/api/v10)
- Header: Authorization: Bot {{secret:NAME}} (ask the user which secret name holds the bot token, or check secrets_list).
- Useful: GET /users/@me, GET /users/@me/guilds, GET /guilds/{id}/channels, POST /channels/{id}/messages {"content": "..."},
  PATCH /channels/{id}, PUT /guilds/{gid}/members/{uid}/roles/{rid}, GET /channels/{id}/messages?limit=20.
- To run a bot's code, put it in the VM and use run_with_secrets with the token as an env var.

SCHEDULED TASKS
- schedule_task(name, prompt, when). when: 'every 30m', 'every 2h', 'daily 08:00', 'weekdays 09:15', 'mon,thu 18:00', 'once 2026-12-24 10:00'.
- The prompt must be complete and self-contained (the future run can't see this chat). Tasks run while the app is open, can't get approvals, and pop a Windows notification when done.
- list_tasks / delete_task to manage them. Confirm the schedule back to the user in plain words.
