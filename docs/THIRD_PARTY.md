# Third-party licences

The app includes the Inter font under the SIL Open Font License 1.1. The licence
text is in `assets/fonts/OFL-Inter.txt`.

## Service logos

The app includes about 4600 logos in `assets/logos.pack` and never looks them up online: asking a website for a
logo would reveal which services you have accounts with. They are a visual aid and do not prove that an address is
genuine.

- [Simple Icons](https://github.com/simple-icons/simple-icons) 16.41.0, CC0 1.0
- [SVG Logos](https://github.com/gilbarbara/logos), from the `@iconify-json/logos` 1.2.21 package, CC0 1.0
- [Font Awesome Free Brands](https://fontawesome.com), from the `@iconify-json/fa6-brands` 1.2.6 package,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to PNG

Trademarks belong to their respective owners. `tools/build_logo_pack.py` builds the pack and checks the SHA-512 of
each source.
