# Development

You need Windows and Python 3.14. Installing the dependencies uses the internet;
the vault itself works locally. In a fresh checkout:

```powershell
git clone https://github.com/RuiRafael11/safe.vault.git
cd safe.vault
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python run_cofre.py
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` instead of
`python` in the commands that follow.

## Code layout

| Path | Purpose |
| --- | --- |
| `src/cofre_local/vault.py` | Encryption, validation, files, backups and sessions |
| `src/cofre_local/logos.py` | Reading the local logos |
| `src/cofre_local/ui_flet/` | Interface, themes, components and preferences |
| `tests/` | Storage, security, interface and version tests |
| `tools/build.ps1` | Tests and the Windows executable |
| `tools/benchmark.py` | Timings with synthetic accounts |

The tests use synthetic data and temporary files. They never open a personal vault.

## Building the executable

```powershell
.\tools\build.ps1 -Python .\.venv\Scripts\python.exe
```

This runs the tests first, then writes `outputs/CofreLocal.exe`,
`outputs/CofreLocal-SHA256.txt` and `outputs/CofreLocal-version.json`. Keep the
executable out of the source repository.

## Checking the interface

```powershell
.\.venv\Scripts\python.exe tools\verify_liquid_ui.py
```

This walks through the app with sample data, checks the main flows and confirms
that locking clears the data. It does not open a personal vault or touch your
real preferences. Results go to `outputs/ui-check/`.

## How the vault works

1. When you create a vault, you choose the `.vault` file and a master password.
2. scrypt derives a 256-bit key from that password with a random salt.
3. AES-256-GCM encrypts the contents and makes changes to the ciphertext detectable.
4. On unlock, the app derives the key again and decrypts the data locally for the
   session. The master password is never written to the file.
5. On save, the app encrypts the data again with a new nonce and replaces the file
   atomically. On lock, it clears the session it controls.

The file holds the cryptographic parameters and the encrypted contents. Interface
preferences and the path of the last vault are kept separately in
`%LOCALAPPDATA%\Cofre Local\preferences.json`; logins stay in the encrypted vault.

## Performance

The results are in the [README](../README.md#performance).

Response time barely changes with the number of accounts:

- the list builds 40 rows at a time as you scroll;
- selecting an account updates only the affected rows and panel;
- revealing the password redraws a single row;
- logos are read one by one from a single file, only when they appear.

Unlocking was not made faster: the time spent deriving the key protects the vault.

The figures are the median of three alternating rounds on the same computer, with synthetic accounts.
They vary with hardware. To repeat them, optionally against another copy of the code:

```powershell
.\.venv\Scripts\python.exe tools\benchmark.py 1000 [path-to-another-version]
```
