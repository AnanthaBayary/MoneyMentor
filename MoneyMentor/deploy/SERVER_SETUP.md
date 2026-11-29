# Put MoneyMentor online with automatic daily updates

Goal: anyone can open a web link, and the data refreshes every weekday evening with nobody touching anything.
The project already contains the daily job (prices, F&O ban list, news, forecasts, warnings). It only needs a computer that
is always on and online. A small rented cloud server is that computer. It runs the job AND serves the dashboard.

## 1. Rent a small server (about 10 minutes)
Any provider works (AWS Lightsail, DigitalOcean, Oracle Cloud free tier, ...). Choose:
- **Region: India** (Mumbai or Bangalore). NSE tends to block foreign data-centre addresses, so an Indian server is safer.
- **Ubuntu 24.04**, **2 GB RAM** (go to 4 GB if the monthly retraining step is ever killed), 1-2 vCPU, 25 GB disk.
- Budget roughly USD 5-12 per month; check the provider's current price.
In the provider's **firewall / networking** page, allow inbound **TCP port 8501** (and 22 for SSH, normally already open).

## 2. Copy the project and install it
On your own computer (replace the address and key file with what the provider gives you):
```
scp -i yourkey.pem ui1_updated.zip ubuntu@SERVER_IP:~
ssh -i yourkey.pem ubuntu@SERVER_IP
```
On the server:
```
sudo apt update && sudo apt install -y python3-venv unzip
sudo timedatectl set-timezone Asia/Kolkata
unzip ui1_updated.zip
cd ui1
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 3. Try it once by hand
```
.venv/bin/python start.py --headless
```
Open `http://SERVER_IP:8501` in your browser. The scheduler starts a catch-up job straight away because the data is old,
so the first refresh can take a while (follow it with `tail -f logs/scheduler.log`). Press Ctrl+C when you have seen it work.

## 4. Make it permanent (starts at boot, restarts if it crashes)
```
sudo cp deploy/moneymentor.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now moneymentor
```
Useful commands: `sudo systemctl status moneymentor`, `sudo journalctl -u moneymentor -n 50`, `sudo systemctl restart moneymentor`.

Share `http://SERVER_IP:8501`. A custom domain with https is optional and can be added later with a reverse proxy such as Caddy.

## 5. What happens from now on, with no one doing anything
- Every weekday after 18:30 IST the job downloads new prices, F&O ban data and NSE announcements, checks data quality,
  rebuilds connectedness and forecasts, and the dashboard shows them. Retraining runs about every 30 days.
- If a download fails, the job keeps the previous data and retries (3 attempts); the dashboard sidebar shows the status.
- If the server stops updating, the Overview page shows a stale-data warning once prices are more than 4 days old.

## Honest limits
- Yahoo Finance and NSE endpoints are unofficial and can change or rate-limit without notice. Your own `docs/AUTOMATION.md`
  lists live downloads and long unattended runs as **not yet tested**. Watch the first week, then check once a month.
- Unattended means no daily action, not never. Ubuntu security updates install themselves; occasionally a data source needs a code fix.
- The dashboard has no login: anyone with the link can see it. Keep that in mind for the data it shows.
- Cheaper free alternative (Streamlit Community Cloud + a GitHub scheduled workflow) exists, but GitHub's servers are outside India
  and NSE often blocks them, so the news and ban-list steps would likely fail. A server in India avoids that.
