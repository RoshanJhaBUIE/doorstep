# Security

Please report a hole privately, through "Report a vulnerability" on this repository's Security tab, not in a public issue.

What to know before you run it:

- A family's page and an order's page open with a long secret link and no password. Whoever has the link sees that family's khata. After a lost phone, press "Make a new page link" on the family's page in the shop: the old link stops working.
- The app listens on 127.0.0.1 and expects an HTTPS proxy in front of it.
- Passwords are stored with scrypt, and only one try a second is let through, for the whole shop. Use a long password, and limit tries in the proxy too: a flood of them would also keep the owner out.
- The database is one file, not encrypted. Protect the server and the backups.
