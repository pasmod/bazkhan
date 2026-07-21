"""Stage 1 — render: PDF pages (or an image directory) -> page images on disk."""
import glob
import os


def render_pdf(pdf, pages_dir, long_edge, page_range):
    """Scanned books usually store one full-page image per page. We EXTRACT that image (native
    resolution, correct orientation) instead of rasterizing the page layout — rasterizing distorts
    PDFs that wrap a landscape scan inside a portrait page. Falls back to rasterizing if no dominant
    image is present (e.g. born-digital pages)."""
    import fitz  # PyMuPDF (local)
    os.makedirs(pages_dir, exist_ok=True)
    doc = fitz.open(pdf)
    lo, hi = page_range
    out = []
    for n in range(len(doc)):
        if n + 1 < lo or n + 1 > hi:
            continue
        dst = f'{pages_dir}/p{n+1:04d}.png'
        if not os.path.exists(dst):
            page = doc[n]
            imgs = page.get_images(full=True)            # (xref, smask, w, h, ...)
            saved = False
            if imgs:
                best = max(imgs, key=lambda im: (im[2] or 0) * (im[3] or 0))
                if best[2] * best[3] >= 250_000:          # a real page-sized image, not an icon
                    try:
                        pix = fitz.Pixmap(doc, best[0])
                        if pix.n - pix.alpha >= 4:        # CMYK/other -> RGB
                            pix = fitz.Pixmap(fitz.csRGB, pix)
                        pix.save(dst)
                        saved = True
                    except Exception:
                        pass
            if not saved:                                  # born-digital fallback: rasterize the page
                zoom = long_edge / max(page.rect.width, page.rect.height)
                page.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(dst)
        out.append(dst)
    return out


def gather_images(d, page_range):
    files = sorted(f for f in glob.glob(f'{d}/*') if f.lower().endswith(('.png', '.jpg', '.jpeg', '.tif', '.tiff')))
    lo, hi = page_range
    return files[lo-1:hi]
