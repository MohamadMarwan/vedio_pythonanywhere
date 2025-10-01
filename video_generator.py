# video_generator.py

from PIL import Image, ImageDraw, ImageFont, ImageFilter
import arabic_reshaper
from bidi.algorithm import get_display
import cv2
import numpy as np
import os
import time
import ffmpeg

# الإعدادات العامة بقيت كما هي
FONT_FILE = "Amiri-Bold.ttf"
TEXT_COLOR = "#FFFFFF"
SHADOW_COLOR = "#000000"
TEXT_PLATE_COLOR = (0, 0, 0, 160)
FPS = 30
FOOTER_TEXT = "تابعنا عبر موقع دليلك نيوز الإخباري"

# --- الدوال المساعدة لمعالجة النص والصور ---

def process_text_for_image(text):
    reshaped_text = arabic_reshaper.reshape(text)
    return get_display(reshaped_text)

def wrap_text_to_pages(text, font, max_width, max_lines_per_page):
    if not text: return [[]]
    lines, words, current_line = [], text.split(), ''
    for word in words:
        test_line = f"{current_line} {word}".strip()
        if font.getbbox(process_text_for_image(test_line))[2] <= max_width:
            current_line = test_line
        else:
            lines.append(current_line); current_line = word
    lines.append(current_line)
    return [lines[i:i + max_lines_per_page] for i in range(0, len(lines), max_lines_per_page)]

def draw_text_with_shadow(draw, position, processed_text, font, fill_color, shadow_color):
    x, y = position; shadow_offset = 3
    draw.text((x + shadow_offset, y + shadow_offset), processed_text, font=font, fill=shadow_color, stroke_width=2)
    draw.text((x, y), processed_text, font=font, fill=fill_color)

def fit_image_to_box(img, box_width, box_height):
    img_ratio = img.width / img.height; box_ratio = box_width / box_height
    if img_ratio > box_ratio:
        new_height = box_height; new_width = int(new_height * img_ratio)
    else:
        new_width = box_width; new_height = int(new_width / img_ratio)
    img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
    left = (new_width - box_width) / 2; top = (new_height - box_height) / 2
    return img.crop((left, top, left + box_width, top + box_height))

def render_design(design_type, draw, W, H, template, lines_to_draw, news_font):
    if design_type == 'classic':
        header_height = int(H * 0.1)
        dark_color, light_color = template['color'], tuple(min(c+30, 255) for c in template['color'])
        for i in range(header_height):
            ratio = i / header_height; r,g,b = [int(dark_color[j]*(1-ratio) + light_color[j]*ratio) for j in range(3)]
            draw.line([(0, i), (W, i)], fill=(r,g,b))
        header_font = ImageFont.truetype(FONT_FILE, int(W / 14.5))
        processed_header_text = process_text_for_image(template['name'])
        header_width = header_font.getbbox(processed_header_text)[2]
        header_height_bbox = header_font.getbbox(processed_header_text)[3]
        draw_text_with_shadow(draw, ((W - header_width) / 2, (header_height - header_height_bbox) / 2 - 10), processed_header_text, header_font, TEXT_COLOR, SHADOW_COLOR)
    elif design_type == 'cinematic':
        tag_font = ImageFont.truetype(FONT_FILE, int(W / 24))
        tag_text_processed = process_text_for_image(template['name'])
        tag_bbox = tag_font.getbbox(tag_text_processed)
        tag_width, tag_height = (tag_bbox[2] - tag_bbox[0]) + 60, (tag_bbox[3] - tag_bbox[1]) + 30
        tag_x, tag_y = W - tag_width - 40, 40
        draw.rounded_rectangle([tag_x, tag_y, tag_x + tag_width, tag_y + tag_height], radius=tag_height/2, fill=template['color'])
        draw.text((tag_x + tag_width/2, tag_y + tag_height/2), tag_text_processed, font=tag_font, fill=TEXT_COLOR, anchor="mm")
    if lines_to_draw:
        processed_lines = [process_text_for_image(line) for line in lines_to_draw]
        line_heights = [news_font.getbbox(p_line)[3] + 20 for p_line in processed_lines]
        plate_height = sum(line_heights) + 60; plate_y0 = (H - plate_height) / 2
        draw.rectangle([(0, plate_y0), (W, plate_y0 + plate_height)], fill=TEXT_PLATE_COLOR)
        text_y_start = plate_y0 + 30
        for p_line in processed_lines:
            line_width = news_font.getbbox(p_line)[2]
            draw_text_with_shadow(draw, ((W - line_width) / 2, text_y_start), p_line, news_font, TEXT_COLOR, SHADOW_COLOR)
            text_y_start += news_font.getbbox(p_line)[3] + 20

# --- الدوال الأساسية لتوليد الفيديو ---

def create_video_frames(params):
    W, H = params['dimensions']
    news_title = params['text']
    try:
        font_size_base = int(W / 12)
        news_font = ImageFont.truetype(FONT_FILE, font_size_base if len(news_title) < 50 else font_size_base - 20)
        if params['image_path'] and os.path.exists(params['image_path']):
            base_image_raw = Image.open(params['image_path']).convert("RGB")
            base_image = fit_image_to_box(base_image_raw, W, H)
        else:
            default_bg_logo = Image.open(params['logo_path']).convert("RGB")
            base_image = default_bg_logo.resize((W,H)).filter(ImageFilter.GaussianBlur(15))
        logo_img = Image.open(params['logo_path']).convert("RGBA") if params['logo_path'] and os.path.exists(params['logo_path']) else None
    except Exception as e:
        print(f"Error loading base files: {e}")
        return None, None
    text_pages = wrap_text_to_pages(news_title, news_font, max_width=W-120, max_lines_per_page=params['max_lines'])
    num_pages = len(text_pages)
    thumb_image = base_image.copy()
    render_design(params['design_type'], ImageDraw.Draw(thumb_image, 'RGBA'), W, H, params['template'], text_pages[0], news_font)
    thumb_path = os.path.join(params['output_folder'], f"thumb_{params['timestamp']}.jpg")
    thumb_image.convert('RGB').save(thumb_path, quality=85)
    
    silent_video_path = os.path.join(params['temp_folder'], f"silent_{params['timestamp']}.mp4")
    video_writer = cv2.VideoWriter(silent_video_path, cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W, H))
    
    total_main_frames = int(params['seconds_per_page'] * FPS) * num_pages
    for page_index, original_page_lines in enumerate(text_pages):
        page_text = " ".join(original_page_lines) + (" ..." if num_pages > 1 and page_index < num_pages - 1 else "")
        words_on_page = page_text.split()
        num_words_on_page = len(words_on_page)
        for i in range(int(params['seconds_per_page'] * FPS)):
            zoom = 1 + (i / total_main_frames) * (params['ken_burns_zoom'] - 1)
            zoomed_w, zoomed_h = int(W * zoom), int(H * zoom)
            zoomed_bg = base_image.resize((zoomed_w, zoomed_h), Image.Resampling.LANCZOS)
            x_offset = (zoomed_w - W) / 2; y_offset = (zoomed_h - H) / 2
            frame_bg = zoomed_bg.crop((x_offset, y_offset, x_offset + W, y_offset + H))
            draw = ImageDraw.Draw(frame_bg, 'RGBA')
            seconds_on_page = i / FPS
            words_to_show_count = min(num_words_on_page, int(seconds_on_page * params['words_per_second']) + 1)
            lines_to_draw_now = wrap_text_to_pages(" ".join(words_on_page[:words_to_show_count]), news_font, W-120, params['max_lines'])[0]
            render_design(params['design_type'], draw, W, H, params['template'], lines_to_draw_now, news_font)
            video_writer.write(cv2.cvtColor(np.array(frame_bg), cv2.COLOR_RGB2BGR))
    
    outro_frames = int(params['outro_duration'] * FPS)
    outro_font = ImageFont.truetype(FONT_FILE, int(W / 18))
    outro_processed_text = process_text_for_image(FOOTER_TEXT)
    text_width = outro_font.getbbox(outro_processed_text)[2]
    for i in range(outro_frames):
        image = Image.new('RGB', (W, H), (10, 10, 10)); draw = ImageDraw.Draw(image, 'RGBA')
        progress = i / outro_frames
        max_logo_size = int(min(W, H) / 2.5); current_size = int(max_logo_size * (progress ** 2))
        text_y_pos = H//2 - (current_size//2) - 50 if logo_img else H // 2
        draw_text_with_shadow(draw, ((W - text_width) / 2, text_y_pos), outro_processed_text, outro_font, TEXT_COLOR, SHADOW_COLOR)
        if logo_img and current_size > 0:
            resized_logo = logo_img.resize((current_size, current_size), Image.Resampling.LANCZOS)
            logo_pos_x = (W - current_size) // 2; logo_pos_y = H//2 - (current_size//2) + 20
            image.paste(resized_logo, (logo_pos_x, logo_pos_y), resized_logo)
        video_writer.write(cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2BGR))
        
    video_writer.release()
    return silent_video_path, thumb_path

def combine_media(params, silent_video_path):
    try:
        main_video = ffmpeg.input(silent_video_path)
        video_parts = [main_video.video]
        audio_parts = []
        # لا يوجد منطق مقدمة وخاتمة فيديو في هذا الإصدار المبسط، يمكن إضافته لاحقًا
        if params['music_path']:
            main_video_duration = float(ffmpeg.probe(silent_video_path)['format']['duration'])
            music_stream = (ffmpeg.input(params['music_path'], stream_loop=-1)
                            .filter('volume', params['music_volume'])
                            .filter('atrim', duration=main_video_duration))
            audio_parts.append(music_stream)
        
        output_video_path = os.path.join(params['output_folder'], f"final_{params['timestamp']}.mp4")
        final_video = ffmpeg.concat(*video_parts, v=1, a=0)
        
        if audio_parts:
            final_audio = ffmpeg.concat(*audio_parts, v=0, a=1)
            stream = ffmpeg.output(final_video, final_audio, output_video_path, vcodec='libx264', acodec='aac', pix_fmt='yuv420p', loglevel="quiet")
        else:
            stream = ffmpeg.output(final_video, output_video_path, vcodec='libx264', pix_fmt='yuv420p', loglevel="quiet")
        
        stream.overwrite_output().run()
        return output_video_path
    except ffmpeg.Error as e:
        print(f"FFMPEG Error: {e.stderr.decode()}")
        return None
    finally:
        # تنظيف الملفات المؤقتة
        if os.path.exists(silent_video_path): os.remove(silent_video_path)
        if params.get('music_path') and "temp_" in params['music_path']: os.remove(params['music_path'])