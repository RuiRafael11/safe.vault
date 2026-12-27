# Security and recovery

Cofre Local encrypts the entire contents of the `.vault` file with AES-256-GCM.
The key is derived locally from the master password with scrypt. The master
password is not stored, and a forgotten one cannot be recovered.

The app works offline and locks the file so that a second instance cannot open
it at the same time. It also checks the file and refuses to save if the vault
changed outside the current session.

## Restoring a backup copy

1. Close Cofre Local and make a safe copy of both `.vault` and `.vault.backup`.
2. Rename or move the current `.vault` file.
3. Rename `cofre.vault.backup` to `cofre.vault`.
4. Open the restored file in Cofre Local.

A `.backup` created when the master password changed is a copy of the previous
version: open it with the old master password. The main file uses the new one.

Fields in a draft that was never saved are discarded when you go back, lock or
close the app. This reduces what the interface retains, but it does not promise
that memory is fully erased: the operating system, libraries and hardware may
keep transient copies.

## Local review

The v1 format uses AES-256-GCM with a random 12-byte nonce per save, and scrypt
with N = 131072, r = 8, p = 1 and a 16-byte salt. OWASP references:
[cryptographic storage](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
and [key derivation](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
The 15-character minimum for a new master password follows
[NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html).
That document covers digital authentication and does not certify local vaults.

- Search leaves out the password field. Notes and names are shown in the clear
  while the vault is open, so avoid keeping passwords in them.
- The password mask has a fixed length. Hiding on lost focus applies to the
  login details. Lock the vault before you step away, including from the editor.
- Clearing the clipboard is an attempt made after 30 seconds or on lock. Windows
  clipboard history, sync and other programs may keep copies. Turn history and
  sync off if you copy secrets.
- The last vault path is kept in the local preferences.
- Opening a website sends its address to the browser.

The local tests cover wrong passwords, tampered content, concurrent locking,
save conflicts, recovery and changing the key. The security of the operating
system, the dependency supply chain and resistance to malware were not assessed.
This review is neither a certification nor an independent audit.
