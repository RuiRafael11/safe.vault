<div align="center">

<img src="docs/images/logo.png" width="112" alt="Cofre Local logo">

# Cofre Local

A fully offline password manager for Windows.

![Version](https://img.shields.io/badge/Version-1.9.0-4F5BD5)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Encryption](https://img.shields.io/badge/Encryption-AES--256--GCM-2EA043)
[![License](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/cofre-pearl.png">
  <img src="docs/images/cofre-midnight.png" width="820" alt="Account list and the details of one login, with sample data">
</picture>

</div>

Your data stays in an encrypted `.vault` file that only you control. There is no account, server
or automatic sync. The app itself is in Portuguese; *Cofre Local* means "local vault".

## What it does

- Stores logins with username, password, address, category and notes.
- Searches and sorts accounts, with favourites and service logos.
- Generates strong passwords.
- Locks itself after 1 to 60 minutes.
- Exports encrypted copies, so you can take the vault to another computer.

## Security

- The whole vault is encrypted with AES-256-GCM, using a new nonce for every save.
- The key is derived from the master password with scrypt (`N=2^17`, `r=8`, `p=1`) and a random salt.
- The clipboard is cleared after 30 seconds if it still holds what the app copied.
- Search never reads passwords.
- Logos ship with the app. It never looks them up online.

> [!IMPORTANT]
> The master password is not stored and cannot be recovered.

See [Security and recovery](docs/SECURITY.md) for the limits of this protection.

## Performance

Time from the action to the drawn frame, compared with version 1.3.0:

| Action | 100 accounts, 1.3.0 | 100 accounts, 1.9.0 | 1000 accounts, 1.3.0 | 1000 accounts, 1.9.0 |
| --- | ---: | ---: | ---: | ---: |
| Open the list | 154 ms | **89 ms** (−42%) | 1503 ms | **86 ms** (−94%) |
| Select an account | 149 ms | **35 ms** (−77%) | 1629 ms | **36 ms** (−98%) |
| Reveal the password | 143 ms | **30 ms** (−79%) | 1581 ms | **30 ms** (−98%) |
| Search | 45 ms | **31 ms** (−32%) | 142 ms | **36 ms** (−75%) |

With 1000 accounts, the app responds almost as quickly as with 100.
[How this was measured](docs/DEVELOPMENT.md#performance).

## Getting started

You need Windows and Python 3.14. Only the installation uses the internet.

```powershell
git clone https://github.com/RuiRafael11/safe.vault.git
cd safe.vault
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_cofre.py
```

Choose **Criar novo cofre** (create a new vault) and pick a long, unique master password.

| Shortcut | Action |
| --- | --- |
| Enter | Unlock the vault |
| Ctrl+F | Search |
| Ctrl+N | New login |
| Ctrl+L | Lock |

## Documentation

- [Usage and backups](docs/USAGE.md)
- [Security and recovery](docs/SECURITY.md)
- [Development, tests and building the executable](docs/DEVELOPMENT.md)
- [Changelog](docs/CHANGELOG.md)
- [Third-party licences](docs/THIRD_PARTY.md)

## License

[MIT](LICENSE). The bundled font and service logos keep [their own licences](docs/THIRD_PARTY.md).
