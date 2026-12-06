Title: Skip robots.txt for documented public API hosts
Status: Accepted
Context: hacker-news.firebaseio.com serves a robots.txt that disallows crawlers, so our robots check blocked the official Hacker News API.
Options: (1) enforce robots.txt on every host, (2) skip it for documented APIs only, (3) scrape HTML pages instead
Decision: Option 2. Documented API hosts are exempt. Any other allow-listed host is still checked.
Why: robots.txt governs crawling of web pages. Official APIs are meant for programs. The project guide says to prefer official APIs over scraping.
Cost: The exemption list must be maintained. Rate limits and the User-Agent still apply to API hosts.
AI use: Drafted with AI, decision and wording checked by us.
