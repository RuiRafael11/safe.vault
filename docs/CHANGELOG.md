# Changelog

## 1.9.0

Covers all work since version 1.3.0.

### Performance

- With 1000 accounts, opening the list went from 1503 to 86 ms and selecting an account from 1629 to 36 ms.
- The list builds 40 rows at a time, and each action updates only what changed.
- `tools/benchmark.py` times and compares versions with synthetic accounts.

### Security and privacy

- A revealed password is hidden again when the window loses focus.
- The mask has a fixed length, and fields do not feed typing suggestions.
- The clipboard is cleared only if the app put something there.
- A new master password needs 15 characters. Existing vaults still open.
- About 4600 logos ship with the app, with no internet lookups, and are forgotten on lock.

### Usage

- Refreshed interface.
- Enter unlocks. Ctrl+F searches, Ctrl+N creates a login and Ctrl+L locks.

The vault format, key derivation and encryption did not change.

## 1.3.0

- Flet interface with neutral surfaces, subtle dividers and blue focus.
- Four themes: Pearl, Midnight, Aurora and Graphite, with Midnight as the default.
- Login editor on its own page, with actions outside the scroll area.
- New visual identity and Windows icon.
- Transitions follow the Windows animation preference.

The vault format stays at version 1, with AES-256-GCM and scrypt.
