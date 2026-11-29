# Free hosting with automatic daily updates (no server, no card)

Two free services work together:
- **GitHub Actions** runs your daily job on GitHub's computers every weekday evening and saves the new data into your repository.
- **Streamlit Community Cloud** shows the dashboard at a public link and redeploys by itself whenever the repository changes.

The workflow file is already in the project: `.github/workflows/daily-refresh.yml`.

## Setup (about 30 minutes, once)
1. **Accounts.** Create a free account at github.com. At share.streamlit.io choose "Continue with GitHub".
2. **New repository.** On GitHub click New repository, name it `moneymentor`, choose Public (unlimited free Actions minutes; Private also works
   with 2,000 free minutes a month), and do not add a README.
3. **Upload the project.** The project has about 2,400 files, so the website's drag-and-drop upload will not do. Use **GitHub Desktop**
   (free): File > Add local repository > choose the unzipped `ui1` folder > "create a repository" > Commit > Publish repository.
   Check the hidden `.github` folder is included; the workflow lives there. (Command-line users: `git init`, `git add .`, `git commit`,
   `git remote add origin ...`, `git push -u origin main`.) The files must be at the top level of the repository, not inside a `ui1` subfolder.
4. **Deploy the dashboard.** At share.streamlit.io click Create app > pick your repository > branch `main` >
   Main file path `app/dashboard.py` > Advanced settings > Python 3.12 > Deploy. You get a public link like `https://yourname-moneymentor.streamlit.app`.
5. **First refresh now, not tonight.** On GitHub open the Actions tab > "Daily data refresh" > Run workflow. It takes roughly 15-60 minutes.
   When it finishes it commits new data and the dashboard reloads with it.

## After that, with nobody doing anything
Every weekday at about 19:30 IST the workflow downloads prices, the F&O ban list and NSE announcements, checks data quality, rebuilds
connectedness and forecasts, commits the results, and the dashboard updates itself.

## On presentation day
- An hour before: Actions tab > Run workflow, then open your link and look at the "Data as of" line on Overview.
- Free apps go to sleep when nobody visits. If you see a "get this app back up" button, press it and wait about 30 seconds. Open the link 10 minutes before you start.
- Keep a backup: screenshots of every tab, and `python start.py` on your own laptop, in case the venue Wi-Fi fails.

## Honest limits
- **Nothing here was tested on GitHub or Streamlit Cloud.** Run it once a few days before the presentation, not the night before.
- **NSE may block GitHub's computers** (they are outside India). Prices come from Yahoo and should work; Yahoo sometimes rate-limits, and the job retries.
  If NSE blocks, the F&O ban list and news stay at their old dates. The dashboard then says so (a blue note under "Data as of"),
  and prices and forecasts still update. The job is built to keep old data rather than break.
- **Retraining is skipped** in the free workflow (it is about 20 minutes of computing every 30 days). The saved model evaluations stay as they are;
  the daily forecasts use them. Run `python start.py --force-retrain`-style retraining on your laptop and push the result if you ever need it.
- GitHub can start scheduled runs late, and may pause them if the repository sees no activity for about 60 days.
- Each daily commit adds some data to the repository. That is fine for weeks or months, not for years.
