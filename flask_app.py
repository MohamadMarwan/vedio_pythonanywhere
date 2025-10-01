# flask_app.py

import os
from flask import Flask, render_template, request, redirect, url_for, send_from_directory
from werkzeug.utils import secure_filename
import time

# استيراد دوال الفيديو من ملفنا الآخر
import video_generator

# --- إعدادات التطبيق ---
app = Flask(__name__)
# المسارات للمجلدات
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
GENERATED_FOLDER = os.path.join(BASE_DIR, 'static', 'generated')
TEMP_FOLDER = os.path.join(BASE_DIR, 'static', 'temp') # مجلد مؤقت
# تأكد من وجود المجلدات
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(GENERATED_FOLDER, exist_ok=True)
os.makedirs(TEMP_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['GENERATED_FOLDER'] = GENERATED_FOLDER
app.config['TEMP_FOLDER'] = TEMP_FOLDER

# --- بيانات القوالب والأبعاد (يمكن نقلها لملف إعدادات لاحقًا) ---
NEWS_TEMPLATES = {
    "1": {"name": "دليلك في سوريا", "hashtag": "#عاجل #سوريا", "color": (211, 47, 47)},
    "2": {"name": "دليلك في الأخبار", "hashtag": "#عاجل #أخبار", "color": (200, 30, 30)},
    "4": {"name": "دليلك في الرياضة", "hashtag": "#رياضة", "color": (0, 128, 212)}
}
VIDEO_DIMENSIONS = {
    "Instagram Post (4:5)": (1080, 1350),
    "Instagram Story/Reel (9:16)": (1080, 1920),
    "Square (1:1)": (1080, 1080)
}

# --- الصفحات (Routes) ---

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        # 1. جمع البيانات من الفورم
        params = {
            'text': request.form.get('news_text'),
            'template': NEWS_TEMPLATES[request.form.get('template')],
            'design_type': request.form.get('design_type'),
            'dimensions': VIDEO_DIMENSIONS[request.form.get('dimension')],
            'seconds_per_page': int(request.form.get('seconds_per_page')),
            'words_per_second': int(request.form.get('words_per_second')),
            'max_lines': int(request.form.get('max_lines')),
            'outro_duration': float(request.form.get('outro_duration')),
            'ken_burns_zoom': float(request.form.get('ken_burns_zoom')),
            'music_volume': float(request.form.get('music_volume')),
            'timestamp': str(int(time.time())),
            'output_folder': app.config['GENERATED_FOLDER'],
            'temp_folder': app.config['TEMP_FOLDER']
        }

        # 2. معالجة الملفات المرفوعة
        for key in ['background_image', 'logo_image', 'music_file']:
            file_key = key.replace('_', '-') # اسم الحقل في HTML
            params[key.replace('_file', '_path').replace('_image','_path')] = None
            if file_key in request.files:
                file = request.files[file_key]
                if file and file.filename != '':
                    filename = secure_filename(f"{params['timestamp']}_{file.filename}")
                    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(file_path)
                    params[key.replace('_file', '_path').replace('_image','_path')] = file_path
        
        # استخدام اللوجو الافتراضي إذا لم يتم رفع واحد
        if not params['logo_path'] and os.path.exists('logo.png'):
            params['logo_path'] = 'logo.png'

        # 3. استدعاء دوال إنشاء الفيديو
        # ملاحظة: في تطبيق حقيقي، هذه العملية يجب أن تتم في الخلفية (انظر التوصيات)
        try:
            silent_video_path, thumb_path = video_generator.create_video_frames(params)
            if silent_video_path:
                final_video_path = video_generator.combine_media(params, silent_video_path)
                if final_video_path:
                    # إعادة توجيه المستخدم لصفحة النتيجة
                    final_filename = os.path.basename(final_video_path)
                    return redirect(url_for('result', filename=final_filename))
        except Exception as e:
            # معالجة الأخطاء بشكل أفضل هنا
            print(f"An error occurred: {e}")
            return "حدث خطأ أثناء إنشاء الفيديو. يرجى مراجعة السجلات.", 500
        
        return "فشل إنشاء الفيديو", 500

    # في حالة GET، يتم عرض الفورم فقط
    return render_template('index.html', templates=NEWS_TEMPLATES, dimensions=VIDEO_DIMENSIONS)


@app.route('/result/<filename>')
def result(filename):
    """يعرض صفحة النتيجة مع الفيديو."""
    video_url = url_for('generated_file', filename=filename)
    return render_template('result.html', video_url=video_url)


@app.route('/generated/<filename>')
def generated_file(filename):
    """يقوم بتوفير الوصول للفيديوهات التي تم إنشاؤها."""
    return send_from_directory(app.config['GENERATED_FOLDER'], filename)

