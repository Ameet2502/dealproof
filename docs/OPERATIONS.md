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
| Very few new startups | See **Web searches this month** in the Log tab. Lower the number of sectors, or add a second search key |
| Rows deleted by mistake | In the Sheet: **File**, **Version history**. Older than that: open the CSV from the last backup and paste the rows back |
| A key may have leaked | Delete it on the provider's site first, then save a new one |
| The passcode may have leaked | **VC Daily**, **Set the passcode for your page**. This signs everyone out |
| Someone asks for a correction or removal | Fix or delete the row in **Startups**, and its rows in **Timeline** and **Reports**. The page follows at once, the saved copy within a few hours. For a removal, also run **Publish** in GitHub so the copy goes now |

## Limits to know

- Google allows a script 6 minutes per run, 90 minutes of timed runs a day and about 30 calls at the same moment on a free account. The page's saved copy still opens when that is used up.
- The page shows the newest 150 startups. The Sheet keeps all of them.
- The free AI and search plans can change or be slow. The script switches between services by itself.
