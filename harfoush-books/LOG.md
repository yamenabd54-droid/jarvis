# Harfoush – work log

Store: xiy1gq-ri.myshopify.com (EUR, Germany). Everything below is still **Draft** unless stated.

## 2026-11-01
- Brand "حرفوش / Harfoush" picked; storefront mockup `C:\Users\yamen\Jarvis\harfoush-store.html` (artifact https://claude.ai/artifact/Re8okcG1TD7YyZmXYSFMBu).
- 10 products created on Shopify as Draft + collection (gid://shopify/Collection/709227839822).
- Arabic cover mockups (`harfoush-covers/*.png`, source `covers.html`) attached to the 10 products.
- Arabic coloring PDF, 42 pages: `harfoush-coloring-books.pdf` (source `book.html`).
- KDP: paperback does not support Arabic (not in KDP's 39 languages). Title/subtitle were typed in the KDP form, nothing saved. KDP dropped for now.
- Switched the 10 Shopify products to English (Yamen's choice: overwrite, not new products):
  - Arabic texts backed up in `shopify-arabic-backup.json` (restore with productUpdate).
  - New English titles, descriptions, handles, productType "Coloring Book", vendor "Harfoush".
  - New English covers (`harfoush-covers/en/*.png`, source `covers-en.html`) attached; old Arabic covers detached (still in Shopify Files).
  - Collection renamed "Harfoush" (handle still `حرفوش`).
- English PDF, 43 pages, A4: `harfoush-arabic-alphabet-coloring-book-EN.pdf` (source `book-en.html` + `icons.js`).
- Digital Products app installed by Yamen. Created Draft digital product "Harfoush Arabic Alphabet Coloring Book (Printable PDF)" (gid://shopify/Product/16214699475278), 4.90 EUR, English description, English alif cover, vendor Harfoush, in collection Harfoush. File picker opened for Yamen to attach the PDF.
- Other session (local_7f8954c5) added 5 more Draft digital products (flashcards, posters, mega pack); no files or images yet.

- PDF attached to the digital product (996008 bytes, same as local file), automatic delivery on. Product still Draft.
- Other session removed shipping from its 5 digital products.

## Open
- Publishing (Draft to Active) only on Yamen's order.
- Child-name field for "My Name" book (theme/app work).
- Products still Draft; nothing published.
