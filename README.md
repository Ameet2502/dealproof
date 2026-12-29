# DealProof

[![Publish](https://github.com/Ameet2502/dealproof/actions/workflows/pages.yml/badge.svg)](https://github.com/Ameet2502/dealproof/actions/workflows/pages.yml) [![Health check](https://github.com/Ameet2502/dealproof/actions/workflows/health.yml/badge.svg)](https://github.com/Ameet2502/dealproof/actions/workflows/health.yml) [![Security](https://github.com/Ameet2502/dealproof/actions/workflows/security.yml/badge.svg)](https://github.com/Ameet2502/dealproof/actions/workflows/security.yml)

**[Open the live page](https://ameet2502.github.io/dealproof/live/)**, [the demo with invented companies](https://ameet2502.github.io/dealproof/), [how to run it](docs/OPERATIONS.md) and [security](SECURITY.md).

A team of agents for venture capital. Every day it finds startups in your sectors, anywhere in the world or only in the places you choose, researches them, scores them and mails you the best ones with the founders, the round and any public accounts or deck. It also checks decks, drafts emails, watches your portfolio and finds investors for your own fund.

It runs on your own accounts and keys, with any AI model. Every decision and every email to a founder or investor waits for a person. DealProof is a working name.

## What happens each morning

1. **Find.** Reads startup news, searches the web for each sector and, if you connect it, asks Tracxn.
2. **Research.** Looks up founders, reported revenue or loss, and a public deck. When nothing is public, it says so.
3. **Rank.** Scores seven things: fundamentals, balance sheet, market trend, competition, the ask, fit with you, and evidence.
4. **Follow the investors.** Records who invested in each round and which VC raised a new fund.
5. **Mail.** Sends you new startups, who invested, new VC funds, market news and VC openings. Nothing is repeated.

You then open the review queue and shortlist or pass. A pitch deck is never needed. If you have one, upload it for a deeper check.

## Get the daily email, with your laptop off

Use the Google Sheet version in [`apps_script`](apps_script/README.md). It takes about 10 minutes, sends from your own Gmail with no app password, and keeps every startup, story and opening in a Sheet.

GitHub can send it instead, if you prefer. Add `VC_DIGEST_TO`, `VC_MAIL_FROM`, `VC_SMTP_HOST`, `VC_SMTP_USER`, `VC_SMTP_PASSWORD` and `TAVILY_API_KEY` under **Settings**, **Secrets and variables**, **Actions**, then run **Daily email** in the **Actions** tab. Use one of the two, or you'll get two emails.

## Run the full app on your computer

1. Install **Python 3.11 or newer** from [python.org](https://www.python.org/downloads/). On Windows, tick **Add Python to PATH** on the first screen.
2. Download this repository (green **Code** button, **Download ZIP**) and unzip it.
3. Windows: double-click `start.bat`. Mac or Linux: open a terminal in the folder and run `sh start.sh`.
4. Open **http://localhost:8000** and sign in with the code `change-this-code`.
5. Press **Load the demo** to see every page with invented companies.

Then open the file `.env` in Notepad, change the code on the `TEAMS=` line, save, and start the app again. On Mac, press Cmd+Shift+. to see files that start with a dot.

To run it in the browser instead, press **Code**, **Codespaces**, **Create codespace** on GitHub. To host it for a team, use `render.yaml` or Docker, both described below.

## Add an AI model

Without one, built-in rules and a small offline reader find the claims. The reader needs no key, no internet and has no daily limit. An AI model still finds more when the wording is unusual.

1. Create a free key at [console.groq.com/keys](https://console.groq.com/keys).
2. In `.env`, set `LLM_MODEL=openai/gpt-oss-120b` and paste the key after `LLM_API_KEY=`. Restart the app.

`LLM2_` and `LLM3_` settings add backups that take over when the first is busy.

**Decks are confidential.** Google says free Gemini API input may be used to improve its products and read by human reviewers, so use its free tier only with invented decks. Read any provider's data terms before you upload a real one. For full privacy, run a model on your own machine with [Ollama](https://ollama.com).

## Use Tracxn

- **Connect it.** Your Tracxn plan must include MCP access. Open **Agents**, press **Connect Tracxn** and sign in on Tracxn's site. The app never sees your password and keeps itself connected. It asks for at most 20 results a day, because each one costs a credit (`TRACXN_DAILY_RESULTS` changes this). Tracxn lists the exact search fields only to paying accounts, so this connection has been tested against a stand-in, not the real service.
- **Or import an export.** Open **Review queue**, then **Import a list**. A newer file updates the startups you already have.

The app doesn't log in to Tracxn's website with your password or scrape its pages, because Tracxn's terms don't allow it. Keep Tracxn data in your private app. Never put it in a public repository.

## The agents

| Stage | Agents |
|---|---|
| Run the desk | Lead agent, master flow |
| Find | Scout, sourcing, web finder, Tracxn agent, daily email |
| Rank | Trend watch, scorer, market researcher |
| Check | Claim finder, records reader, company matcher, verifier, critic, founder check |
| Decide | Memo writer, reference-call planner, term sheet reader, returns modeller |
| Reach out | Outreach, LP finder |
| Run the fund | Portfolio monitor, LP report writer |

Open **Agents** and press **Test every agent** to run each one on a case with a known answer. From a terminal, use `python -m dealproof.doctor`, and add `--live` to use your real keys.

The AI only finds and words things. Code checks that every quote is really in the source, reads numbers from the quote and sets every status. A deck can't talk its way to "verified".

## What the labels mean

- **Verified**: matches a public record or an official copy you got yourself.
- **Matches founder's papers**: the founder supplied the proof. Get an official copy before you rely on it.
- **Contradicted**: a record says something different.
- **Not proven**: nothing you've uploaded settles it.

## Grow it

- **More work at once:** set `DATABASE_URL` to a Postgres database and run `python -m dealproof.worker` on as many machines as you like. A crashed worker's deal is picked up by another after 15 minutes.
- **On a server:** put `DB_PASSWORD` and `SECRET_KEY` in `.env`, then run `docker compose up -d --scale worker=4`. Put it behind HTTPS and set `SECURE_COOKIES=1`.
- **On Render:** create a Blueprint from this repository. Use a Supabase or Neon database, because Render deletes a free database after 30 days.
- **Share one memory:** give the daily email the same `DATABASE_URL` and `SECRET_KEY` as the app, and set the `DIGEST_TEAM` variable to your team's name. The startups it finds then appear in your queue.
- **Share without a code:** **Fund settings**, **Share links** gives one link for guests, who can only read, and one for your team. Changing the team's code switches both off.
- **More teams:** `TEAMS=Fund A:code-a,Fund B:code-b`. Teams can't see each other's data.
- **From other software:** `POST /api/deals` with a `deck` file, then `GET /api/deals/ID`. Send `Authorization: Bearer YOUR-CODE`.
- **Another country:** add a file next to `dealproof/packs/india.py`.

## Limits

- Most startups don't publish decks or accounts. The daily email finds them only when a news story, filing report or the company itself has made them public.
- Scores order your reading. They don't predict which startup will win.
- The deck checker has been scored on invented startups only. Test it on real decks before you trust it. The fair tests are written by another AI and opened only after the checker is locked. Without an AI model, the last one (`hidden4.json`, all eight kinds of claim) gave this on its first run: 88% of false claims caught with records in the usual form, 72% with records in forms it had not seen, and 11 of 554 true claims wrongly flagged, all from one paper that never said its figures were in lakhs. That fault is fixed and the same test now gives 92% and 85% with none wrongly flagged, but that is a practice score. Slides that are only pictures score lower, as text recognition can misread them. Run `python tests/hidden.py hidden4.json` to repeat it, and `python tools/train_reader.py` to train the reader again.
- Decks that are all images can't be read yet. The report says which pages were skipped.
- Founder checks cover public work history only. Do them with the founder's knowledge. Reports are deleted after 180 days.
- Uploaded files are stored in the database without extra encryption. India's data protection rules apply to founders' personal data.
- This is a screening aid, not legal, tax or investment advice.

Run the tests with `python -m pytest tests`. Credits are in `NOTICE`.
