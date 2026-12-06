# Jenkins uses SCM polling instead of a GitHub webhook

**Status:** Accepted

**Context:** Jenkins runs in a container on a laptop. GitHub cannot reach it, so a push webhook never arrives.

**Options:** (1) ngrok tunnel plus webhook, (2) SCM polling every 2 minutes, (3) manual builds.

**Decision:** `pollSCM('H/2 * * * *')`.

**Why:** No extra account, tunnel URL or public exposure of the Jenkins admin page. Delay of at most 2 minutes is fine because GitHub Actions already gives fast PR feedback; Jenkins only ships merged code.

**Cost:** Up to 2 minutes of lag and a small amount of polling traffic. If the demo needs instant triggers, switch to ngrok without changing the Jenkinsfile.

**AI use:** Drafted by AI, edited by us.
