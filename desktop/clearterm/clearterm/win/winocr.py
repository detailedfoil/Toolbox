"""Windows' own text reader (Windows.Media.Ocr), used to learn a terminal font ClearTerm doesn't have.

It is part of Windows 10 and 11, works offline and sends nothing anywhere. It needs the reading
pack for a language, which Windows installs with the display language (English on a UK PC).
"""
import asyncio

import numpy as np

why_not = ""     # why it isn't available, for the log


def labeller():
    """A function picture -> [(text, x, y, w, h)] (a picture: uint8, dark letters on white), or
    None if Windows' reader can't be used here (why_not says why)."""
    global why_not
    try:
        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
    except Exception as e:  # pragma: no cover - only on Windows
        why_not = "Windows' text reader couldn't be loaded (%s)" % e.__class__.__name__
        return None
    try:
        import winrt.runtime as rt
        rt.init_apartment(rt.MTA)
    except Exception:
        pass
    engine = None
    try:
        engine = OcrEngine.try_create_from_user_profile_languages()
    except Exception:
        engine = None
    if engine is None:
        for tag in ("en-GB", "en-US", "en"):
            try:
                lang = Language(tag)
                if OcrEngine.is_language_supported(lang):
                    engine = OcrEngine.try_create_from_language(lang)
                    if engine is not None:
                        break
            except Exception:
                continue
    if engine is None:
        why_not = "Windows has no text reading pack for your language installed"
        return None
    try:
        biggest = int(OcrEngine.max_image_dimension)
    except Exception:
        biggest = 2600

    def bitmap(gray):
        h, w = gray.shape
        bgra = np.empty((h, w, 4), np.uint8)
        bgra[..., 0] = bgra[..., 1] = bgra[..., 2] = gray
        bgra[..., 3] = 255
        data = bgra.tobytes()
        writer = DataWriter()
        try:
            writer.write_bytes(data)
        except TypeError:
            writer.write_bytes(list(data))
        return SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, w, h)

    async def recognise(bmp):
        return await engine.recognize_async(bmp)

    def read(gray):
        scale = 1.0
        h, w = gray.shape
        if max(h, w) > biggest:
            from PIL import Image
            scale = biggest / float(max(h, w))
            gray = np.asarray(Image.fromarray(gray).resize((int(w * scale), int(h * scale)), Image.BILINEAR))
        result = asyncio.run(recognise(bitmap(gray)))
        out = []
        for line in result.lines:
            for word in line.words:
                r = word.bounding_rect
                out.append((word.text, r.x / scale, r.y / scale, r.width / scale, r.height / scale))
        return out

    return read
