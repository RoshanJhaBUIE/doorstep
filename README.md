# Doorstep

A neighbourhood store's whole book, on a phone. The shopkeeper writes one line and it becomes a bill, a payment or a delivery. Customers write a list, the way they always have, and the shop's prices fill in beside it.

Python's standard library, SQLite and plain JavaScript. Nothing to install, no build step, and the data is one file that belongs to the shop.

**Start here:** [what you need](#what-you-need) · [try it in five minutes](#try-it-in-five-minutes) · [run it for a real shop](#run-it-for-a-real-shop) · [look after it](#look-after-it) · [what it does not do](#what-it-does-not-do). For the idea behind it, download [docs/how-it-works.html](docs/how-it-works.html) and open it in a browser: two minutes.

It has not run in a real shop yet.

## One line does the work

The shop has one pen, always at the foot of the page. Type or say:

| You write | It becomes |
|---|---|
| `2 atta 5 kg, 4 maggi` | a bill, with prices |
| `mousumi paid 200 upi` | a payment in her khata (credit book) |
| `electricity 840` | money spent |
| `came 20 maggi at 44` | stock that came in, with its cost |
| `maggi price 59` | a new price |
| `how much did I sell last week?` | the answer |

It understands English, and Bengali and Hindi words in their own script or in Latin letters. This runs without AI. You always see the slip before it is saved.

## For the shop

- **Bills** with cash, a UPI QR code, khata or a split; returns, estimates, bulk prices, discounts, loose goods by weight, barcode scan; print on 58 mm, 80 mm or A4. Works without internet and sends the bills later.
- **Khata** for each family, with reminders to send and an evening count of the drawer.
- **Stock** in batches with expiry dates, warnings at 90, 60 and 30 days, a use-soon price, what to buy, five items to count each day, price labels.
- **Suppliers**: bills by hand or from a photo, what you owe, payments, goods sent back.
- **Home orders** on delivery rounds with a time, an area and a number of places. The shop asks before it swaps an item.
- **Reports**: profit, money in and out, what you own and owe, best sellers, money asleep in slow goods, a two-week cash forecast, and the GST sheets a tax adviser asks for. Every one exports to a sheet.
- **Helpers** sign in as counter or rider. They do not see buying prices or profit, and every change carries a name.
- **Whom to write to today**: who runs low, who stopped coming, who owes. The message is ready; the shop presses send.

## For customers

- **Write, say or photograph a list** in Bengali, Hindi or English. A shop's customers need no app and no password.
- **One list for the whole family**, on every phone at home.
- **Standing orders**, such as milk every morning, with a pause for holidays.
- **Para price**: when the neighbourhood buys enough of one thing, everybody pays less, also those who bought before.
- Points, coupons, ratings, "tell me when it is back", a shelf photo to buy from, medicine expiry reminders, and referral codes (one level; the shop pays by hand after delivery).

## What you need

| | To try it on your computer | For a real shop |
|---|---|---|
| Computer | Any with Python 3.11 or newer | A small Linux server that is always on. One shop takes about 40 MB of memory |
| Packages | None | None needed. `cryptography` is optional, for notices while the page is closed |
| Web address | No | Yes, with HTTPS. Without it the phones cannot use the microphone, the camera scanner, notices or offline mode |
| Shop's goods | No, the demo has its own | A list with name, price and quantity, from Excel or other billing software |
| Accounts elsewhere | No | None needed. Claude, Razorpay, MSG91 and Shiprocket are optional |

It is made and tested on Linux with Python 3.11 to 3.14. macOS should work the same way. On Windows, write `python` for `python3` and run `pip install tzdata` once; nobody has tested that yet.

## Try it in five minutes

1. Get the code: **Code > Download ZIP** on this page, or `git clone`. Open a terminal in the folder with `doorstep.py`.
2. Fill a made-up shop. It lives in its own folder, so you can delete it afterwards.

   ```bash
   export DOORSTEP_DATA="$HOME/doorstep-demo"
   python3 doorstep.py demo
   ```

   It prints the page of one made-up customer and the names and passwords of two helpers.
3. Set the shop's password. It needs 8 characters or more, and nothing shows on the screen while you type.

   ```bash
   python3 doorstep.py password
   ```

4. Start it, and leave the terminal open.

   ```bash
   python3 doorstep.py serve
   ```

5. Open both sides in a browser on the same computer:
   - customers: <http://127.0.0.1:8799>
   - the shop: <http://127.0.0.1:8799/shop.html>, with your password and no name

Then try this:

| Do | See |
|---|---|
| In the shop, write `2 atta 5 kg, 4 maggi` in the line at the foot of the page | A bill with prices. Pick Cash and it is on today's page |
| Write `mousumi paid 200 upi` | Her khata goes down |
| As a customer, write a list and send it | It appears under **Orders** in the shop |
| Accept it, send it out, deliver it | The customer's page follows each step |
| Open **Reports > Profit** | Six weeks of trade |

Press Ctrl+C to stop. Delete the folder `doorstep-demo` in your home folder to remove everything.

## Run it for a real shop

You need a Linux server, a web address that points to it, and about an hour. The steps use a shop called `maa-tara`; use your own short name.

**1. Put the code on the server** in `~/doorstep`, so that `~/doorstep/doorstep.py` exists.

**2. Make the shop.** It asks for the owner's password and prints the port.

```bash
cd ~/doorstep
python3 doorstep.py add maa-tara
```

**3. Start it, now and after every restart of the server.**

```bash
mkdir -p ~/.config/systemd/user
cp deploy/doorstep@.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now doorstep@maa-tara
loginctl enable-linger
```

Check it: `curl http://127.0.0.1:8801/` prints a page that begins with `<!doctype html>`. `python3 doorstep.py shops` shows the port.

**4. Give it an address.** The app listens on the server itself only, so a web server with HTTPS goes in front. With [Caddy](https://caddyserver.com/docs/install), put this in its Caddyfile and reload Caddy. It gets the certificate by itself.

```
shop.example.com {
	encode zstd gzip
	reverse_proxy 127.0.0.1:8801
}
```

Another proxy works too, when it keeps the `Host` header and sets `X-Forwarded-Proto: https`. Never open the app's port to the internet.

**5. Set up the shop** at `https://shop.example.com/shop.html`:

1. **More:** name, phone, address, UPI ID, GST, printer, delivery charge.
2. **Stock > Bring in a sheet:** copy the rows with their headings from Excel or your billing software. Headings such as Item Name, MRP, Closing Stock and Expiry are found by themselves. You see what was understood before it is saved.
3. **People > Add a family:** the open dues from the paper khata.
4. **Orders > Rounds:** when deliveries leave, for which area, and how many fit.
5. **More > Who helps you:** a name and password for each helper, as counter or rider.
6. **More > For your counter:** print the poster with the QR code. Customers scan it and write their list.

Run it beside your old way for a few weeks before you trust it alone. Ask your tax adviser to look at the first bills.

### Reading photos with Claude (optional)

Typed lists work without it. To read photos of lists and supplier bills, get an API key from [Anthropic](https://platform.claude.com), which charges for use, and put it in a file only you can read:

```bash
mkdir -p ~/.config/doorstep
nano ~/.config/doorstep/env        # one line: ANTHROPIC_API_KEY=your-key
chmod 600 ~/.config/doorstep/env
systemctl --user restart doorstep@maa-tara
```

Each photo is sent to Anthropic and is not kept by this app. A small model reads; a larger one helps with photos it is not sure of; the app itself finds the items. The limit is 40 readings a day, and you can change it under **More**.

### Notices on phones (optional)

`sudo apt install python3-cryptography` on Debian or Ubuntu, then restart the shop. Each phone switches them on for itself.

## Look after it

| You want to | Do |
|---|---|
| **Keep a copy** | One is made every morning in `backups/` in the shop's folder, and 14 are kept. They are on the same disk, so copy that folder to another place too |
| **Take the data away** | **Reports > Take everything with you** gives every table as a sheet |
| **Go back to a copy** | Stop the shop, move `shop.db`, `shop.db-wal` and `shop.db-shm` out of its folder, copy a file from `backups/` there as `shop.db`, start the shop |
| **Get a new version** | Make a copy first, replace the code in `~/doorstep`, restart the shop. New columns are added by themselves |
| **Change the owner's password** | `DOORSTEP_DATA=~/.local/share/doorstep-shops/maa-tara python3 doorstep.py password`. Every device signs in again |
| **Add another shop** | Repeat steps 2 to 5. Each shop has its own folder, process and port, so one cannot see another |

A shop made with `add` lives in `~/.local/share/doorstep-shops/<name>`. Its photos and keys are in that folder too, but not in the daily copy.

### Settings outside the app

| Variable | Meaning | Without it |
|---|---|---|
| `DOORSTEP_DATA` | Folder of one shop | `~/.local/share/doorstep` |
| `DOORSTEP_SHOPS` | Folder of the shops made with `add` | `~/.local/share/doorstep-shops` |
| `SHOP_TZ` | Time zone of the shop's day | `Asia/Kolkata` |
| `ANTHROPIC_API_KEY` | Reads photos | Photos are off |

### When something is wrong

| You see | Try |
|---|---|
| The page does not open | `systemctl --user status doorstep@maa-tara`, then `journalctl --user -u doorstep@maa-tara -n 50` |
| "refused" when you send something | The proxy changes the `Host` header. It must pass it on as it came |
| No microphone, scanner or notices | The address must begin with `https://` |
| "No password is set" | Run `doorstep.py password` with the right `DOORSTEP_DATA` |
| "Address already in use" | Another program has the port. Start with another one: `python3 doorstep.py serve 8900` |
| It stops when you leave the server | `loginctl enable-linger` was not run |

## Files

| File | What it does |
|---|---|
| `store.py` | Items, stock, orders, rounds, khata, referrals, reminders |
| `books.py` | Bills, returns, suppliers, money, tax, reports |
| `rooms.py` | Store rooms, serial numbers, labels from a weighing scale |
| `bank.py` | Cheques and loans |
| `papers.py` | E-invoice and e-way bill files |
| `outside.py` | Razorpay, MSG91, Shiprocket |
| `home.py` | Family list, standing orders, waiting for an item |
| `pen.py` | Turns one written line into a slip |
| `ai.py` | Reads photos with Claude |
| `push.py` | Notices to phones |
| `doorstep.py` | Web server, sign-in, daily jobs, commands |
| `demo.py` | The made-up shop |
| `web/` | `app.js` for customers; `shop.js` and its parts for the shop; `i18n.js` for the three languages |

## Services of other companies

All three are off until the owner opens an account and fills in the keys under **More**. The keys stay in `services.json` in the shop's folder, readable by the server only.

| Service | What it does here | Without it |
|---|---|---|
| Razorpay | A customer pays an accepted order by card, UPI or bank on Razorpay's page. The app asks Razorpay if the money came, on return and once a minute, and writes it down once | Card machine, UPI code, cash and khata, written by hand |
| MSG91 | SMS when an order is accepted or leaves, and khata reminders. Each text needs a DLT registration | A button that opens the phone's own SMS |
| Shiprocket | Compares couriers, books one, asks for the pickup, shows where the parcel is. Booking costs money from the Shiprocket wallet | Any courier, with its number and link written by hand |

Razorpay was proven in its own test mode on 24 December 2026, from the customer's page to the shop's book. MSG91 and Shiprocket were built from their public API pages and tested against a stand-in only. Try each with one small order first.

## E-invoice and e-way bill

The app makes the JSON file (**Tax papers** on a bill). The owner uploads it on the government's portal and writes down, or reads in, the numbers that come back. They are printed on the bill, with the signed QR code.

- An e-invoice is for bills to a GSTIN, and a must for a business whose yearly sales went above ₹5 crore in any year since 2017-18 ([limit, read 24 December 2026](https://onefinops.com/blog/e-invoice-applicability)).
- An e-way bill is for goods worth more than ₹50,000 that travel, since 1 June 2026 also inside West Bengal ([limits, read 24 December 2026](https://www.taxmann.com/post/blog/e-way-bill-limit)).
- The fields follow the published format (e-invoice 1.1, e-way bulk file 1.0.0621). The e-way fields were compared with the official attribute list 1.0.0621 on 24 December 2026. The portal lists files dated 23 November 2026, and we could not tell whether that list is this one. No file was uploaded yet. If the portal refuses a file, please open an issue with its message.

## Weighing scale

- **Labels:** a scale that prints 13-digit barcodes `21 IIIII WWWWW C` (item number, then grams or price) works with any scanner. Switch it on under **More** and give each loose item its number.
- **Cable:** in Chrome or Edge on a computer, a scale on a serial or USB cable gets a **Weigh** button on the bill. It was tested with a simulated scale; the speed is set under **More**.

## What it does not do

- It does not see UPI or card payments at the counter: the shop looks in its own app or at its card machine.
- It does not talk to the GST portals itself. That needs a licensed provider.
- No manufacturing, and no staff loans or salaries.
- The GST sheets are a help for your tax adviser, not a filing. Check rates and rules with them before you give out tax invoices.
- Prescription medicines need a chemist's licence. Do not sell them with this.
- The shop's side is in English. The Bengali and Hindi texts were not yet read by a native speaker.
- Speech uses the browser's own service (in Chrome, Google's).

## Licence

Not chosen yet. Until a `LICENSE` file is here, please ask before you use or share it.

Working on it: [CONTRIBUTING.md](CONTRIBUTING.md). Security: [SECURITY.md](SECURITY.md).

Font: [Anek](https://github.com/EkType/Anek) (OFL 1.1). QR codes: [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) (MIT).
