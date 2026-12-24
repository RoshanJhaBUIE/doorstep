# Working on Doorstep

Run the tests (about 20 seconds, no packages needed):

```bash
python3 -m unittest -q test_doorstep test_more
```

- Keep it installable by copying the folder: Python's standard library, SQLite and plain JavaScript modules.
- Money is whole paise. Loose goods are counted in grams or millilitres and priced per kg or litre. Days are in the shop's time zone (`SHOP_TZ`).
- A rule about money or stock lives on the server, once, with a test. The page only shows it.
- A new text for customers goes into `web/i18n.js` in all three languages, and a new server message into `SAID` there. Corrections from Bengali and Hindi speakers are very welcome.
- The page has a strict content policy: no inline scripts or styles in HTML.
- Use made-up people in tests and screenshots. Never add a real shop's data.
