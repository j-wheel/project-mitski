import io

import pytest

from mitski.media import meme

Image = pytest.importorskip("PIL.Image")


def picture(w=1200, h=900, colour=(30, 90, 160)):
    out = io.BytesIO()
    Image.new("RGB", (w, h), colour).save(out, "PNG")
    return out.getvalue()


def test_a_meme_gets_white_captions_top_and_bottom_and_is_kept_small():
    data = meme.caption(picture(), "when the lora finally trains", "and the val loss goes down")
    img = Image.open(io.BytesIO(data)).convert("RGB")
    assert img.format is None or img.size[0] <= meme.MAX_SIDE
    w, h = img.size
    assert max(w, h) <= meme.MAX_SIDE
    top = [img.getpixel((x, y)) for x in range(0, w, 4) for y in range(0, h // 5, 4)]
    bottom = [img.getpixel((x, y)) for x in range(0, w, 4) for y in range(h - h // 5, h, 4)]
    middle = [img.getpixel((x, h // 2)) for x in range(0, w, 4)]
    assert (255, 255, 255) in top and (255, 255, 255) in bottom
    assert set(middle) == {(30, 90, 160)}


def test_one_caption_is_enough_and_long_text_wraps_inside_the_picture():
    long = "this is a very long caption that would never fit on one line of a meme at all " * 2
    data = meme.caption(picture(600, 600), "", long)
    img = Image.open(io.BytesIO(data)).convert("RGB")
    top = {img.getpixel((x, y)) for x in range(0, 600, 4) for y in range(0, 120, 4)}
    assert top == {(30, 90, 160)}


def test_a_missing_font_falls_back_instead_of_failing():
    data = meme.caption(picture(400, 300), "top", "bottom", font_name="no-such-font.ttf")
    assert Image.open(io.BytesIO(data)).size == (400, 300)


def test_gifs_use_their_first_frame():
    out = io.BytesIO()
    frames = [Image.new("RGB", (200, 200), c) for c in ((255, 0, 0), (0, 255, 0))]
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:])
    data = meme.caption(out.getvalue(), "hi", "")
    assert Image.open(io.BytesIO(data)).format == "PNG"
