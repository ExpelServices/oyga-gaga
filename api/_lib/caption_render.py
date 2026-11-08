"""Ported heist-v3 caption renderer.

Caption logic lives in heist's heist/apis/quote.py as the /caption route
(separate heist/apis/caption.py does not exist — 404). Ported byte-for-byte
here; only the multipart parsing, web.Response surface, and font path changed.
"""

import asyncio
import io
from PIL import Image, ImageSequence
from imagetext_py import *
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import Response, PlainTextResponse

FONT_DIR = Path(__file__).parent / "fonts"

router = APIRouter()


async def render_caption(*, image_bytes: bytes, caption: str, to_gif: bool = False) -> bytes:
    """Render `caption` on a white bar above the image; return image bytes.

    Body is heist quote.py's @routes.post('/caption') processing, byte-for-byte,
    adapted to return bytes instead of web.Response. Multipart parsing moved
    to the endpoint below. GIF input/output is supported as in heist.
    """
    image_data = image_bytes
    output = io.BytesIO()
    pil_image = None
    frames = []
    processed_frames = []

    try:
        pil_image = await asyncio.to_thread(Image.open, io.BytesIO(image_data))
        original_format = await asyncio.to_thread(lambda: pil_image.format)
        is_gif = original_format == 'GIF'

        if is_gif:
            frames = await asyncio.to_thread(lambda: [frame.copy().convert('RGBA') for frame in ImageSequence.Iterator(pil_image)])
            durations = await asyncio.to_thread(lambda: [frame.info.get('duration', 100) for frame in ImageSequence.Iterator(pil_image)])
        else:
            frames = await asyncio.to_thread(lambda: [pil_image.copy().convert('RGBA')])

        async def process_frame(frame):
            try:
                FontDB.LoadFromDir(str(FONT_DIR))
                caption_height = await asyncio.to_thread(lambda: min(max(int(frame.height * 0.25), 50), 350))
                new_image = await asyncio.to_thread(lambda: Image.new('RGBA', (frame.width, frame.height + caption_height), color='white'))
                await asyncio.to_thread(lambda: new_image.paste(frame, (0, caption_height)))
                
                canvas = await asyncio.to_thread(lambda: Canvas.from_image(new_image))
                font = await asyncio.to_thread(FontDB.Query, "futura")
                max_width = await asyncio.to_thread(lambda: frame.width * 0.9)
                max_height = await asyncio.to_thread(lambda: caption_height * 0.85)
                
                def _get_font_size_for_text_sync(text, max_width, max_height, font):
                    size = min(int(max_width * 0.2), 100)
                    while size > 10:
                        text_width, text_height = text_size_multiline(
                            lines=text_wrap(
                                text=text,
                                width=int(max_width),
                                size=size,
                                wrap_style=WrapStyle.Word,
                                font=font,
                                draw_emojis=True
                            ),
                            size=size,
                            font=font,
                            draw_emojis=True
                        )
                        if text_width <= max_width * 0.95 and text_height <= max_height * 0.9:
                            return size
                        size -= 2
                    return 20
                
                font_size = await asyncio.to_thread(_get_font_size_for_text_sync, caption, max_width, max_height, font)
                                    
                await asyncio.to_thread(
                    FontDB.SetDefaultEmojiOptions,
                    EmojiOptions(parse_discord_emojis=True)
                )

                await asyncio.to_thread(
                    lambda: draw_text_wrapped(
                        canvas=canvas,
                        text=caption,
                        x=new_image.width / 2,
                        y=caption_height / 2,
                        ax=0.5, ay=0.5,
                        size=font_size,
                        width=max_width,
                        font=font,
                        fill=Paint.Color((0, 0, 0, 255)),
                        align=TextAlign.Center,
                        draw_emojis=True,
                        wrap_style=WrapStyle.Word
                    )
                )
                
                result = await asyncio.to_thread(lambda: canvas.to_image())
                await asyncio.to_thread(new_image.close)
                return result
            except Exception as e:
                print(f"Error processing frame: {e}")
                return None

        processed_frames = await asyncio.gather(*[process_frame(frame) for frame in frames])
        processed_frames = [f for f in processed_frames if f is not None]

        if not processed_frames:
            raise Exception("Failed to process image frames.")

        if is_gif or (to_gif and len(processed_frames) > 1):
            await asyncio.to_thread(
                lambda: processed_frames[0].save(
                    output,
                    format='GIF',
                    save_all=True,
                    append_images=processed_frames[1:],
                    loop=0,
                    duration=durations if is_gif else 100,
                    optimize=True,
                    disposal=2
                )
            )
            content_type = 'image/gif'
        else:
            if original_format == 'JPEG':
                processed_frames[0] = await asyncio.to_thread(lambda: processed_frames[0].convert('RGB'))
            await asyncio.to_thread(lambda: processed_frames[0].save(output, format=original_format))
            # NOTE: endpoint returns image/png unless gif; FORMAT line above keeps byte logic.
            if to_gif and original_format != 'GIF':
                print("caption gif requested for non-animated input; returning single-frame bytes")

        output.seek(0)
        return output.getvalue()

    except Exception as e:
        print(f"Error in caption processing: {e}")
        raise

    finally:
        if pil_image:
            await asyncio.to_thread(pil_image.close)
        
        for frame in frames:
            try:
                await asyncio.to_thread(frame.close)
            except Exception:
                pass
                
        for frame in processed_frames:
            try:
                await asyncio.to_thread(frame.close)
            except Exception:
                pass

        if output:
            await asyncio.to_thread(output.close)
        
        frames.clear()
        processed_frames.clear()


@router.post("/caption")
async def caption_endpoint(request: Request) -> Response:
    """Accept multipart image + caption and return rendered bytes."""
    form = await request.form()
    image = form.get("image")
    caption = form.get("caption", "")
    to_gif = str(form.get("togif", "false")).lower() == "true"
    if image is None:
        return PlainTextResponse("missing image", status_code=400)
    if hasattr(image, "read"):
        data = await image.read()
    else:
        data = image.encode() if isinstance(image, str) else bytes(image)
    try:
        result = await render_caption(
            image_bytes=data, caption=str(caption), to_gif=to_gif,
        )
    except Exception as exc:
        print(f"caption error: {exc}")
        return PlainTextResponse(str(exc)[:500], status_code=500)
    media = "image/gif" if to_gif else "image/png"
    return Response(content=result, media_type=media)
