import os
import math
from PIL import Image, ImageOps, ImageDraw
import multiprocessing
from functools import partial

# --- Configuration ---
INPUT_FOLDER = r"E:\Abhilash\Photos\Marriage\CANDID PHOTOS"
OUTPUT_FOLDER = r"E:\Abhilash\Photos\Marriage\CANDID PHOTOS\posters"

# Dimensions in inches
POSTER_WIDTH_IN = 13
POSTER_HEIGHT_IN = 19
PHOTO_WIDTH_IN = 4
PHOTO_HEIGHT_IN = 6

# DPI (Dots Per Inch)
DPI = 300

POSTER_W = POSTER_WIDTH_IN * DPI   # 3900 px
POSTER_H = POSTER_HEIGHT_IN * DPI  # 5700 px
PHOTO_W = PHOTO_WIDTH_IN * DPI     # 1200 px
PHOTO_H = PHOTO_HEIGHT_IN * DPI    # 1800 px

# White borders calculation
GAP_X = int(((POSTER_WIDTH_IN - (3 * PHOTO_WIDTH_IN)) / 4) * DPI)
GAP_Y = int(((POSTER_HEIGHT_IN - (3 * PHOTO_HEIGHT_IN)) / 4) * DPI)

def add_rounded_corners(im, radius):
    mask = Image.new('L', im.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, im.size[0], im.size[1]), radius=radius, fill=255)
    
    im = im.convert("RGBA")
    im.putalpha(mask)
    return im

def process_poster(poster_info, input_folder, output_folder):
    poster_idx, batch = poster_info
    
    # Create white poster
    poster = Image.new('RGB', (POSTER_W, POSTER_H), color='white')
    
    for i, filename in enumerate(batch):
        img_path = os.path.join(input_folder, filename)
        try:
            with Image.open(img_path) as img:
                # Correct image orientation if EXIF rotation is set
                img = ImageOps.exif_transpose(img)
                
                # Resize the image to fit INSIDE the 4x6 box without altering its aspect ratio
                # This guarantees zero cropping, and keeps horizontal photos horizontal.
                img.thumbnail((PHOTO_W, PHOTO_H), Image.Resampling.LANCZOS)
                
                # Add professional rounded corners to the exact photo pixels
                corner_radius = int(0.12 * DPI) # ~1/8 inch
                img_rounded = add_rounded_corners(img, corner_radius)
                
                # Calculate exactly where to paste it so it is perfectly centered in its slot
                col = i % 3
                row = i // 3
                
                slot_center_x = GAP_X + col * (PHOTO_W + GAP_X) + PHOTO_W // 2
                slot_center_y = GAP_Y + row * (PHOTO_H + GAP_Y) + PHOTO_H // 2
                
                paste_x = slot_center_x - img_rounded.width // 2
                paste_y = slot_center_y - img_rounded.height // 2
                
                # Paste the transparent-cornered image onto the white poster
                poster.paste(img_rounded, (paste_x, paste_y), img_rounded)
        except Exception as e:
            print(f"Error processing {filename}: {e}")

    # --- Draw Crop Marks (Crosshairs at intersections) ---
    # This prevents the marks from being cut off by the printer's non-printable margins
    draw = ImageDraw.Draw(poster)
    line_color = (0, 0, 0) # Black
    line_width = 4 # Visible but precise
    cross_len = int(0.5 * DPI) # 0.5 inch length for each mark
    
    for c in range(4):
        x = int(GAP_X / 2 + c * (PHOTO_W + GAP_X))
        for r in range(4):
            y = int(GAP_Y / 2 + r * (PHOTO_H + GAP_Y))
            
            # Vertical line of the crosshair
            draw.line([(x, max(0, y - cross_len//2)), (x, min(POSTER_H, y + cross_len//2))], fill=line_color, width=line_width)
            # Horizontal line of the crosshair
            draw.line([(max(0, x - cross_len//2), y), (min(POSTER_W, x + cross_len//2), y)], fill=line_color, width=line_width)

    output_path = os.path.join(output_folder, f"Poster_{poster_idx + 1}.jpg")
    poster.save(output_path, quality=95, dpi=(DPI, DPI))
    print(f"Saved: {output_path}")
    return output_path

def create_posters():
    if not os.path.exists(OUTPUT_FOLDER):
        os.makedirs(OUTPUT_FOLDER)

    valid_exts = ('.jpg', '.jpeg', '.png')
    image_files = sorted([f for f in os.listdir(INPUT_FOLDER) 
                          if f.lower().endswith(valid_exts)])
    
    if not image_files:
        print("No images found.")
        return

    photos_per_poster = 9
    total_posters = math.ceil(len(image_files) / photos_per_poster)

    print(f"Found {len(image_files)} photos. Generating {total_posters} poster(s)...")

    # Group into batches of 9
    tasks = []
    for poster_idx in range(total_posters):
        start_idx = poster_idx * photos_per_poster
        end_idx = start_idx + photos_per_poster
        batch = image_files[start_idx:end_idx]
        tasks.append((poster_idx, batch))

    # Process in parallel
    cpu_count = max(1, multiprocessing.cpu_count() - 1)
    func = partial(process_poster, input_folder=INPUT_FOLDER, output_folder=OUTPUT_FOLDER)
    
    with multiprocessing.Pool(cpu_count) as pool:
        pool.map(func, tasks)

    print("All done!")

if __name__ == "__main__":
    create_posters()
