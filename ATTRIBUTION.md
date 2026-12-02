# Attribution

## Ring dimensions

The band and stone dimensions in `config/experiment.json` (inner diameter 17.0 mm, band
2.0 mm wide and 1.8 mm thick, 6 prongs, round brilliant 6.5 mm across and 4.0 mm deep) are
taken from the `solitaire_diamond` preset in `config/jewelry_presets.json` of
[KashishDesai/jewelry-blender-cad](https://github.com/KashishDesai/jewelry-blender-cad) at
revision `a054dc67d019d47ee03767b9927bbc154f36c786`, used under its MIT License:

> Copyright (c) 2026 Adorn By You
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this
> software and associated documentation files (the "Software"), to deal in the Software
> without restriction, including without limitation the rights to use, copy, modify, merge,
> publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
> to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or
> substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
> INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
> PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
> FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
> OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
> DEALINGS IN THE SOFTWARE.

No code, meshes or images from that repository are used. Its Blender generator places the
stone from a prong-height heuristic and has no clearance parameter, and Blender was not
needed here, so the geometry (`omv/scene.py`) and renderer are original.

## Fonts

IBM Plex Sans and IBM Plex Mono, Copyright 2017 IBM Corp., under the SIL Open Font License
1.1. See `docs/fonts/OFL.txt`.
