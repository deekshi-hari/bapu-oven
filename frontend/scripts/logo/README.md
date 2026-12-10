# Logo animation layers

The login page's animated logo (`src/components/brand/AnimatedLogo.tsx`) is built from layers cut out of the original logo. They are in `src/assets/brand/logo-anim/`:
- `base.webp`: the badge without the word and the oven;
- `letter-*.webp`: one file per letter;
- `oven.webp`: the oven;
- `fire.webp`: 20 frames of moving flames.

You only need these scripts if the logo changes. They need Python 3 with numpy, scipy and Pillow:

```bash
pdfimages -png Bapus_Oven_Logo.pdf logo      # → logo-000.png, the 1536 × 1536 original
python3 layers.py logo-000.png               # badge, letters and oven
python3 fire.py logo-000.png                 # the fire frames
```

What is hand-tuned for this particular logo (check these first if the artwork changes):
- `layers.py`:
  - the numbers of the shapes that make up each letter and the oven;
  - the letter columns.
- `fire.py`:
  - the oven mouth's position and size;
  - the traced top edge of the bread: flames only move above it, so the bread never moves.
