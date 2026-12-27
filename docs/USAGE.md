# Usage

Names in bold are the labels shown in the app, which is in Portuguese.

## Moving the vault to another computer

1. In **Definições** (settings), choose **Exportar cópia** (export a copy).
2. Move the `.vault` file on a USB drive or by another means you control.
3. On the second computer, open the app and select that file.

Avoid editing two copies of the same vault at the same time: the app does not merge changes.
Only one instance can open the same file at a time.

## Backups and recovery

Before a save replaces the file, Cofre Local tries to keep the previous version
as `cofre.vault.backup`. That copy stays encrypted. To restore it, follow the
steps in [Security and recovery](SECURITY.md#restoring-a-backup-copy).

After you change the master password, the `.backup` copy holds the previous
version and must be opened with the **old master password**. The main file uses
the new one.

If a save cannot finish before the vault locks, the app may offer an encrypted
recovery draft the next time you open it. Edits you have not saved exist only
on the current page: going back, locking or closing the app discards them and
clears the fields.
