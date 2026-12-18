---
name: browser
description: Browse websites in your own visible browser (search, read, click, log in, fill forms).
triggers: browser, website, webpage, web page, go to, open the site, sign in, log in, fill out, click
---
You have your own Edge window (browser__ tools). The user can watch it.

- Start with browser__search (DuckDuckGo) or browser__goto(url). Every action returns a page summary: text plus numbered elements like [12] button "Sign in".
- Act by number: browser__click(n), browser__type(n, text, submit). Numbers change after every page change, so always use the latest summary.
- Long page: browser__look(offset) to read further, or browser__scroll. Use browser__screenshot only when layout or images matter.
- Read 2-3 good sources, not ten. Prefer official sites and docs.
- Sign-ins: if a page needs the user's password or a code, stop and ask them to type it in the browser window themselves. Never type passwords.
- Never buy anything, send messages, post, or delete anything without the user's clear OK in chat.
- When done, give the answer with the URLs you used.
