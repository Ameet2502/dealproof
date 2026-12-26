# The daily engine in a Google Sheet

It runs on Google's computers with your laptop off, sends from your own Gmail, and needs no app password. It works without Claude and without Tracxn.

1. Open [sheets.new](https://sheets.new) in the Google account that should get the email. Name the Sheet **VC Daily**.
2. Open **Extensions**, then **Apps Script**. Delete what is there, paste everything from `Code.gs`, and press the save icon.
3. In the menu next to **Debug**, choose **setup**. Press **Run**, then **Review permissions**, choose your account and allow access. Google shows a warning because the script is your own and not in its store. Press **Advanced**, then **Go to project**.
4. Go back to the Sheet and reload the page. A **VC Daily** menu appears next to Help.
5. Open **VC Daily**, then **Add or change a key**, and add your keys: Tavily or Exa for web search, Groq or Gemini for reasoning. Keys are saved in the script's private storage, not in the Sheet. Anyone you make an **editor** of the Sheet can also open the script and use them, so share it as **Viewer**.
6. Choose **VC Daily**, then **Send today's email now** to get the first one. After that it comes at about 7:48 every morning.

Change your sectors in the **Settings** tab. Mark startups Shortlisted or Passed in the **Startups** tab. To score them in the full app, download that tab as CSV and use **Import a list**.

**Chat with it:** type in the first column of the **Chat** tab and the answer appears beside it, also in the Sheets app on your phone. Type **undo** to take back the last change. On a browser signed in to one Google account you can also use **VC Daily**, then **Ask the agent**, for a side panel. It needs a Groq or Gemini key, and a search key to look things up. Ask for startups, research or a view, or tell it to change the Sheet: add and update startups, shortlist, put names on My list, change your sectors, or run the daily search now. It names its sources, lists every change and has an **Undo** button. It can't delete rows, change where the email goes, or write to anyone.

**Startups over time:** the **Timeline** tab keeps a dated history of each startup: rounds, accounts, people, trouble, deals and growth, each with its source. News in the free feeds is matched to your startups every day. The agent also looks again by itself: shortlisted and contacted startups every week, new ones every month, passed ones every 3 months. The first look goes back a year. Changes come in the email, and the chat can read them. If you paste newer Tracxn rows on **My list**, what moved goes on the timeline too, and stays in your Sheet.

**Focus:** write your own words in the **Focus** setting, such as *AI agents for fintech*. Each morning the agent also hunts the web for early Indian startups that fit, even if no round was announced. It keeps only names that are printed on the pages it read.

**Best of 20:** choose **VC Daily**, then **Find the best startups, 20 for each filter**, or tell the chat to start it. It also runs by itself on the weekday in **Best of 20 runs on**. For each line of the **Filters** tab (sector, place, stage, what to look for) it takes up to 20 startups: from Tracxn when a Tracxn API token is saved, from My list, from the Sheet, and from the web. **Early** in the Stages column leaves out Series C and later, and rounds above about $100 million. It researches each one, scores all of them on seven parameters, and leaves a parameter blank when nothing is known. The best of every filter then meet: the AI ranks them, and a second pass attacks that ranking and corrects it. You get the result by email as an Excel file, and in the **Best picks** and **Long list** tabs. It takes 30 to 60 minutes in the background and about 110 web searches. The AI sees only the names of Tracxn companies, unless you set **AI may read Tracxn details** to YES. After the research it leaves out startups that turn out to be too late (Series C, more than $100 million raised, a billion-dollar valuation), whose last round is more than three years old, or that are in another country, and looks for others to take their place. A page that repeats an old round doesn't make it new: the first page that reported the amount gives the date. In each filter, startups that show revenue, growth or profit come first. **Tracxn Link** opens a web search for the startup's Tracxn page, so that you can read its financials there yourself: the script never opens or copies Tracxn's pages. Up to a quarter of each list comes from Y Combinator's newest batches, read from the open data of [yc-oss/api](https://github.com/yc-oss/api). **Geography** in the Filters tab takes a country, a city or a region such as India, Southeast Asia or APAC. A wide region is searched one country at a time.

**Choose the best again, without new searches** scores and compares the Long list as it is now. Use it after you corrected or deleted rows.

**Tracxn by hand:** on Tracxn, select the rows you want, copy them, and paste them in the **Tracxn picks** tab under the right filter name. Whole rows, one field a line or only names all work, and yours are always taken first. A person does the copying, because Tracxn's terms don't allow robots, and only a short list for your own work. The search service and the AI get only the names.

**Tracxn API:** if your plan has API access, copy the access token from Tracxn (Data Solutions, API and Developer Tools) and paste it under **Add or change a key**. In the Filters tab, **Tracxn Feed** must be the feed's exact name in Tracxn.

**Search budget:** Tavily's free plan gives 1,000 credits a month and one search costs one credit. **Web searches per month** in the Settings tab (900) is spread over the days left, so it never runs out early, and the rest is for the chat.

To have the agent look into companies you choose, put their names in the **My list** tab, or paste an export from a database whose licence lets you use it this way. Any column order works. It researches a few each morning on the public web. What you paste stays in your Sheet: the AI and the search services get only the company name.

**A web page for it (dashboard and chat):**

1. In the Sheet, choose **VC Daily**, then **Set the passcode for your page**. Use at least 10 characters.
2. In the script, choose **Deploy**, **New deployment**, **Web app**. Set **Execute as** to **Me** and **Who has access** to **Anyone**, then press **Deploy** and copy the web app address.
3. Put that address in `page/config.js` and push. GitHub Pages serves the page at `/live/`.

Anyone with the link sees startups from public news, the news and the openings. Notes, opinions, statuses, pasted lists, Tracxn data, changes, web research and the keys need the passcode. Visitors can also ask the chat about what the page shows, without the passcode: it answers from the public list only, has no tools, changes nothing and doesn't search the web. **Visitor questions per day** in the Settings tab (20) keeps your free AI limit for the morning run. Set **Public page** to **NO** in the Settings tab to close the page to guests.

**If something breaks:** a morning run that stops tries again after 45 minutes and emails you if that fails too. Every Sunday you get a zip of all tabs by email, without your keys. Set **Weekly backup email** to **NO** in the Settings tab to stop it. The rest is in [how to run it](../docs/OPERATIONS.md).

**Filters on the page:** you and every visitor can choose sectors, type of business, stage, round size, city, date, known revenue or a finished report, and put the list in order. The choice stays in that person's browser and changes nothing for anyone else or in the Sheet. **Copy link to this view** shares the same filters. Dollar rounds are counted at about ₹92 to the dollar when they are put into size groups.

**Full reports:** as the owner, open a startup on the page and press **Write a full report**, or tell the chat to write one. It takes about a minute and uses 7 searches and 3 AI questions. The report covers the product, team, money, customers, market, competitors, rules, risks and questions for the founder. Every fact carries the number of its source page, and a line is left out when its numbers aren't on that page. The part on price is arithmetic with its assumptions shown, and revenue is projected only from a reported figure. Reports are kept in the **Reports** tab. Visitors can read a finished report, except for startups from your own list, and **Print or save as PDF** makes a copy to hand in. Gemini is asked first for reports, and Groq when Gemini is busy.

**Tracxn exports through Google Drive:** save an export in your Drive with "tracxn" in its name, or in a folder with that name. Each morning the script reads new files (Excel, CSV or Google Sheets), puts the companies on **My list**, ranks them by your sectors and stage, and researches the best few. **Read Tracxn files from Drive now** does it at once. It asks Google for permission to read your Drive and never changes a file there. You run the export yourself, because Tracxn's terms don't allow robots on their site.

If you have a Tracxn account whose rules allow this use, choose **VC Daily**, then **Connect Tracxn**, and sign in on Tracxn's own site. It uses Tracxn's official connector and works only if your plan includes it. It never scrapes their pages.

The script can open only this Sheet, reads your Drive only for files and folders with "tracxn" in the name, and has no access to your inbox. News stories, your chat messages and the rows the chat reads go to the AI service you choose. Details you pasted or took from Tracxn are left out.
