from io import BytesIO
from typing import BinaryIO

from fastapi import HTTPException
from PIL import Image, ImageOps

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PHOTO_PIXELS = 25_000_000
PHOTO_MEDIA_TYPE = "image/webp"


def normalize_photo(file: BinaryIO) -> bytes:
    data = file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Тауар фотосының көлемі 5 МБ-тан аспауы керек")

    try:
        with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as source:
            if source.width * source.height > MAX_PHOTO_PIXELS:
                raise HTTPException(422, "Ажыратымдылығы 25 мегапиксельге дейінгі фотоны таңдаңыз")
            with ImageOps.exif_transpose(source) as image:
                image.thumbnail((1440, 1440), Image.Resampling.LANCZOS)
                mode = "RGBA" if image.has_transparency_data else "RGB"
                with image.convert(mode) as prepared, BytesIO() as output:
                    prepared.save(output, format="WEBP", quality=86)
                    return output.getvalue()
    except Image.DecompressionBombError as error:
        raise HTTPException(422, "Ажыратымдылығы 25 мегапиксельге дейінгі фотоны таңдаңыз") from error
    except (OSError, SyntaxError, ValueError) as error:
        raise HTTPException(422, "Ашылатын JPG, PNG немесе WebP фотосын таңдаңыз") from error
