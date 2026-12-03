"""Compose the desktop portrait and its optional status badge."""

from functools import cache

from PIL import Image, ImageDraw, ImageFont


@cache
def status_badge(glyph, color):
    scale = 3
    size = 28
    image = Image.new("RGBA", (size * scale, size * scale))
    draw = ImageDraw.Draw(image)
    draw.ellipse((1, 1, size * scale - 2, size * scale - 2), fill=color, outline="#f5faff", width=2 * scale)
    if glyph == "✓":
        draw.line([(7*scale, 14*scale), (12*scale, 19*scale), (21*scale, 8*scale)], fill="white", width=3*scale)
    else:
        try:
            font = ImageFont.truetype("segoeuib.ttf", 19 * scale)
        except OSError:
            font = ImageFont.load_default(size=19 * scale)
        draw.text((size*scale//2, size*scale//2), glyph, font=font, fill="white", anchor="mm")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def portrait_image(size, frame, badge):
    width, height = size
    canvas = Image.new("RGBA", size)
    canvas.paste(frame, ((width - frame.width) // 2, (height - frame.height) // 2))
    if badge:
        canvas.alpha_composite(status_badge(*badge), (width - 40, 15))
    return canvas
