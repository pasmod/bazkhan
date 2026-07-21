import fitz
from PIL import Image

from bazkhan.pdf import gather_images, render_pdf


def test_render_extracts_embedded_image_not_rasterized(tmp_path):
    # portrait page wrapping a LANDSCAPE image (the classic scanned-book quirk):
    # rasterizing would distort; extraction must return the native landscape pixels.
    src = tmp_path / 'im.png'
    Image.new('L', (1200, 700), 200).save(src)
    pdf = tmp_path / 'book.pdf'
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, filename=str(src))
    doc.save(pdf)

    out = render_pdf(str(pdf), str(tmp_path / 'pages'), 4096, (1, 99999))
    assert len(out) == 1
    im = Image.open(out[0])
    assert im.size == (1200, 700)


def test_render_rasterizes_born_digital(tmp_path):
    pdf = tmp_path / 'text.pdf'
    doc = fitz.open()
    page = doc.new_page(width=500, height=1000)
    page.insert_text((72, 72), 'hello')
    doc.save(pdf)
    out = render_pdf(str(pdf), str(tmp_path / 'pages'), 2000, (1, 99999))
    im = Image.open(out[0])
    assert max(im.size) == 2000


def test_render_respects_page_range(tmp_path):
    src = tmp_path / 'im.png'
    Image.new('L', (900, 600), 128).save(src)
    pdf = tmp_path / 'book.pdf'
    doc = fitz.open()
    for _ in range(4):
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, filename=str(src))
    doc.save(pdf)
    out = render_pdf(str(pdf), str(tmp_path / 'pages'), 4096, (2, 3))
    assert [p.rsplit('/', 1)[-1] for p in out] == ['p0002.png', 'p0003.png']


def test_gather_images_sorted_range(tmp_path):
    for n in (3, 1, 2):
        Image.new('L', (10, 10)).save(tmp_path / f'p{n}.png')
    (tmp_path / 'notes.txt').write_text('x')
    files = gather_images(str(tmp_path), (1, 2))
    assert [f.rsplit('/', 1)[-1] for f in files] == ['p1.png', 'p2.png']
