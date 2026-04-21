import serial
import cv2
import numpy as np
import time
from datetime import datetime
import os

SERIAL_PORT = 'COM3' 
BAUD_RATE = 921600  

# --- 錄影與偵測相關設定 ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECORD_DIR = os.path.join(BASE_DIR, "gecko_records") 

FPS_ESTIMATE = 4.0              
NO_MOTION_THRESHOLD_FRAMES = 12 
AREA_THRESHOLD = 3000           
LEARNING_RATE = 0.05            

# --- 容量管理設定 ---
MAX_DIR_SIZE_GB = 1.0  # 設定最大容量限制為 1GB
MAX_DIR_SIZE_BYTES = MAX_DIR_SIZE_GB * 1024 * 1024 * 1024

# 確保存檔資料夾存在
if not os.path.exists(RECORD_DIR):
    os.makedirs(RECORD_DIR)
print(f"📁 影片存檔位置: {RECORD_DIR}")
print(f"💾 空間上限設定: {MAX_DIR_SIZE_GB} GB")

def manage_disk_space(directory, max_bytes):
    """檢查資料夾大小，若超過限制則刪除最舊的檔案"""
    # 計算資料夾內所有檔案的總大小
    total_size = sum(os.path.getsize(os.path.join(directory, f)) for f in os.listdir(directory) if os.path.isfile(os.path.join(directory, f)))
    
    if total_size <= max_bytes:
        return # 容量還夠，直接返回

    print(f"\n⚠️ 資料夾容量已達 {total_size / (1024**3):.2f} GB，超過限制！開始清理舊影片...")
    
    # 取得所有檔案的完整路徑清單
    files = [os.path.join(directory, f) for f in os.listdir(directory) if os.path.isfile(os.path.join(directory, f))]
    
    # 依照檔案的「最後修改時間」進行排序 (最舊的排在最前面)
    files.sort(key=os.path.getmtime)
    
    # 依序刪除舊檔案，直到總容量低於限制
    for file in files:
        if total_size <= max_bytes:
            print("✅ 空間清理完成！")
            break
        try:
            file_size = os.path.getsize(file)
            os.remove(file)
            total_size -= file_size
            print(f"🗑️ 已刪除舊影片: {os.path.basename(file)}")
        except Exception as e:
            print(f"❌ 無法刪除檔案 {file}: {e}")

def main():
    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=2)
        ser.reset_input_buffer()
        print(f"🔌 Connected to {SERIAL_PORT} at {BAUD_RATE} baud. Starting Gecko Monitor...")

        bg_frame = None 
        warmup_frames = 15 

        is_recording = False
        video_writer = None
        no_motion_counter = 0

        while True:
            if ser.read_until(b"==IMG_START=="):
                size_line = ser.readline().strip()
                try:
                    img_size = int(size_line)
                    if img_size < 1000 or img_size > 100000:
                        continue
                except:
                    continue

                img_data = b""
                while len(img_data) < img_size:
                    chunk = ser.read(img_size - len(img_data))
                    if not chunk: break
                    img_data += chunk
                
                ser.read_until(b"==IMG_END==")

                if len(img_data) == img_size:
                    nparr = np.frombuffer(img_data, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if frame is not None:
                        clean_frame = frame.copy()
                        height, width, _ = clean_frame.shape 
                        motion_detected_this_frame = False

                        # ===== 影像處理與動態偵測 =====
                        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                        gray = cv2.GaussianBlur(gray, (21, 21), 0)

                        if warmup_frames > 0:
                            warmup_frames -= 1
                            cv2.putText(frame, "Warming up...", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)
                            cv2.imshow("Gecko Monitor", frame)
                            cv2.waitKey(1)
                            continue

                        if bg_frame is None:
                            bg_frame = gray.copy().astype("float")
                            continue

                        cv2.accumulateWeighted(gray, bg_frame, LEARNING_RATE)
                        current_bg = cv2.convertScaleAbs(bg_frame)
                        
                        diff = cv2.absdiff(current_bg, gray)
                        thresh = cv2.threshold(diff, 35, 255, cv2.THRESH_BINARY)[1]
                        thresh = cv2.dilate(thresh, None, iterations=2)
                        contours, _ = cv2.findContours(thresh.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

                        for c in contours:
                            if cv2.contourArea(c) < AREA_THRESHOLD:
                                continue
                            
                            motion_detected_this_frame = True
                            
                            (x, y, w, h) = cv2.boundingRect(c)
                            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 2)
                            cv2.putText(frame, "Gecko Moving!", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

                        # ===== 錄影控制邏輯 =====
                        if motion_detected_this_frame:
                            no_motion_counter = 0 
                            
                            if not is_recording:
                                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                                filename = os.path.join(RECORD_DIR, f"gecko_{timestamp}.mp4")
                                
                                fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                                video_writer = cv2.VideoWriter(filename, fourcc, FPS_ESTIMATE, (width, height))
                                
                                is_recording = True
                                print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔴 開始錄影: {os.path.basename(filename)}")

                            video_writer.write(clean_frame)
                            cv2.circle(frame, (width - 20, 20), 8, (0, 0, 255), -1) 
                            
                        else:
                            if is_recording:
                                no_motion_counter += 1
                                
                                if no_motion_counter < NO_MOTION_THRESHOLD_FRAMES:
                                    video_writer.write(clean_frame)
                                    cv2.circle(frame, (width - 20, 20), 8, (0, 165, 255), -1) 
                                else:
                                    video_writer.release()
                                    video_writer = None
                                    is_recording = False
                                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ⏹️ 結束錄影。")
                                    
                                    # 【核心新增】：影片存檔完成後，立刻檢查並清理空間
                                    manage_disk_space(RECORD_DIR, MAX_DIR_SIZE_BYTES)

                        # ===== 顯示即時畫面 =====
                        cv2.imshow("Gecko Monitor", frame)
                        
                        key = cv2.waitKey(1) & 0xFF
                        if key == ord('q'):
                            print("Exiting...")
                            break
                        elif key == ord('r'):
                            print("Resetting background manually...")
                            bg_frame = None

    except Exception as e:
        print(f"\nError: {e}")
    finally:
        ser.close()
        if video_writer is not None:
            video_writer.release()
        cv2.destroyAllWindows()

if __name__ == "__main__":
    main()