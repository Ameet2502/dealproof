# Running it

| Part | Where it runs | Published how |
|---|---|---|
| Backend, daily run, email, data | Google Apps Script in the **VC Daily** Sheet | By hand, steps below |
| Public page | GitHub Pages, `/live/` | By itself, after every tested change to `main` |
| Saved copy of the public list | Next to the page | Every few hours |
| Health check | GitHub Actions | 10:20, 16:20, 22:20 and 4:20 in India |

## What looks after it

- **The morning run** starts at about 7:48. If it stops, it tries once more after 45 minutes. If that fails too, you get an email.
- **The health check** opens the page as a stranger, checks the last run, the keys and that guests can't change anything. If something is wrong, GitHub emails you.
- **When Google is down**, the page shows the saved copy with its date. The chat and sign-in come back by themselves.
- **A backup** of all tabs goes to your own address every Sunday. **VC Daily**, **Email me a backup now** makes one at once.

## Choose what it looks for

It looks worldwide unless you say otherwise. Two ways to change that:

- **Once:** in the chat, ask for what you want, such as "Find 5 seed fintech startups in Brazil". Only startups whose own pages prove the place, stage and sector are added, and the answer says what was left out and why. A request with no detail gets a question back first.
- **Every morning:** say "from now on only early stage in India and the USA", or change **Sectors**, **Geography**, **Stages** and **Focus** in the **Settings** tab. **Geography** takes Global, countries, regions such as Europe, and big startup cities.

## Competitors

Sign in on the page, open **Competitors**, and press a sector or type a company and what it sells. It finds up to 10 rivals in India and 10 in the rest of the world. In the chat, "find competitors of Payneer" does the same.

- The AI may suggest names, but one is kept only if a page that was read names it. A country is shown only if a page ties it to that name, and otherwise the page says "Country not confirmed". An amount raised must follow that name, too. So some real rivals can be missing.
- Lists for a sector or a startup on the public list are visible to everyone. A list for any other company, such as your own, is visible only when you are signed in.
- One check uses up to 10 web searches and takes a minute or two.

## Investors

Each round in the news adds its investors to **Deals**, and each fund a VC raises goes to **Funds**. The **VCs** tab is worked out from both after every run, so only your own notes in it are kept. Startups from your list or from Tracxn never feed these tabs. Ask the chat about one VC, and it reads a year of news about it.

## Put a new version of the script live

1. Raise `VERSION` at the top of `apps_script/Code.gs`, and wait until the tests on GitHub are green.
2. In the Sheet, open **Extensions**, **Apps Script**. Replace everything with the new file and press **Save**.
3. Choose `setup` and press **Run**. It adds new tabs and settings, and never deletes rows.
4. Press **Deploy**, **Manage deployments**, the pencil, **New version**, **Deploy**. The address stays the same.
5. In GitHub, open **Actions**, **Health check**, **Run workflow**. It should show the new version number.

## Go back to the last good version

- **Script:** **Deploy**, **Manage deployments**, the pencil, choose the older version, **Deploy**. For the morning run, also paste the older file, because the timer always uses the saved code.
- **Page:** on GitHub, open the bad change and press **Revert**. The older page is live again after its tests.

## When something is wrong

| You see | Do this |
|---|---|
| "The morning run last finished on..." | Open the **Log** tab for the reason. Then choose **VC Daily**, **Send today's email now**. If the timer is gone, choose **Set up or repair** |
| "The backend did not answer" | Usually Google, for a few minutes. Run the health check again. If it stays, check that the deployment still says **Anyone** |
| "No AI key is saved", or the chat says the AI is busy all day | Add or change the key: **VC Daily**, **Add or change a key**. Free limits start again the next day |
| Very few new startups | The end of the email says how many were left out, and why. Widen **Geography** or **Stages** in Settings, or add a second search key |
| Rows deleted by mistake | In the Sheet: **File**, **Version history**. Older than that: open the CSV from the last backup and paste the rows back |
| A key may have leaked | Delete it on the provider's site first, then save a new one |
| The passcode may have leaked | **VC Daily**, **Set the passcode for your page**. This signs everyone out |
| Someone asks for a correction or removal | Fix or delete the row in **Startups**, and its rows in **Timeline** and **Reports**. The page follows at once, the saved copy within a few hours. For a removal, also run **Publish** in GitHub so the copy goes now |

## Limits to know

- Google allows a script 6 minutes per run, 90 minutes of timed runs a day and about 30 calls at the same moment on a free account. The page's saved copy still opens when that is used up.
- The page shows the newest 150 startups, 250 investors, 500 deals and 80 funds. The Sheet keeps all of them.
- Investors come only from rounds the news reported, so a VC's list is what was seen, not its whole portfolio.
- The free AI and search plans can change or be slow. The script switches between services by itself.

# Running DealProof

DealProof is the second system in this repository. It checks a pitch deck against the company's own papers. It needs a server and a database, so it runs on Render with a Neon database.

## Settings on Render

| Setting | What it is |
|---|---|
| `TEAM_CODE` | The only password. Render makes it up: open the service, **Environment**, and press the eye next to it. Change it there to shut everyone out |
| `DATABASE_URL` | The connection address from Neon. Until it is set, nothing is kept after a restart |
| `LLM_API_KEY` | The Groq key. Without it, built-in rules read the decks |
| `TAVILY_API_KEY`, `EXA_API_KEY` | Web search. Optional |

The rest is filled in by `render.yaml`.

## Who gets which link

Anyone can open the plain address with no code. They see the startups VC Daily found and what the first looks confirmed, and can change nothing. Set `PUBLIC` to `0` on Render to close it.

For the rest, open **Fund settings**, **Share links**. The guest link lets VCs read the queue, startups and checks, and change nothing. The team link opens everything, including delete. Changing the team code switches both links off at once.

## Look after it

- **Backup:** **Fund settings**, **Download a full backup**, once a week. Neon's free plan keeps only a few hours of history, so this file is the real safety net. To put it back: `python -m dealproof.backup load IIC backup.zip` with `DATABASE_URL` set. It adds what is missing and never overwrites.
- **Activity:** the same place shows who signed in and what they changed.
- **Alarm:** in GitHub, open **Settings**, **Secrets and variables**, **Actions**, and add a secret `DEALPROOF_URL` with the main address. The health check then looks at DealProof four times a day too, and GitHub emails you when something is wrong.

## When something is wrong with DealProof

| You see | Do this |
|---|---|
| The first page takes about a minute | A free Render server sleeps after 15 quiet minutes. The paid plan doesn't sleep |
| "Took longer than 240 seconds to read" | The deck is mostly large pictures. Ask for a PDF with real text, or raise `READ_SECONDS` |
| "Needs more memory than this server allows" | The file is damaged or unusually heavy. Export it again |
| "The storage is full" | Download a backup, then delete old deals |
| "Too many wrong codes" | Wait 10 minutes. Only that visitor is locked out |
| A deck stays in "Reading files" | The server restarted during the check. It starts again by itself after 15 minutes, three times at most |
| A new version is broken | Render: **Events**, the last good deploy, **Rollback** |

## What it can and can't tell you

- It compares a deck with the papers the founders gave. Papers can be false too, so look the company up in the official register before you invest.
- "Not proven" is not an accusation. It means nothing on file settles it.
- Figures it couldn't read are listed at the end of each report. Check those by eye.
- Text read from pictures can have a wrong digit. Such pages are named in the report.

# VC Daily and DealProof together

1. **Found.** VC Daily finds a startup each morning.
2. **First look.** A minute later it sends up to 5 new ones to DealProof, which reads public pages about the round, founders, customers and trouble. No deck is needed.
3. **Contacted.** You send the email DealProof drafted, and ask for the deck and accounts.
4. **Deck checked.** Upload them in DealProof. Each claim is compared with the papers.
5. **Decided.** You choose. The result shows in the Sheet's **DealProof View** column the next morning.

To connect them: in DealProof open **Fund settings**, **Share links**, and copy the line for VC Daily. In the Sheet choose **VC Daily**, **Add or change a key**, **DealProof**, and paste it. That key can only ask for first looks. In the chat, "check Payneer" does one at once.

- A first look answers "is this worth a call?". It never says "invest", because public pages can't prove revenue, loans or shareholding.
- Each one uses 3 web searches of DealProof's own key, with at most 30 looks a day (`LOOKS_PER_DAY`).
- Startups from your own list and from Tracxn are not sent by themselves. Visitors of the public page never see a verdict.
- "Look closer first" means a public page mentions trouble. Read that page before you act on it.

# Emails to founders

They are drafts until a person sends them. **Open in email** always works and uses your own mail app. Sending straight from DealProof is built, and **off**.

To use it one day, sign in to the Google account that founders should hear from:

1. Open script.google.com, **New project**, paste `apps_script/Mailer.gs`, **Save**.
2. Choose `setup`, press **Run**, and allow it.
3. **Deploy**, **New deployment**, **Web app**. Execute as **Me**, access **Anyone**. **Deploy**.
4. Choose `connection`, press **Run**. Copy the line in the log into the Render setting `VC_MAIL_RELAY`, and the address into `VC_MAIL_FROM`.
5. Run `turnOn` in the script, and switch it on in DealProof under **Outreach**. Both must be on.

- You still press **Send this email** for every single one. At most 25 go out a day.
- To stop everything at once, run `turnOff` in the script or press **Switch off** in DealProof.
- If the address changes, DealProof switches itself off until you agree again.
- If you run a company yourself, choose its field under **Fund settings**. DealProof then writes no emails to startups in that field, because you compete with them. A colleague should handle those. Founders never see this setting.
