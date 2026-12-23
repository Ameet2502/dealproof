# Security

**Found a hole?** Please don't open a public issue. Use **Report a vulnerability** in this repository's **Security** tab. If that button is missing, open an issue that says only "Security contact please", with no details.

## How it is protected

- **Keys and the passcode** live in the script's private storage at Google. They are never in the Sheet, this repository, the page or a backup. A saved key is never sent back out.
- **The passcode** is stored salted and hashed. Ten wrong tries close sign-in for 15 minutes. A sign-in lasts 30 days, and a new passcode ends all of them.
- **Guests** can read the public list and ask a limited number of questions. The guest chat has no tools and can't change, search or send anything.
- **Text from the web** is treated as data. It can't run as a formula in the Sheet or as code on the page, and the page's content policy blocks outside scripts.
- **Every change** is tested before it is published. Libraries are locked by fingerprint, build steps are pinned, and code and history are scanned each week.

## Known limits

- One passcode is shared by the whole team, so the log can't say who did what.
- A stranger can lock new sign-ins for 15 minutes by typing wrong passcodes. People who are already signed in are not affected.
- The backend runs under one Google account. Whoever controls that account controls everything, so keep 2-step verification on.
