---
name: notify
description: Send a short Slack notice when a gate, a draft PR, or a stopped ticket waits for the person.
---

In these instructions, `oracle` means `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/oracle.py"`.

1. If this session operates in a Slack thread, reply in that thread. Do not send a second message.
2. Otherwise, find the channel in `oracle policy` (`notify.slack`). If it is empty, or if no Slack tool is connected, tell the person in this session and stop. The person can set it with `oracle desk --slack "#channel"`.
3. Send only to that channel. Use this form, with a maximum of four lines:
   - the decision that is necessary, and the initiative
   - your recommendation, and the strongest objection in one sentence
   - the link to the desk page or the PR
4. Do not put source code, secrets, customer data, or security findings in the message.
5. A Slack reply is not an approval.
