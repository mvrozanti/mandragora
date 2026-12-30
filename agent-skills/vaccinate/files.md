# Problems in finished files

For PDFs, documents, images and exports. Check the finished file, not the code
that made it.

**Where it runs:** in the command that produces the file. Write to a temporary
name, check, and only then move it into place.

**What to check:** pick what the problem calls for.

- page count and page size (`pdfinfo`), text still there and selectable
  (`pdftotext`), fonts embedded (`pdffonts`), file structure intact
  (`qpdf --check`)
- **nothing else changed:** render before and after (`pdftoppm`) and compare
  the images; every difference must fall inside the area that was meant to
  change

**Test file:** keep one input that used to break. If it is private, make a
fake one that breaks the same way; never commit the real one.

**Tools:** `nix shell nixpkgs#poppler-utils nixpkgs#qpdf`. Declare them where
the test runs.
