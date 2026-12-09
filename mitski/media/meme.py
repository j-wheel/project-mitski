import importlib.util
import io

MAX_SIDE = 800
FALLBACK_FONTS = ("impact.ttf", "Impact.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf")
MIN_SIZE = 14
BAND = 0.3
MARGIN = 0.03


def available():
    return importlib.util.find_spec("PIL") is not None


def font(name, size):
    from PIL import ImageFont

    for candidate in (name, *FALLBACK_FONTS):
        if not candidate:
            continue
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def wrap(draw, text, fnt, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and draw.textlength(trial, font=fnt) > width:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def fit(draw, text, font_name, width, height):
    size = max(MIN_SIZE, int(width / 9))
    while True:
        fnt = font(font_name, size)
        lines = wrap(draw, text, fnt, width * 0.92)
        step = size * 1.1
        if len(lines) * step <= height * BAND or size <= MIN_SIZE:
            return fnt, lines, step, size
        size -= 2


def caption(data, top, bottom, font_name="impact.ttf"):
    from PIL import Image, ImageDraw

    img = Image.open(io.BytesIO(data))
    img.seek(0)
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for text, at_top in ((top, True), (bottom, False)):
        text = " ".join(str(text or "").upper().split())
        if not text:
            continue
        fnt, lines, step, size = fit(draw, text, font_name, w, h)
        y = h * MARGIN if at_top else h - h * MARGIN - len(lines) * step
        for line in lines:
            x = (w - draw.textlength(line, font=fnt)) / 2
            draw.text((x, y), line, font=fnt, fill="white", stroke_width=max(1, size // 14), stroke_fill="black")
            y += step
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
