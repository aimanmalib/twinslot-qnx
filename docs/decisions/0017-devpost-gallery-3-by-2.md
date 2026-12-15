# 0017 Image gallery for the submission form: 3:2 cards from committed files

Status: accepted.

## Context

The Devpost project page for twinslot-qnx had no gallery images and no thumbnail. The form takes JPG, PNG or GIF
files up to 5 MB, at 3:2, up to 15 images, and its caption field cuts long captions. The repo had pictures for the
README (`docs/media/`) but nothing at 3:2 and no captions written for the form.

## Decision

1. `scripts/gallery.py` renders 8 cards at 1500 x 1000 from `docs/gallery/devpost/gallery.json`. A terminal card
   shows lines picked, in order, from a committed result file in `results/`; a skipped stretch shows as one "…"
   line. A figure card shows a committed SVG or PNG from `docs/media/`; the dashboard PNG is cropped to its
   crash point section.
2. Every caption is at most 119 characters and names only numbers its source has. A PNG figure has no text, so its
   caption numbers come from the file named in `numbers_from`. Titles, captions and lines carry no timing figure.
3. The pages are self-contained HTML (fonts and pictures as data URLs, no network). Chromium takes the screenshots;
   a page whose content overflows, or a PNG that is not 1500 x 1000 or is over 5 MB, stops the render.
4. `cards.json` records the hash of each page and PNG, so `python3 scripts/gallery.py --check` fails when a source
   or caption changed after the render.
5. `docs/hantar/BORANG.md` says which file or section goes in each field of form steps 1 and 2. Its gallery table is
   `gallery.json` in the same order; the thumbnail is the first card.
6. `tests/test_gallery.py` and `tests/test_borang.py` check all of this without a browser. They run as their own
   step in `make check` and `scripts/gerbang-ujian.sh`, not inside `unittest discover`: the README and the committed
   picture `docs/media/host-tests.svg` state the size of the discovered host suite, and this change leaves that
   picture as it is.

## Undo

Delete `docs/gallery/devpost/`, `scripts/gallery.py`, `docs/hantar/BORANG.md`, `tests/test_gallery.py` and
`tests/test_borang.py`. The images on the Devpost page are uploaded by hand and do not depend on the repo.
