import os
import math
import threading
from flask import Flask, render_template, request, jsonify, send_file
from PIL import Image, ImageOps, ImageDraw, ImageFilter
import io
import base64

app = Flask(__name__)

# Helper to process a single poster
def create_single_poster(batch, config, is_preview=False):
    DPI = 300
    POSTER_W = int(config['posterWidth'] * DPI)
    POSTER_H = int(config['posterHeight'] * DPI)
    PHOTO_W = int(config['photoWidth'] * DPI)
    PHOTO_H = int(config['photoHeight'] * DPI)
    
    cols = config['cols']
    rows = config['rows']
    
    GAP_X = int(((config['posterWidth'] - (cols * config['photoWidth'])) / (cols + 1)) * DPI)
    GAP_Y = int(((config['posterHeight'] - (rows * config['photoHeight'])) / (rows + 1)) * DPI)

    bg_color = config.get('bgColor', '#ffffff')
    poster = Image.new('RGB', (POSTER_W, POSTER_H), color=bg_color)
    
    placements = []
    
    for i, img_path in enumerate(batch):
        try:
            with Image.open(img_path) as img:
                img = ImageOps.exif_transpose(img)
                img = img.convert('RGBA')
                fitting_mode = config.get('fittingMode', 'rotate')
                
                # Determine position based on grid layout
                col = i % cols
                row = i // cols
                paste_x = GAP_X + col * (PHOTO_W + GAP_X)
                paste_y = GAP_Y + row * (PHOTO_H + GAP_Y)
                
                # Resize Image
                if fitting_mode == 'rotate' and img.width > img.height:
                    img = img.rotate(90, expand=True)
                    img.thumbnail((PHOTO_W, PHOTO_H), Image.Resampling.LANCZOS)
                elif fitting_mode == 'crop':
                    img = ImageOps.fit(img, (PHOTO_W, PHOTO_H), method=Image.Resampling.LANCZOS)
                else:
                    img.thumbnail((PHOTO_W, PHOTO_H), Image.Resampling.LANCZOS)
                
                # Center if shrunk (Pad mode)
                if img.width < PHOTO_W: paste_x += (PHOTO_W - img.width) // 2
                if img.height < PHOTO_H: paste_y += (PHOTO_H - img.height) // 2
                
                if config.get('autoSharpen'):
                    img = img.filter(ImageFilter.SHARPEN)
                if config.get('colorStyle') == 'bw':
                    img = ImageOps.grayscale(img).convert('RGBA')
                
                # Add rounded corners
                if config['cornerRadius'] > 0:
                    radius = int(config['cornerRadius'] * DPI)
                    mask_img = Image.new('L', img.size, 0)
                    draw = ImageDraw.Draw(mask_img)
                    draw.rounded_rectangle((0, 0, img.size[0], img.size[1]), radius=radius, fill=255)
                    img.putalpha(mask_img)
                    mask = img
                else:
                    mask = None
                    
                placements.append((img, paste_x, paste_y, mask))
        except Exception as e:
            print(f"Error processing {img_path}: {e}")

    # Apply Shadows
    shadow_intensity = config.get('dropShadow', 0)
    if shadow_intensity > 0 and placements:
        opacity = int((shadow_intensity / 100.0) * 200) # Max 200/255 opacity
        blur_radius = int((0.01 + (shadow_intensity / 100.0) * 0.08) * DPI) # 0.01 to 0.09 inches
        offset = int((0.01 + (shadow_intensity / 100.0) * 0.04) * DPI) # 0.01 to 0.05 inches
        
        shadows_layer = Image.new('RGBA', poster.size, (0, 0, 0, 0))
        shadows_draw = ImageDraw.Draw(shadows_layer)
        for img, x, y, _ in placements:
            shadows_draw.rectangle([x, y, x + img.width, y + img.height], fill=(0, 0, 0, opacity))
        
        shadows_layer = shadows_layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
        poster.paste(shadows_layer, (offset, offset), shadows_layer)

    # Paste Images
    for img, x, y, mask in placements:
        if mask:
            poster.paste(img, (x, y), mask)
        else:
            poster.paste(img, (x, y))

    # Draw Crop Marks
    if config['cropMarks']:
        draw = ImageDraw.Draw(poster)
        
        # Calculate brightness of background to decide line color
        bg_hex = config.get('bgColor', '#ffffff').lstrip('#')
        if len(bg_hex) == 6:
            bg_r, bg_g, bg_b = tuple(int(bg_hex[i:i+2], 16) for i in (0, 2, 4))
            brightness = (bg_r * 299 + bg_g * 587 + bg_b * 114) / 1000
            line_color = (255, 255, 255) if brightness < 128 else (0, 0, 0)
        else:
            line_color = (0, 0, 0)
            
        line_width = 4
        cross_len = int(0.5 * DPI)
        
        for c in range(cols + 1):
            x = int(GAP_X / 2 + c * (PHOTO_W + GAP_X))
            for r in range(rows + 1):
                y = int(GAP_Y / 2 + r * (PHOTO_H + GAP_Y))
                draw.line([(x, max(0, y - cross_len//2)), (x, min(POSTER_H, y + cross_len//2))], fill=line_color, width=line_width)
                draw.line([(max(0, x - cross_len//2), y), (min(POSTER_W, x + cross_len//2), y)], fill=line_color, width=line_width)

    return poster

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/preview', methods=['POST'])
def preview():
    data = request.json
    input_folder = data['inputFolder']
    
    if not os.path.exists(input_folder):
        return jsonify({'error': 'Input folder does not exist!'})
        
    valid_exts = ('.jpg', '.jpeg', '.png')
    image_files = sorted([f for f in os.listdir(input_folder) if f.lower().endswith(valid_exts)])
    
    if not image_files:
        return jsonify({'error': 'No images found in the folder!'})
        
    if data.get('shufflePhotos'):
        import random
        random.seed(42) # Consistent shuffle
        random.shuffle(image_files)
        
    # Get first batch of photos
    photos_per_poster = data['cols'] * data['rows']
    batch_files = image_files[:photos_per_poster]
    batch_paths = [os.path.join(input_folder, f) for f in batch_files]
    
    poster = create_single_poster(batch_paths, data, is_preview=True)
    
    # Keep preview resolution very high (HD)
    poster.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
    buffered = io.BytesIO()
    poster.save(buffered, format="JPEG", quality=80)
    img_str = base64.b64encode(buffered.getvalue()).decode()
    
    return jsonify({'image': 'data:image/jpeg;base64,' + img_str, 'total_photos': len(image_files)})

@app.route('/process_single', methods=['POST'])
def process_single():
    data = request.json
    input_folder = data['inputFolder']
    output_folder = data['outputFolder']
    poster_idx = data['posterIdx']
    
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        
    valid_exts = ('.jpg', '.jpeg', '.png')
    image_files = sorted([f for f in os.listdir(input_folder) if f.lower().endswith(valid_exts)])
    
    if data.get('shufflePhotos'):
        import random
        random.seed(42) # Consistent shuffle
        random.shuffle(image_files)
    
    photos_per_poster = data['cols'] * data['rows']
    start_idx = poster_idx * photos_per_poster
    end_idx = start_idx + photos_per_poster
    batch_paths = [os.path.join(input_folder, f) for f in image_files[start_idx:end_idx]]
    
    if not batch_paths:
        return jsonify({'success': False, 'error': 'No images for this poster.'})
        
    poster = create_single_poster(batch_paths, data)
    output_ext = data.get('exportFormat', 'jpg')
    output_path = os.path.join(output_folder, f"Poster_{poster_idx + 1}.{output_ext}")
    
    if output_ext == 'pdf':
        poster.save(output_path, "PDF", resolution=300.0)
    elif output_ext == 'png':
        poster.save(output_path, "PNG", dpi=(300, 300))
    else:
        poster.save(output_path, "JPEG", quality=95, dpi=(300, 300))
        
    return jsonify({'success': True, 'saved': output_path})

@app.route('/merge_pdf', methods=['POST'])
def merge_pdf():
    data = request.json
    output_folder = data['outputFolder']
    total_posters = data['totalPosters']
    
    opened_files = []
    
    for i in range(total_posters):
        path = os.path.join(output_folder, f"Poster_{i + 1}.jpg")
        if os.path.exists(path):
            img = Image.open(path) # Removed .convert('RGB') to prevent MemoryError
            opened_files.append((img, path))
            
    if opened_files:
        first_img, _ = opened_files[0]
        images = [img for img, _ in opened_files[1:]]
        output_path = os.path.join(output_folder, "All_Posters.pdf")
        
        first_img.save(output_path, "PDF", resolution=300.0, save_all=True, append_images=images)
        
        for img, _ in opened_files:
            img.close()
            
        for _, path in opened_files:
            try:
                os.remove(path)
            except:
                pass
            
    return jsonify({'success': True})

@app.route('/choose_folder')
def choose_folder():
    import tkinter as tk
    from tkinter import filedialog
    
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    folder_path = filedialog.askdirectory()
    root.destroy()
    
    return jsonify({'folder': folder_path})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
