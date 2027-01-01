"""Display selected official workbook regions as individual answer controls.

Only the page layout lives here. Read the original documents on demand and
keep their rendering in bounded process memory. No answer keys are needed.
"""
import hashlib
import io
import logging
import threading
import urllib.request
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from PIL import Image, ImageOps

# Edition-specific coordinates must never be used on a changed document.
_DIGESTS = {
    "12G": "16fe39e16455c658a2095bfa44313b2259c8ea273bdd9660af7f12ea49bb5332",
    "12V": "33e5648fe40b1c3effb45205fc37f58887e991bd287b06c3c9104e1a6a1c93c4",
    "18G": "cba53d2111eec8b33adb85641e5fd41b4c3f775ef4553448b59aa15d638b040a",
    "18V": "44d6c36e877b5cace8cbbb3d96d7d6114d69d8f48520fc2a7bac0a4273307575",
}

# Coordinates in a 520-unit page. Each entry is the prompt top, first
# answer baseline centre and (when needed) number of options per line.
_LAYOUT = {
    "12G": {
        3: {1:(228,269), 2:(288,329), 3:(349,413), 4:(434,521), 5:(539,581)},
        4: {6:(45,137), 7:(155,221), 8:(240,282), 9:(302,365),
            10:(383,449), 11:(467,533), 12:(551,617,2)},
        5: {13:(45,137,2), 14:(178,269,2), 16:(371,485,1)},
    },
    "18G": {
        3: {1:(231,274), 2:(293,336), 3:(355,398), 4:(417,460), 5:(479,522)},
        4: {7:(44,113), 8:(132,175), 9:(194,262), 10:(281,374),
            11:(393,461), 12:(480,572), 13:(590,634)},
        5: {14:(45,89,2), 15:(132,250,2), 16:(293,386,2)},
    },
    "12V": {
        3: {1:(252,291,2), 2:(333,375), 3:(393,435), 4:(453,495), 5:(513,555), 6:(576,618)},
        4: {8:(108,149), 9:(168,209), 10:(228,269)},
        5: {11:(225,267), 12:(285,327,2), 13:(369,411), 14:(429,471), 16:(549,591,2)},
        6: {17:(45,87,2), 18:(129,171)},
        7: {19:(251,291,2), 20:(333,375,2), 21:(417,459),
            22:(477,519), 23:(537,579), 24:(597,639)},
        8: {25:(45,87), 26:(105,147), 27:(165,207,1), 28:(321,363,1)},
        9: {29:(321,363,1), 30:(453,495,1)},
        10: {31:(45,87,1), 32:(177,219,1)},
    },
    "18V": {
        3: {1:(256,299), 2:(318,361), 3:(380,423), 4:(442,485), 5:(504,547,2), 6:(591,634)},
        4: {8:(132,175), 11:(318,361), 12:(380,423)},
        5: {13:(231,274,2), 14:(318,361), 15:(380,423), 16:(442,485), 17:(504,547), 18:(566,609)},
        6: {20:(132,175)},
        7: {21:(256,299), 22:(318,361), 23:(380,423), 24:(442,485),
            25:(504,547,2), 26:(591,659,2)},
        8: {27:(45,89), 28:(107,150,2), 29:(194,262), 30:(281,324)},
        9: {31:(330,374,1), 32:(467,510,1)},
        10: {33:(45,89,1), 34:(182,225,1)},
    },
}
_PICTURES = {("12V",27):(163,197,347,318), ("12V",28):(146,350,360,505)}
# PDFium requires all calls, including document disposal, to be serialized.
_render_lock = threading.Lock()


class BookUnavailable(Exception):
    pass


@lru_cache(maxsize=4)
def _read(key):
    url = f"https://www.jlpt.jp/samples/sample20{key[:2]}/pdf/N5{key[2]}.pdf"
    with urllib.request.urlopen(url, timeout=9) as response:
        content = response.read(2_000_000)
    if hashlib.sha256(content).hexdigest() != _DIGESTS[key]:
        raise BookUnavailable("Unexpected workbook edition")
    return content


def _wrap_line(part):
    """Give long, single-line answers room on small phones. Only break at
    a clear word space. Leave illustrations, dialogues and underlines intact."""
    width, height = part.size
    if width <= 790 or height > 82:
        return part
    white = part.point(lambda v: 255 if v > 225 else 0)
    profile = white.resize((width, 1), Image.Resampling.BOX).tobytes()
    gaps = []
    start = width // 3
    for x in range(start, 2*width//3):
        if profile[x] < 255:
            if x-start >= 19:
                gaps.append((start+x)//2)
            start = x+1
    if not gaps:
        return part
    cut = min(gaps, key=lambda x: abs(x-width//2))
    out = Image.new("L", (max(cut,width-cut), height*2+18), 255)
    out.paste(part.crop((0,0,cut,height)),(0,0))
    out.paste(part.crop((cut,0,width,height)),(0,height+18))
    return out


def _region(page, bounds, picture=False, wrap=False):
    part = page.crop(tuple(round(n*4) for n in bounds))
    ink = part.point(lambda v: 255 if v < 195 else 0).getbbox()
    if not ink:
        raise BookUnavailable("Missing question region")
    part = ImageOps.expand(part.crop(ink), border=5, fill=255)
    if not picture:
        part = part.point(lambda v: max(0, min(255, int((v-58)*255/182))))
    if wrap:
        part = _wrap_line(part)
    buf = io.BytesIO()
    part.save(buf, format="WEBP", quality=91, method=2)
    return {"w":part.width, "h":part.height,
            "uri":"data:image/webp;base64," + b64encode(buf.getvalue()).decode("ascii")}


def _item(page, key, number, no, top, first, columns=4):
    newer = key.startswith("18")
    even = number % 2 == 0
    left = (67 if even else 82) if newer else (81 if even else 80)
    prompt = _region(page, (left, top, 484, first-15))
    drawing = _PICTURES.get((key,no))
    start = (80 if even else 94) if newer else (89 if even else 88)
    pitch = (99.1 if newer else 90)*4/columns
    choices = []
    for i in range(4):
        x = start + i%columns*pitch
        y = first + i//columns*(24.8 if newer else 24)
        right = drawing[0]-2 if drawing else min(x+pitch-20,484)
        choices.append(_region(page,(x,y-14,right,y+9),wrap=True))
    return {"prompt":prompt,"choices":choices,
            "picture":_region(page,drawing,True) if drawing else None}


@lru_cache(maxsize=4)
def _render(key):
    import pypdfium2 as pdf
    data = _read(key)
    rows = {}
    with _render_lock, pdf.PdfDocument(data) as doc:
        for number, layout in _LAYOUT[key].items():
            page = doc[number-1]
            try:
                bitmap = page.render(scale=2080/page.get_width(), grayscale=True)
                img = bitmap.to_pil().copy().convert("L")
                bitmap.close()
            finally:
                page.close()
            for no, spec in layout.items():
                rows[number,no] = _item(img,key,number,no,*spec)
    return rows


def display_items(items):
    """Resolve exactly the references in this authorized attempt or preview."""
    try:
        refs = [(s["year"][-2:]+s["book"][-1],s["page"],s["no"])
                for s in (q["source"] for q in items)]
        keys = list(dict.fromkeys(k for k, _, _ in refs))
        if not all(k in _DIGESTS for k in keys):
            raise BookUnavailable("Unknown workbook")
        with ThreadPoolExecutor(max_workers=2) as pool:
            sources = dict(zip(keys, pool.map(_render, keys)))
        return [sources[k][p,n] for k,p,n in refs]
    except Exception as exc:
        logging.exception("Cannot display N5 questions")
        raise BookUnavailable from exc
